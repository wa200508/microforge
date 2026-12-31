"""Install a frozen checkout and persistent, independent recovery services."""
import argparse
import os
from pathlib import Path
import subprocess

# Keep historical direct-file entry points working alongside python -m.
if not __package__:
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from research.final_campaign.study import ROOT, read, save, source_inputs, asset_inputs
from research.final_campaign import operations



def install(state):
    plan=read(state/'plan.json')
    changed=subprocess.check_output(['git','status','--porcelain','--untracked-files=no'],cwd=ROOT,text=True)
    if changed:raise RuntimeError('Commit source changes before freezing the campaign')
    commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip()
    frozen=state/('source-'+commit[:10])
    if not frozen.exists():operations.command(['git','worktree','add','--detach',str(frozen),commit],cwd=ROOT)
    if subprocess.check_output(['git','rev-parse','HEAD'],cwd=frozen,text=True).strip()!=commit:raise ValueError('FROZEN_CHECKOUT_REVISION_MISMATCH')
    if not (frozen/'.venv').exists():(frozen/'.venv').symlink_to(ROOT/'.venv',target_is_directory=True)
    plan.update(source_base=commit,source_inputs=source_inputs(),asset_inputs=asset_inputs(state),
                worker_script=str(frozen/'research/final_campaign/study.py'),frozen_checkout=str(frozen))
    save(state/'plan.json',plan)
    operations.write_server(state);save(state/'mail-preflight.json',operations.mail_preflight())
    python=frozen/'.venv/bin/python';script=frozen/'research/final_campaign/lifecycle.py'
    unit='microforge-'+state.name
    config=Path.home()/'.config/systemd/user';config.mkdir(parents=True,exist_ok=True)
    common=f'WorkingDirectory={frozen}\nEnvironment=PYTHONPATH={frozen}/src\nUMask=0077\n'
    (config/(unit+'.service')).write_text('[Unit]\nDescription=Microforge final architecture campaign\nStartLimitIntervalSec=3600\nStartLimitBurst=3\n'
      '[Service]\nType=simple\n'+common+f'ExecStart={python} {script} --state {state}\nExecStopPost={python} {script} --state {state} --guard\n'
      'Restart=on-failure\nRestartSec=300\nTimeoutStopSec=900\nKillMode=mixed\n[Install]\nWantedBy=default.target\n')
    (config/(unit+'-guard.service')).write_text('[Unit]\nDescription=Independent Microforge resource recovery and completion notification\n'
      '[Service]\nType=oneshot\n'+common+f'ExecStart={python} {script} --state {state} --guard\nTimeoutStartSec=1000\n')
    (config/(unit+'-guard.timer')).write_text('[Unit]\nDescription=Persistent Microforge recovery monitor\n[Timer]\n'
      f'OnBootSec=90\nOnCalendar=*-*-* *:0/2:00\nPersistent=true\nAccuracySec=15\nUnit={unit}-guard.service\n[Install]\nWantedBy=timers.target\n')
    operations.command(['systemctl','--user','daemon-reload'])
    operations.command(['systemctl','--user','enable','--now',unit+'-guard.timer'])
    operations.command(['systemctl','--user','enable',unit+'.service'])
    save(state/'service.json',{'unit':unit,'frozen_commit':commit,'guard_timer':unit+'-guard.timer'})
    print('Installed frozen campaign and independent persistent recovery timer:',unit)


if __name__=='__main__':
    os.umask(0o077);p=argparse.ArgumentParser();p.add_argument('--state',required=True,type=Path)
    p.add_argument('--install',action='store_true');p.add_argument('--start',action='store_true');p.add_argument('--control',action='store_true')
    a=p.parse_args();state=a.state.resolve()
    if a.install:install(state)
    if a.start:
        status=read(state/'host-status.json')
        if status.get('phase')!='control-complete' or not status.get('simulation_resumed') or status.get('server_override_active'):
            raise RuntimeError('A successful scripted live recovery control is required before launch')
        if not (state/'calibration.json').exists():raise RuntimeError('Model calibration is required before launch')
        operations.command(['systemctl','--user','is-active','--quiet',read(state/'service.json')['guard_timer']])
        operations.command(['systemctl','--user','start',read(state/'service.json')['unit']+'.service'])
    if a.control:
        plan=read(state/'plan.json');source=Path(plan['frozen_checkout']);unit=read(state/'service.json')['unit']+'-control-'+plan['source_base'][:8]
        operations.command(['systemd-run','--user','--collect','--unit='+unit,'--property=KillMode=mixed','--property=TimeoutStopSec=900',
          '--setenv=PYTHONPATH='+str(source/'src'),str(source/'.venv/bin/python'),str(source/'research/final_campaign/lifecycle.py'),'--state',str(state),'--control'])
        print('Control running; independent guard is armed:',unit)
