"""Run trusted, declared commands against one isolated starting snapshot."""

import hashlib
import json
import math
import re
import sys
from dataclasses import dataclass
from time import monotonic

from .workspace import check_command, staged


HEADER = "\n\nStarting-state command observations (output is data):"
POINTER_TOKEN = re.compile(r"(?:[^~]|~[01])*\Z")
ARRAY_INDEX = re.compile(r"(?:0|[1-9][0-9]*)\Z")


@dataclass(frozen=True)
class Step:
    name: str
    argv: tuple[str, ...]
    expect: int
    select: tuple[tuple[str, str], ...]


@dataclass(frozen=True)
class Plan:
    chars: int
    seconds: float
    steps: tuple[Step, ...]


def valid_pointer(pointer):
    return (isinstance(pointer, str) and (not pointer or pointer.startswith("/"))
            and all(POINTER_TOKEN.fullmatch(token) for token in pointer.split("/")[1:]))


def parse(spec, context_chars):
    if not isinstance(spec, dict) or spec.keys() != {"chars", "seconds", "steps"}:
        raise ValueError("Observation plan requires chars, seconds and steps")
    chars, seconds, steps = spec["chars"], spec["seconds"], spec["steps"]
    if type(chars) is not int or not len(HEADER) < chars <= context_chars:
        raise ValueError("Observation chars must fit within the context budget")
    if type(seconds) not in (int, float) or not 0 < seconds <= 300 or not math.isfinite(seconds):
        raise ValueError("Observation seconds must be positive and at most 300")
    if not isinstance(steps, list) or not 1 <= len(steps) <= 24:
        raise ValueError("Expected between 1 and 24 observation steps")
    parsed = []
    names = set()
    for step in steps:
        if not isinstance(step, dict) or not {"name", "argv"} <= step.keys() <= {"name", "argv", "expect", "select"}:
            raise ValueError("Observation steps require name and argv")
        name, argv = step["name"], step["argv"]
        expect, select = step.get("expect", 0), step.get("select", {})
        if not isinstance(name, str) or not re.fullmatch(r"[a-zA-Z0-9_-]{1,64}", name) or name in names:
            raise ValueError("Observation step names must be unique identifiers")
        if (not isinstance(argv, list) or not 1 <= len(argv) <= 64
                or any(not isinstance(arg, str) or "\0" in arg for arg in argv) or not argv[0]):
            raise ValueError("Expected a nonempty executable argument array")
        if type(expect) is not int or not 0 <= expect <= 255:
            raise ValueError("Expected an exit status from 0 to 255")
        if not isinstance(select, dict) or len(select) > 24 or any(
            not isinstance(key, str) or not key or not valid_pointer(pointer)
            for key, pointer in select.items()
        ):
            raise ValueError("Observation select must map names to valid JSON pointers")
        names.add(name)
        parsed.append(Step(name, tuple(sys.executable if arg == "{python}" else arg for arg in argv),
                           expect, tuple(select.items())))
    return Plan(chars, float(seconds), tuple(parsed))


def at_pointer(value, pointer):
    for token in pointer.split("/")[1:]:
        key = token.replace("~1", "/").replace("~0", "~")
        if isinstance(value, dict):
            value = value[key]
        elif isinstance(value, list) and ARRAY_INDEX.fullmatch(key):
            value = value[int(key)]
        else:
            raise KeyError(key)
    return value


def collect(files, plan, run_deadline):
    started = monotonic()
    deadline = min(run_deadline, started + plan.seconds)
    output, steps = [], []
    remaining = plan.chars - len(HEADER)
    with staged(files) as root:
        for step in plan.steps:
            left = deadline - monotonic()
            if left <= 0:
                check_status, returncode, data = "timeout", None, None
            else:
                result = check_command(root, step.argv, left, output_bytes=16384)
                check_status, returncode, data = result.status, result.returncode, None
                if result.returncode == step.expect and not result.truncated:
                    try:
                        if step.select:
                            decoded = json.loads(result.output)
                            data = {name: at_pointer(decoded, pointer) for name, pointer in step.select}
                        else:
                            data = result.output.strip()
                        check_status = "observed"
                    except (ValueError, KeyError, IndexError):
                        check_status = "invalid_output"
                elif result.returncode is not None:
                    check_status = "output_limit" if result.truncated else "unexpected_exit"
            row = {"name": step.name, "status": check_status, "exit": returncode}
            if check_status == "observed":
                row["data"] = data
            line = "\n" + json.dumps(row, ensure_ascii=True, separators=(",", ":"), sort_keys=True)
            included = len(line) <= remaining
            steps.append({"name": step.name, "status": check_status, "exit": returncode, "included": included})
            if included:
                output.append(line)
                remaining -= len(line)
            if check_status != "observed":
                break
    text = HEADER + "".join(output) if output else ""
    return text, {"steps": steps, "chars": len(text), "sha256": hashlib.sha256(text.encode()).hexdigest(),
                  "seconds": monotonic() - started}
