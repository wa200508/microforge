"""Read-only research status commands. Live campaign actions have separate entry points."""

import argparse
import json
from pathlib import Path
import shutil
import sys

from research.runtime.jsonio import read


def campaign_status(state):
    state = Path(state)
    plan = read(state / 'plan.json')
    host = read(state / 'host-status.json')
    summary = read(state / 'summary.json')
    publication = read(state / 'published.json') if (state / 'published.json').exists() else {}
    disk = shutil.disk_usage(state)
    return {
        'campaign_id': plan['campaign_id'],
        'phase': host.get('phase'),
        'updated_at': host.get('updated_at'),
        'source_revision': plan.get('source_base'),
        'progress': {name: summary[name] for name in ('completed', 'queued', 'pending', 'errors')},
        'active_entry': host.get('active_entry'),
        'simulation_resumed': host.get('simulation_resumed'),
        'server_override_active': host.get('server_override_active'),
        'publication_commit': publication.get('commit'),
        'notification_recorded': (state / 'email-sent.json').exists(),
        'disk_free_bytes': disk.free,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    status = commands.add_parser('status', help='Inspect recorded campaign progress and recovery state')
    status.add_argument('--state', required=True, type=Path)
    status.add_argument('--json', action='store_true', help='Print machine-readable whitelisted fields')
    args = parser.parse_args()
    try:
        result = campaign_status(args.state)
    except (OSError, ValueError, KeyError) as error:
        print(f'Cannot read campaign status: {error}', file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(result, indent=2))
    else:
        progress = result['progress']
        print(f'Campaign {result["campaign_id"]}: {result["phase"]}')
        print(f'{progress["completed"]}/{progress["queued"]} completed; {progress["pending"]} pending; {progress["errors"]} execution errors')
        print(f'Active entry: {result["active_entry"] or "none recorded"}')
        print(f'Simulation resumed: {result["simulation_resumed"]}; server override active: {result["server_override_active"]}')
        print(f'Recorded at: {result["updated_at"]}; disk available: {result["disk_free_bytes"] / 2**30:.1f} GiB')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
