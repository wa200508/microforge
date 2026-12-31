"""Autonomous finite queue: graceful pause, benchmarks, recovery, publication, email."""
import argparse
from datetime import datetime, timezone
import fcntl
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import time

# Keep historical direct-file entry points working alongside python -m.
if not __package__:
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from research.final_campaign.study import ROOT, SHELL, source_inputs, asset_inputs, summarize
from research.runtime.jsonio import read, save, sha
from research.runtime import simulation as host
from research.runtime import processes as workers
from research.final_campaign import operations as ops
from research.final_campaign import isolate


PYTHON=ROOT/'.venv/bin/python'


def stamp():return datetime.now(timezone.utc).isoformat()

def status_write(state,status):
    status['updated_at']=stamp();save(state/'host-status.json',status)

def log(message):print(stamp(),message,flush=True)

def cleanup_containers():
    p=ops.command(['docker','ps','-aq','--filter','label='+isolate.LABEL])
    for name in p.stdout.split():ops.command(['docker','rm','-f',name])


def recover(state):
    with (state/'recovery.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        status=read(state/'host-status.json');errors=[]
        active=status.get('active_worker')
        if active:workers.terminate_tree(active['pid'],active['start'])
        cleanup_containers()
        if status.get('server_override_active'):
            try:
                ops.server(state,restore=True);status['server_override_active']=False
                log('Original llama server restored')
            except Exception as exc:errors.append('server:'+type(exc).__name__)
        # Restore the simulation even if server restoration needs another retry.
        try:
            if host.PAUSE.exists() and host.PAUSE.read_text()!=host.token(state):
                raise RuntimeError('FOREIGN_PAUSE_OWNER')
            current=host.resume(state);status['simulation_resumed']=True;status['resumed_simulation']=current
        except Exception as exc:errors.append('simulation:'+type(exc).__name__)
        status.update(active_worker=None,recovery_errors=errors,phase='recovery_failed' if errors else 'restored',restored_at=stamp())
        status_write(state,status)
        if errors:raise RuntimeError('RECOVERY_INCOMPLETE: '+','.join(errors))
        return status


def calibration(state):
    marker=state/'calibration.json'
    if marker.exists():return read(marker)
    plan=read(state/'plan.json');rows={}
    for key in ('qwen4','qwen8','qwen32'):
        model=plan['models'][key]['model'];started=time.monotonic()
        # Native tools and schema control are protocol checks, not task wins.
        common={'model':model,'max_tokens':256,'seed':101,'temperature':0,'chat_template_kwargs':{'enable_thinking':False}}
        tool=ops.api(plan,'/v1/chat/completions',common|{'messages':[{'role':'user','content':'Call bash with command printf protocol_ok. Do not answer in prose.'}],
                    'tools':[SHELL],'tool_choice':{'type':'function','function':{'name':'bash'}}},timeout=900)
        calls=tool['choices'][0]['message'].get('tool_calls',[])
        if not calls or calls[0]['function']['name']!='bash' or 'command' not in json.loads(calls[0]['function']['arguments']):
            raise RuntimeError('NATIVE_TOOL_PROTOCOL_CONTROL_FAILED:'+key)
        schema={'type':'object','properties':{'ok':{'type':'boolean'}},'required':['ok'],'additionalProperties':False}
        structured=ops.api(plan,'/v1/chat/completions',common|{'messages':[{'role':'user','content':'Return ok true.'}],
                    'response_format':{'type':'json_schema','json_schema':{'name':'probe','strict':True,'schema':schema}}},timeout=900)
        if json.loads(structured['choices'][0]['message']['content'])!={'ok':True}:raise RuntimeError('JSON_PROTOCOL_CONTROL_FAILED:'+key)
        metadata=next(m for m in ops.api(plan,'/v1/models')['data'] if m['id']==model)
        count=metadata.get('meta',{}).get('n_params')
        if not count or (key!='qwen32' and count>12_000_000_000):raise RuntimeError('MODEL_SIZE_CONTROL_FAILED:'+key)
        rows[key]={'n_params':count,'metadata':metadata,'runtime_environment':{'GGML_CUDA_DISABLE_FUSION':'1'},'seconds_including_load':time.monotonic()-started,
                   'tool_usage':tool.get('usage'),'schema_usage':structured.get('usage'),'timings':tool.get('timings')}
        save(state/'calibration.partial.json',rows);log('Protocol and parameter controls passed: '+key)
    save(marker,rows);return rows


def run(state,control=False):
    with (state/'runner.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        plan=read(state/'plan.json')
        if source_inputs()!=plan['source_inputs'] or asset_inputs(state)!=plan['asset_inputs']:raise ValueError('FROZEN_INPUTS_CHANGED')
        if (state/'host-status.json').exists():
            previous=read(state/'host-status.json')
            if previous.get('phase') in ('complete','failed') and previous.get('finished_at') and not control:
                ops.notify(state);return
            if previous.get('server_override_active') or (host.PAUSE.exists() and host.PAUSE.read_text()==host.token(state)):
                recover(state)
        if host.PAUSE.exists():raise RuntimeError('SIMULATION_ALREADY_HAS_A_PAUSE_OWNER')
        if not host.solver_active(host.solver_state()):raise RuntimeError('SIMULATION_NOT_RUNNING')
        host.ensure_supervisor(state)
        for name,expected in plan['simulation_control_sha256'].items():
            if sha((host.SIM/name).read_bytes())!=expected:raise ValueError('SIMULATION_CONTROL_CHANGED')
        if sha(Path(plan['compose']).read_bytes())!=plan['compose_sha256']:raise ValueError('ORIGINAL_COMPOSE_CHANGED')
        ops.mail_preflight()
        status={'runner_pid':os.getpid(),'runner_start':workers.process_start(os.getpid()),'phase':'ready',
                'simulation_resumed':False,'server_override_active':False,'active_worker':None,'control':control}
        status_write(state,status)
        failure=None
        def interrupt(*unused):raise InterruptedError('STOP_REQUESTED')
        signal.signal(signal.SIGTERM,interrupt);signal.signal(signal.SIGINT,interrupt)
        owned=False
        try:
            offset=(host.SIM/'supervisor.log').stat().st_size
            host.pause_marker(state);owned=True;status['phase']='graceful-stop';status_write(state,status)
            log('Requesting checkpoint-safe simulation stop')
            host.command(['docker','stop','--time','-1',host.CONTAINER],timeout=600)
            stopped=host.solver_state();save(state/'simulation-stopped.json',stopped)
            if stopped['Running'] or stopped['ExitCode']!=0 or stopped['OOMKilled']:raise RuntimeError('UNCLEAN_SIMULATION_STOP')
            host.wait_pause_ack(state,offset)
            status.update(phase='server-setup',server_override_active=True);status_write(state,status)
            ops.server(state);calibration(state)
            if not control:
                streak=0
                for index,e in enumerate(plan['entries']):
                    if time.time()>datetime.fromisoformat(plan['stop_at']).timestamp():raise RuntimeError('ABSOLUTE_RESOURCE_BOUND_REACHED')
                    directory=state/'runs'/e['id'];directory.mkdir(parents=True,exist_ok=True)
                    if (directory/'done.json').exists() or (directory/'terminal-error.json').exists():continue
                    log('START '+e['id']);status.update(phase='benchmarking',active_entry=e['id']);status_write(state,status)
                    error=None
                    for attempt in range(2):
                        with (directory/'worker.log').open('a') as stream:
                            worker=subprocess.Popen([str(PYTHON),plan['worker_script'],'--state',str(state),'--run-one',str(index)],
                                    stdin=subprocess.DEVNULL,stdout=stream,stderr=subprocess.STDOUT,start_new_session=True,
                                    env=os.environ|{'PYTHONPATH':str(ROOT/'src')})
                            identity={'pid':worker.pid,'start':workers.process_start(worker.pid),'deadline':time.time()+e['worker_seconds']}
                            status['active_worker']=identity;status_write(state,status)
                            try:
                                code=worker.wait(timeout=e['worker_seconds'])
                                if code:raise RuntimeError('WORKER_EXIT_'+str(code))
                                if not (directory/'done.json').exists():raise RuntimeError('WORKER_MISSING_RESULT')
                                error=None;break
                            except (subprocess.TimeoutExpired,RuntimeError) as exc:
                                workers.terminate_tree(worker.pid,identity['start']);worker.wait();cleanup_containers()
                                error={'type':type(exc).__name__,'attempt':attempt+1,'partial_journals_retained':True}
                                save(directory/'error.json',error);log('Worker error: '+e['id']+' '+error['type'])
                                if isinstance(exc,subprocess.TimeoutExpired):break  # bounded outcome; do not double the wall ceiling
                    status['active_worker']=None
                    if error:
                        save(directory/'terminal-error.json',error);streak+=1
                    else:
                        (directory/'error.json').unlink(missing_ok=True)
                        r=read(directory/'done.json')['result'];streak=streak+1 if r.get('backend_errors') else 0
                    summary=summarize(state);status.update({k:summary[k] for k in ('completed','errors','pending')});status_write(state,status)
                    log(f'PROGRESS {summary["completed"]}/{summary["queued"]}; execution errors={summary["errors"]}')
                    if streak>=3:raise RuntimeError('THREE_CONSECUTIVE_INFRASTRUCTURE_ERRORS')
                status['queue_finished']=True;status_write(state,status)
        except BaseException as exc:
            failure=type(exc).__name__+': '+str(exc);status['failure']=failure;status_write(state,status);log(failure)
            if status.get('server_override_active'):
                diagnostic=subprocess.run(['docker','logs','--tail','240','llama-cpp'],text=True,capture_output=True,timeout=20)
                (state/'server-failure.private.log').write_text(diagnostic.stdout+diagnostic.stderr)
        finally:
            if owned:recover(state)
        final=read(state/'host-status.json');final['phase']='control-complete' if control else ('failed' if failure else 'complete')
        final['finished_at']=stamp();status_write(state,final)
        summarize(state)
        if not control:
            try:ops.notify(state)
            except Exception as exc:log('Notification/publication retry pending: '+type(exc).__name__)
        if failure:raise RuntimeError(failure)
        log('Script completed; simulation recovery verified')


def guard(state):
    if not (state/'host-status.json').exists():return
    status=read(state/'host-status.json');pid=status.get('runner_pid');start=status.get('runner_start')
    alive=bool(pid and start and workers.process_start(pid)==start)
    active=status.get('active_worker')
    overdue=bool(active and time.time()>active['deadline']+600)
    if alive and not overdue:return
    if overdue:workers.terminate_tree(pid,start)
    own_pause=host.PAUSE.exists() and host.PAUSE.read_text()==host.token(state)
    if own_pause or status.get('server_override_active') or not status.get('simulation_resumed'):
        log('Independent guard restoring campaign resources');recover(state)
    if not status.get('control'):
        try:ops.notify(state)
        except Exception as exc:log('Completion notification retry: '+type(exc).__name__)


if __name__=='__main__':
    os.umask(0o077);p=argparse.ArgumentParser();p.add_argument('--state',type=Path,required=True)
    p.add_argument('--guard',action='store_true');p.add_argument('--recover',action='store_true');p.add_argument('--control',action='store_true')
    a=p.parse_args();state=a.state.resolve()
    if a.guard:guard(state)
    elif a.recover:recover(state)
    else:run(state,control=a.control)
