"""Bounded commands and PID-identity-aware worker cleanup."""

import os
from pathlib import Path
import signal
import subprocess
import time


def command(args, timeout=30):
    return subprocess.run(args, check=True, capture_output=True, text=True, timeout=timeout)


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
