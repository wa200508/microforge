"""Run the same offline check groups locally and in CI, without shell commands."""

import argparse
import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import tempfile
from time import monotonic

ROOT = Path(__file__).resolve().parents[1]
CATALOGUE = Path(__file__).with_name('checks.json')


def catalogue():
    result = json.loads(CATALOGUE.read_text(encoding='utf-8'))
    if result.get('schema') != 1 or set(result['suites']) != {'unit', 'docs', 'engineering', 'research'}:
        raise ValueError('Invalid check catalogue')
    for checks in result['suites'].values():
        for check in checks:
            if not check['argv'] or not all(isinstance(arg, str) for arg in check['argv']):
                raise ValueError('Checks need explicit argument arrays')
    return result


def run(selected, *, log_directory=None, listing=False):
    spec = catalogue()
    groups = list(spec['suites']) if 'all' in selected else list(dict.fromkeys(selected))
    if listing:
        for group in groups:
            print(f'[{group}]')
            for check in spec['suites'][group]:
                print('  ' + shlex.join(check['argv']))
        return 0
    current_python = '.'.join(map(str, sys.version_info[:3]))
    for group in groups:
        pinned = spec.get('python_versions', {}).get(group)
        if pinned and pinned != current_python:
            print(f'{group} checks require Python {pinned}; invoking Python is {current_python}.', file=sys.stderr)
            return 2
    required = set().union(*(set(spec['requirements'][name]) for name in groups))
    missing = sorted(name for name in required if shutil.which(name) is None)
    if missing:
        print('Missing executables for selected checks: ' + ', '.join(missing), file=sys.stderr)
        return 2
    environment = os.environ.copy()
    environment['PYTHONPATH'] = os.pathsep.join([str(ROOT / 'src'), str(ROOT), environment.get('PYTHONPATH', '')])
    failures, count = [], 0
    with tempfile.TemporaryDirectory(prefix='microforge-checks-') as temporary:
        work = Path(temporary)
        logs = Path(log_directory).resolve() if log_directory else work / 'logs'
        logs.mkdir(parents=True, exist_ok=True)
        substitutions = {'python': sys.executable, 'temp': str(work), 'root': str(ROOT)}
        for group in groups:
            for index, check in enumerate(spec['suites'][group], 1):
                count += 1
                identity = f'{group}-{index:02d}'
                argv = [arg.format_map(substitutions) for arg in check['argv']]
                log = logs / (identity + '.log')
                started = monotonic()
                with log.open('wb') as stream:
                    if check.get('stdout'):
                        destination = Path(check['stdout'].format_map(substitutions))
                        destination.parent.mkdir(parents=True, exist_ok=True)
                        with destination.open('wb') as output:
                            code = subprocess.run(argv, cwd=ROOT, env=environment, stdout=output, stderr=stream).returncode
                    else:
                        code = subprocess.run(argv, cwd=ROOT, env=environment, stdout=stream, stderr=subprocess.STDOUT).returncode
                print(f'{"PASS" if code == 0 else "FAIL"} {identity} {check["name"]} ({monotonic() - started:.1f}s)', flush=True)
                if code:
                    failures.append(identity)
                    tail = log.read_text(encoding='utf-8', errors='replace').splitlines()[-45:]
                    print('\n'.join(tail), file=sys.stderr)
        print(f'{count - len(failures)}/{count} checks passed.')
        if log_directory:
            print('Logs: ' + str(logs))
    return 1 if failures else 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--suite', action='append', choices=('unit', 'docs', 'engineering', 'research', 'all'))
    parser.add_argument('--list', action='store_true', help='List selected commands without executing them')
    parser.add_argument('--log-dir', type=Path, help='Keep per-check logs outside the temporary directory')
    args = parser.parse_args()
    return run(args.suite or ['unit', 'docs'], log_directory=args.log_dir, listing=args.list)


if __name__ == '__main__':
    raise SystemExit(main())
