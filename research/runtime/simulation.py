"""Owned simulation pause and solver-verified restoration, independent of a study."""
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time

from .jsonio import read
from .local import SIMULATION_DIR as SIM, SIMULATION_CONTAINER as CONTAINER
from .processes import command

PAUSE = SIM / "PAUSE"


def log(text):
    print(datetime.now(timezone.utc).isoformat(), text, flush=True)


def solver_state():
    return json.loads(command(['docker', 'inspect', CONTAINER, '--format', '{{json .State}}']).stdout)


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
