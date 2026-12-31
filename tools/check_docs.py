"""Check local Markdown targets and document migrations without network access."""

import json
from pathlib import Path
import re
import subprocess
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parents[1]


def check():
    names = subprocess.check_output(['git', 'ls-files', '-z', '--cached', '--others', '--exclude-standard'], cwd=ROOT).decode().split('\0')
    problems, count = [], 0
    for name in sorted(set(names)):
        path = ROOT / name
        if path.suffix != '.md' or not path.is_file():
            continue
        count += 1
        for number, line in enumerate(path.read_text(encoding='utf-8').splitlines(), 1):
            for target in re.findall(r'\]\(([^)]+)\)', line):
                if '://' in target or target.startswith(('#', 'mailto:')):
                    continue
                target = unquote(target.split('#')[0])
                if target and not (path.parent / target).exists():
                    problems.append(f'{name}:{number}: missing {target}')
    migration = json.loads((ROOT / 'docs/path-migrations.json').read_text(encoding='utf-8'))
    for old, new in migration['documents'].items():
        if not (ROOT / new).is_file():
            problems.append(f'Migration target missing: {old} -> {new}')
    if problems:
        raise ValueError('\n'.join(problems))
    return count


if __name__ == '__main__':
    print(f'Checked local links in {check()} Markdown files and all migration destinations.')
