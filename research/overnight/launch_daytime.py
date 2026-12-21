"""Freeze and detach the daytime queue, after installing independent recovery."""
import argparse
from datetime import datetime
import os
from pathlib import Path
import subprocess
from zoneinfo import ZoneInfo

import daytime
from campaign import ROOT, read, save

PYTHON = ROOT / '.venv/bin/python'


def launch(state, freezer=daytime.freeze):
    state = state.resolve()
    # All fallible setup precedes the host's owned pause and graceful stop.
    frozen = freezer(state)
    plan = read(state / 'plan.json')
    if datetime.now().astimezone() >= datetime.fromisoformat(plan['stop_at']):
        raise RuntimeError('The daytime cutoff has passed; simulation unchanged')
    units = {}
    for name, moment, script, flag in (
        ('recovery', plan['watchdog_at'], 'host.py', '--recover'),
        ('review', plan['review_at'], 'campaign.py', '--review'),
    ):
        when = datetime.fromisoformat(moment).astimezone(ZoneInfo('America/New_York'))
        unit = f'microforge-{plan.get("timer_prefix", "daytime")}-{name}-{when:%Y%m%d}'
        subprocess.run(['systemd-run', '--user', '--unit=' + unit,
                        '--on-calendar=' + when.strftime('%Y-%m-%d %H:%M:%S America/New_York'),
                        '--timer-property=AccuracySec=1s', '--property=WorkingDirectory=' + str(ROOT),
                        *(['--property=Restart=on-failure', '--property=RestartSec=30s'] if name == 'recovery' else []),
                        '--collect', str(PYTHON), str(ROOT / 'research/overnight' / script),
                        '--state', str(state), flag], check=True)
        subprocess.run(['systemctl', '--user', 'is-active', unit + '.timer'], check=True)
        units[name] = unit + '.timer'
    if plan['inputs'] != daytime.data_inputs(state):
        raise RuntimeError('Frozen inputs changed; simulation unchanged')
    with (state / 'host.log').open('x') as stream:
        proc = subprocess.Popen([str(PYTHON), str(ROOT / 'research/overnight/host.py'), '--state', str(state)],
                                stdin=subprocess.DEVNULL, stdout=stream, stderr=subprocess.STDOUT,
                                start_new_session=True, cwd=ROOT)
    save(state / 'launch.json', {'pid': proc.pid, 'units': units, 'state': str(state), 'schedule': frozen})
    save(ROOT / 'research/overnight-runs/active.json', {'state': str(state), 'campaign_id': plan['campaign_id']})
    return {'pid': proc.pid, 'units': units, **frozen}


if __name__ == '__main__':
    import json
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--state', type=Path, required=True)
    print(json.dumps(launch(parser.parse_args().state), indent=2))
