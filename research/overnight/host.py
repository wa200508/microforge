"""Own the simulation pause, overnight queue and independently recoverable cleanup."""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import time

from campaign import ROOT, read, save, summarize

SIM = Path('/home/gus/software/thea_gaia/workspace/simulations/denton_2026/reconstruction/runs/production_collision_cold400k_v1')
PAUSE = SIM / 'PAUSE'
CONTAINER = 'collision_cold400k_v1'
PYTHON = ROOT / '.venv/bin/python'


def log(text):
    print(datetime.now(timezone.utc).isoformat(), text, flush=True)


def command(args, timeout=30):
    return subprocess.run(args, check=True, capture_output=True, text=True, timeout=timeout)


def solver_state():
    return json.loads(command(['docker', 'inspect', CONTAINER, '--format', '{{json .State}}']).stdout)


def process_start(pid):
    try:
        return Path(f'/proc/{pid}/stat').read_text().rpartition(') ')[2].split()[19]
    except (FileNotFoundError, ProcessLookupError, IndexError):
        return None


def terminate_tree(pid, expected):
    if not expected or process_start(pid) != expected:
        return
    # Verification processes may create their own sessions, so kill descendants too.
    rows = command(['ps', '-e', '-o', 'pid=,ppid='], timeout=10).stdout.splitlines()
    tree = {}
    for row in rows:
        child, parent = map(int, row.split())
        tree.setdefault(parent, []).append(child)
    pending, found = [pid], []
    while pending:
        current = pending.pop()
        found.append((current, process_start(current)))
        pending.extend(tree.get(current, []))
    for sig in (signal.SIGTERM, signal.SIGKILL):
        for current, start in reversed(found):
            if start and process_start(current) == start:
                try:
                    os.kill(current, sig)
                except ProcessLookupError:
                    pass
        if sig == signal.SIGTERM:
            time.sleep(1)


def token(state):
    return f'microforge overnight {read(state / "plan.json")["campaign_id"]}\n'


def pause_marker(state):
    fd, temp = tempfile.mkstemp(prefix='.microforge-pause-', dir=SIM)
    try:
        with os.fdopen(fd, 'w') as stream:
            stream.write(token(state))
            stream.flush()
            os.fsync(stream.fileno())
        os.link(temp, PAUSE)  # Exclusive, complete marker: never overwrite another owner.
    finally:
        Path(temp).unlink(missing_ok=True)


def ensure_supervisor(state):
    if (SIM / 'SUPERVISOR_HALTED').exists() or (SIM / 'COMPLETE').exists():
        raise RuntimeError('Simulation supervisor halted or completed; inspect its marker and log')
    found = subprocess.run(['pgrep', '-f', '^bash ' + str(SIM / 'supervise_collision.sh')],
                           capture_output=True, text=True, check=False)
    if found.returncode == 0:
        return
    if found.returncode != 1:
        raise RuntimeError('Unable to inspect simulation supervisor')
    with (state / 'supervisor-restart.log').open('a') as stream:
        proc = subprocess.Popen(['bash', str(SIM / 'supervise_collision.sh')], stdin=subprocess.DEVNULL,
                                stdout=stream, stderr=subprocess.STDOUT, start_new_session=True)
    log(f'Restarted existing checkpoint-validating supervisor: PID {proc.pid}')


def solver_active(current):
    if not current['Running'] or current['Paused'] or current.get('OOMKilled'):
        return False
    # PID 1 can be alive during startup; require the actual solver child too.
    rows = command(['docker', 'top', CONTAINER, '-eo', 'pid,comm']).stdout.splitlines()
    return any(row.split()[-1:] == ['miluphcuda'] for row in rows)


def wait_pause_ack(state, offset):
    deadline = time.monotonic() + 60
    while time.monotonic() < deadline:
        ensure_supervisor(state)
        with (SIM / 'supervisor.log').open('rb') as stream:
            stream.seek(offset)
            if b'PAUSE file present; waiting' in stream.read():
                log('Supervisor acknowledged maintenance pause')
                return
        time.sleep(.5)
    raise RuntimeError('Supervisor did not acknowledge maintenance pause')


def resume(state):
    if PAUSE.exists():
        if PAUSE.read_text() != token(state):
            raise RuntimeError('A different owner controls PAUSE; refusing to remove it')
    ensure_supervisor(state)
    if PAUSE.exists():
        try:
            PAUSE.unlink()
        except FileNotFoundError:
            pass
        log('Released campaign pause marker')
    stable = 0
    for _ in range(150):
        try:
            current = solver_state()
            stable = stable + 1 if solver_active(current) else 0
            if stable >= 3:
                log(f'Simulation running: PID {current["Pid"]}')
                return current
        except subprocess.CalledProcessError:
            stable = 0
        ensure_supervisor(state)
        time.sleep(2)
    raise RuntimeError('Simulation did not resume within five minutes')


def recover(state):
    status_path = state / 'host-status.json'
    status = read(status_path) if status_path.exists() else {}
    if status.get('simulation_resumed'):
        return
    active = status.get('active_worker')
    if active:
        terminate_tree(active['pid'], active['start'])
    try:
        current = resume(state)
    except Exception as exc:
        status.update({'phase': 'recovery_failed', 'recovery_error': str(exc),
                       'recovery_failed_at': datetime.now(timezone.utc).isoformat()})
        save(status_path, status)
        raise
    status.update({'phase': 'recovered', 'simulation_resumed': True, 'resumed_simulation': current,
                   'recovered_at': datetime.now(timezone.utc).isoformat()})
    save(status_path, status)
    try:
        summarize(state)
    except Exception as exc:
        log(f'Summary after recovery: {exc}')


def watchdog(state, parent, start):
    (state / 'watchdog.ready').write_text(str(os.getpid()))
    deadline = datetime.fromisoformat(read(state / 'plan.json')['watchdog_at']).timestamp()
    while True:
        status = read(state / 'host-status.json')
        if status.get('simulation_resumed'):
            log('Recovery confirmed; watchdog exiting')
            return
        if process_start(parent) != start or time.time() >= deadline:
            if process_start(parent) == start:
                try:
                    os.kill(parent, signal.SIGTERM)
                except ProcessLookupError:
                    pass
                time.sleep(5)
                if process_start(parent) == start:
                    os.kill(parent, signal.SIGKILL)
            for attempt in range(5):
                try:
                    recover(state)
                    return
                except Exception as exc:
                    log(f'Recovery attempt {attempt + 1}: {exc}')
                    time.sleep(10)
            raise RuntimeError('Recovery failed; inspect host-status.json and supervisor.log')
        time.sleep(3)


def interrupt(signum, frame):
    raise InterruptedError(f'Signal {signum}')


def run(state):
    plan = read(state / 'plan.json')
    if plan.get('campaign_type') in ('daytime_curves', 'overnight_followup'):
        from daytime import data_inputs
        if data_inputs(state) != plan['inputs']:
            raise ValueError('Frozen inputs changed; simulation unchanged')
    cutoff = datetime.fromisoformat(plan['stop_at']).timestamp()
    if time.time() >= cutoff:
        raise RuntimeError('Campaign cutoff has already passed')
    if PAUSE.exists():
        raise RuntimeError('Simulation already has a pause owner')
    initial = solver_state()
    if not initial['Running']:
        raise RuntimeError('Simulation was not running; refusing to change its state')
    ensure_supervisor(state)
    for name, expected in plan.get('simulation_control_sha256', {}).items():
        from campaign import sha
        if sha((SIM / name).read_bytes()) != expected:
            raise ValueError('Simulation control changed; refusing to pause')
    command(['curl', '--fail', '--silent', '--max-time', '10', plan['endpoint'] + '/models'])
    status = {'phase': 'preflight', 'runner_pid': os.getpid(), 'initial_simulation': initial,
              'simulation_resumed': False, 'completed': 0, 'queued': len(plan['entries']), 'active_worker': None}
    save(state / 'host-status.json', status)
    with (state / 'watchdog.log').open('a') as stream:
        guard = subprocess.Popen([str(PYTHON), str(Path(__file__).resolve()), '--state', str(state),
                                  '--watchdog', str(os.getpid()), str(process_start(os.getpid()))],
                                 stdin=subprocess.DEVNULL, stdout=stream, stderr=subprocess.STDOUT, start_new_session=True)
    for _ in range(50):
        if (state / 'watchdog.ready').exists():
            break
        if guard.poll() is not None:
            raise RuntimeError('Watchdog failed to start; simulation unchanged')
        time.sleep(.1)
    else:
        raise RuntimeError('Watchdog was not ready; simulation unchanged')
    signal.signal(signal.SIGTERM, interrupt)
    signal.signal(signal.SIGINT, interrupt)
    pause_owned, failure, active = False, None, None
    try:
        supervisor_offset = (SIM / 'supervisor.log').stat().st_size
        pause_marker(state)
        pause_owned = True
        status['phase'] = 'graceful-stop'
        save(state / 'host-status.json', status)
        log('Requesting graceful simulation stop, with no forced-kill deadline')
        command(['docker', 'stop', '--time', '-1', CONTAINER], timeout=600)
        stopped = solver_state()
        if stopped['Running'] or stopped['ExitCode'] != 0 or stopped['OOMKilled']:
            raise RuntimeError(f'Unclean solver stop: {stopped}')
        status['stopped_simulation'] = stopped
        save(state / 'simulation-stopped.json', stopped)
        wait_pause_ack(state, supervisor_offset)
        status['supervisor_pause_acknowledged'] = True
        log('Simulation exited cleanly; running frozen queue')
        streak = 0
        for index, entry in enumerate(plan['entries']):
            if cutoff - time.time() < 30:
                status['stop_reason'] = 'campaign_cutoff'
                break
            directory = state / 'runs' / entry['id']
            if (directory / 'done.json').exists():
                continue
            directory.mkdir(parents=True, exist_ok=True)
            status.update({'phase': 'benchmarking', 'active_entry': entry['id']})
            log('START ' + entry['id'])
            with (directory / 'worker.log').open('a') as stream:
                active = subprocess.Popen([str(PYTHON), plan.get('worker_script', str(ROOT / 'research/overnight/campaign.py')),
                                           '--state', str(state), '--run-one', str(index)],
                                          stdin=subprocess.DEVNULL, stdout=stream, stderr=subprocess.STDOUT,
                                          start_new_session=True)
                identity = {'pid': active.pid, 'start': process_start(active.pid)}
                status['active_worker'] = identity
                save(state / 'host-status.json', status)
                limit = entry.get('worker_seconds') or ((entry['budget']['seconds'] + 240) if entry['kind'] == 'case'
                         else 2 * entry['seconds_per_call'] + 180)
                timeout = min(limit, max(1, cutoff - time.time()))
                try:
                    code = active.wait(timeout=timeout)
                    if code:
                        raise RuntimeError(f'Worker exited {code}')
                    result = read(directory / 'done.json')['result']
                    if result.get('backend_errors') and not result.get('success'):
                        streak += 1
                    else:
                        streak = 0
                except (subprocess.TimeoutExpired, RuntimeError) as exc:
                    terminate_tree(active.pid, identity['start'])
                    active.wait()
                    save(directory / 'error.json', {'type': type(exc).__name__, 'message': str(exc),
                                                   'cutoff': time.time() >= cutoff, 'partial_journals_retained': True})
                    streak += 1
                    log(f'ERROR {entry["id"]}: {exc}')
            active = None
            status['active_worker'] = None
            summary = summarize(state)
            status.update({key: summary[key] for key in ('completed', 'errors', 'pending')})
            status['not_admitted'] = summary.get('not_admitted', 0)
            save(state / 'host-status.json', status)
            log(f'PROGRESS {status["completed"]}/{status["queued"]}, errors={status["errors"]}')
            if streak >= 3:
                status['stop_reason'] = 'three_consecutive_execution_errors'
                break
        else:
            status['stop_reason'] = 'queue_completed'
    except BaseException as exc:
        failure = f'{type(exc).__name__}: {exc}'
        status['error'] = failure
        log(failure)
    finally:
        if active is not None:
            terminate_tree(active.pid, status['active_worker']['start'])
        if pause_owned:
            status['phase'] = 'resuming'
            status['active_worker'] = None
            save(state / 'host-status.json', status)
            try:
                body = json.dumps({'model': plan['models']['mistral']['model'],
                                   'messages': [{'role': 'user', 'content': 'OK'}], 'max_tokens': 1, 'temperature': 0})
                command(['curl', '--fail', '--silent', '--max-time', '90', '-H', 'Content-Type: application/json',
                         '-d', body, plan['endpoint'] + '/chat/completions'], timeout=95)
            except Exception as exc:
                status['model_restore_error'] = str(exc)
            current = resume(state)
            status.update({'phase': 'failed' if failure else 'complete', 'simulation_resumed': True,
                           'resumed_simulation': current, 'finished_at': datetime.now(timezone.utc).isoformat()})
            save(state / 'host-status.json', status)
            summarize(state)
            log('Simulation recovery verified; campaign runner finished')


def checks():
    from unittest.mock import patch
    from types import SimpleNamespace
    global SIM, PAUSE
    original = SIM, PAUSE
    try:
        with tempfile.TemporaryDirectory(prefix='overnight-host-controls-') as tmp:
            state = Path(tmp)
            SIM, PAUSE = state, state / 'PAUSE'
            save(state / 'plan.json', {'campaign_id': 'offline-control', 'watchdog_at': '2099-01-01T00:00:00+00:00',
                                      'source_base': 'control', 'stop_at': 'control', 'entries': []})
            pause_marker(state)
            assert PAUSE.read_text() == token(state)
            try:
                pause_marker(state)
            except FileExistsError:
                pass
            else:
                raise AssertionError('Existing pause owner overwritten')
            with (patch(__name__ + '.solver_state', return_value={'Running': True, 'Paused': False, 'Pid': 123}),
                  patch(__name__ + '.solver_active', return_value=True),
                  patch(__name__ + '.ensure_supervisor'), patch(__name__ + '.time.sleep')):
                resume(state)
                resume(state)
                pause_marker(state)
                save(state / 'host-status.json', {'simulation_resumed': False})
                watchdog(state, 999999999, 'absent')
                assert read(state / 'host-status.json')['simulation_resumed'] and not PAUSE.exists()
            PAUSE.write_text('foreign owner')
            try:
                resume(state)
            except RuntimeError:
                pass
            else:
                raise AssertionError('Foreign pause removed')
            assert PAUSE.read_text() == 'foreign owner'
            PAUSE.unlink()
            with patch(__name__ + '.command', return_value=SimpleNamespace(stdout='PID COMMAND\n42 bash\n43 miluphcuda\n')) as inspect:
                assert solver_active({'Running': True, 'Paused': False})
                assert inspect.call_args.args[0][-1] == 'pid,comm'
            with patch(__name__ + '.command', return_value=SimpleNamespace(stdout='PID COMMAND\n42 bash\n')):
                assert not solver_active({'Running': True, 'Paused': False})
            journal = SIM / 'supervisor.log'
            journal.write_text('old PAUSE file present; waiting\n')
            offset = journal.stat().st_size
            journal.write_text(journal.read_text() + 'new PAUSE file present; waiting\n')
            with patch(__name__ + '.ensure_supervisor'):
                wait_pause_ack(state, offset)
            (SIM / 'SUPERVISOR_HALTED').touch()
            try:
                ensure_supervisor(state)
            except RuntimeError:
                pass
            else:
                raise AssertionError('A halted supervisor was restarted')
    finally:
        SIM, PAUSE = original
    return {'evidence': 'scripted_host_controls', 'pause_ownership': True, 'parent_death_recovery': True,
            'halt_marker_preserved': True, 'solver_child_required': True, 'maintenance_acknowledgement': True}


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--state', type=Path)
    parser.add_argument('--check-controls', action='store_true')
    parser.add_argument('--watchdog', nargs=2)
    parser.add_argument('--recover', action='store_true')
    args = parser.parse_args()
    if args.check_controls:
        print(json.dumps(checks(), indent=2))
    elif args.state is None:
        parser.error('Provide --state')
    elif args.watchdog:
        watchdog(args.state, int(args.watchdog[0]), args.watchdog[1])
    elif args.recover:
        recover(args.state)
    else:
        run(args.state)


if __name__ == '__main__':
    main()
