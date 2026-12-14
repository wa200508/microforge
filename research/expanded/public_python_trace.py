"""Collect relative Python call edges from trusted public workload commands."""

import json
import sys
from pathlib import Path

from microforge.workspace import check_command, staged


TRACE_FILE = ".microforge-public-trace.json"
RECORD = r'''
import inspect
import json
import os
import runpy
import sys
from pathlib import Path

output, allowed, module, *args = sys.argv[1:]
paths = {os.path.abspath(path): path for path in json.loads(allowed)}
calls, invocations, edges, effects = set(), set(), set(), set()
references = {}

def reference(frame):
    code = frame.f_code
    if code not in references:
        path = paths.get(os.path.abspath(code.co_filename))
        references[code] = f"{path}:{code.co_qualname}" if path else None
    return references[code]

def capture(frame, event, arg):
    if event == "call" and (callee := reference(frame)):
        calls.add(callee)
        if frame.f_code.co_flags & inspect.CO_NEWLOCALS:
            invocations.add(callee)
        if frame.f_back and (caller := reference(frame.f_back)):
            edges.add((caller, callee))

def audit(event, args):
    if event in {"os.rename", "sqlite3.connect"}:
        frame = sys._getframe(1)
        chain = []
        while frame and len(chain) < 6 and (caller := reference(frame)):
            chain.append(caller)
            frame = frame.f_back
        if chain:
            effects.add((event, *chain))

sys.argv = [module, *args]
sys.addaudithook(audit)
sys.setprofile(capture)
try:
    runpy.run_module(module, run_name="__main__", alter_sys=True)
finally:
    sys.setprofile(None)
    if len(calls) + len(invocations) + len(edges) + len(effects) > 4096:
        raise ValueError("Public trace exceeded its record limit")
    Path(output).write_text(json.dumps({"calls": sorted(calls), "invocations": sorted(invocations), "edges": sorted(edges),
                                       "effects": sorted(effects)}), encoding="utf-8")
'''


def collect(files, steps):
    """Trace declared `python -m` steps in an isolated workspace, sans payloads."""
    if TRACE_FILE in files:
        raise ValueError("Public trace output collides with the starting snapshot")
    allowed = json.dumps(sorted(path for path in files if path.endswith(".py")))
    records = {}
    with staged(files) as root:
        for step in steps:
            if len(step.argv) < 3 or step.argv[:2] != (sys.executable, "-m"):
                raise ValueError("Public tracing requires a declared Python module command")
            path = root / TRACE_FILE
            path.unlink(missing_ok=True)
            wrapped = (sys.executable, "-c", RECORD, TRACE_FILE, allowed, *step.argv[2:])
            checked = check_command(root, wrapped, 10, output_bytes=32768)
            if (checked.returncode != step.expect or checked.truncated or not path.is_file()
                    or path.stat().st_size > 512_000):
                raise ValueError(f"Public trace failed for {step.name}: {checked.status}, {checked.returncode}")
            records[step.name] = json.loads(Path(path).read_text(encoding="utf-8"))
    return records


def evidence_for(references, records):
    facts = {}
    for ref in sorted(references):
        paths = {(event, tuple(chain)) for row in records.values()
                 for event, *chain in row["effects"] if ref in chain}
        facts[ref] = {"executed_in": [step for step, row in records.items() if ref in row["calls"]],
                      "invoked_in": [step for step, row in records.items() if ref in row["invocations"]],
                      "callers": sorted({a for row in records.values() for a, b in row["edges"] if b == ref}),
                      "callees": sorted({b for row in records.values() for a, b in row["edges"] if a == ref}),
                      "effect_paths": [{"event": event, "from_effect_to_caller": chain} for event, chain in sorted(paths)]}
    return facts


def distinguishes(facts, current, proposal, *, invocations_only=False):
    incumbent, contender = facts[current], facts[proposal]
    visits = "invoked_in" if invocations_only else "executed_in"
    if invocations_only and not contender[visits]:
        return False
    return (bool(set(contender[visits]) - set(incumbent[visits]))
            or any(current not in row["from_effect_to_caller"] for row in contender["effect_paths"]))
