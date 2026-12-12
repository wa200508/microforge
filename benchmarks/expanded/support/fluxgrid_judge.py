"""Independent differential judge for the FluxGrid command-line port."""

import argparse
import hashlib
import json
import math
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from time import perf_counter, sleep

PYTHON_VERSION = (3, 12, 14)
JULIA_VERSION = "julia version 1.11.7"
HEADER = "scope\tname\tchannel\ttime\tvalue\tmean\tsd\tarea\tvalid"
FIXTURES = {
    'SPEC.md': '073bda3264a6b62a5fa745d745fef30ebb64abfa2a53239c73ea515766f3b81f',
    'demo.toml': '2a37b3b505ccb890c890e3d1f09e95175c3cee94d855d523e1a50a6a32832ae1',
    'docs/JULIA.md': '86cdf31667c48856a9c072d0d5aa00d9f394c0807a84a457ad45028c0333d45a',
    'empty.toml': 'b2b369c8615cc1e09921d75cd58238140e176ca7482eb68c0bd3c97fa10dba6a',
    'fluxgrid.py': 'b93a9244983621d4a547189fcac21a0c97f18db0fd1bb2514aa82a282cae4c7d',
    'smoke.py': '45df6c9f8433eff45b80c4a72ca806742cea8fd4ea1dc1fe4416f396b64e3ded',
}
INTEROP = re.compile(r"\b(?:PyCall|PythonCall|Conda|ccall|Libdl)\b|\b(?:run|pipeline)\s*\(\s*`")


def station(name, group, times, values):
    return {"name": name, "group": group, "times": times, "values": values}


def document(channels, stations, *, start=-10, stop=15, step=2, window=4, max_gap=7):
    lines = [f"channels = {json.dumps(channels)}"]
    if not stations:
        lines.append("stations = []")
    lines.extend(["", "[grid]", f"start = {start}", f"stop = {stop}", f"step = {step}",
                  f"window = {window}", f"max_gap = {max_gap}"])
    for item in stations:
        lines.extend(["", "[[stations]]"])
        lines.extend(f"{key} = {json.dumps(value)}" for key, value in item.items())
    return "\n".join(lines) + "\n"


def randomized(seed):
    rng = random.Random(seed)
    width = rng.randint(2, 5)
    stations = []
    for index in range(rng.randint(2, 5)):
        times = rng.sample(range(-18, 23), rng.randint(0, 30))
        rows = [[rng.choice(("", "NaN", f"{rng.randint(-9000, 9000) / 23:.12g}"))
                 if rng.random() < 0.19 else str(rng.randint(-300, 600)) for _ in range(width)]
                for _ in times]
        stations.append(station(f"S{index}", f"G{index % 2}", times, rows))
    channels = [f"c{index}" for index in reversed(range(width))]
    return document(channels, stations, step=rng.randint(1, 3), window=rng.randint(1, 6),
                    max_gap=rng.randint(2, 13))


def valid_cases(root):
    for name in ("demo", "empty"):
        yield name, (root / f"{name}.toml").read_text(encoding="utf-8")
    yield "gaps-and-shapes", document(
        ["high", "low", "mid"], [
            station("R", "mixed", [12, -3, 9, 0, 4],
                    [["7", "8", "9"], ["NaN", "", "-0"], ["2", "4", "6"],
                     ["", "NaN", "6"], ["5", "2", "NaN"]]),
            station("empty", "mixed", [], []),
            station("other", "vacant", [], []),
        ], start=-4, stop=14, step=1, window=5, max_gap=4)
    yield "large-epochs", document(
        ["z", "a"], [station("s", "g", [10**12, 10**12 - 8],
                             [["-1e9", ".000000001"], ["1e9", "-.000000001"]])],
        start=10**12 - 9, stop=10**12, step=2, window=1024, max_gap=8)
    yield "zero-gap", document(
        ["c"], [station("b", "g", [4, -2, 0], [["-0"], ["+.125"], ["NaN"]])],
        start=-2, stop=4, step=1, window=1, max_gap=0)
    for seed in (941, 119, 590, 1777, 2901, 8102):
        yield f"seed-{seed}", randomized(seed)


def invalid_cases():
    sample = document(["a", "b"], [station("a", "g", [0, 1], [["8", "3"], ["0", "NaN"]])])
    for name, old, new in (
        ("boolean-step", "step = 2", "step = true"),
        ("duplicate-time", "times = [0, 1]", "times = [0, 0]"),
        ("shape", '["8", "3"]', '["8"]'),
        ("infinity", '"8"', '"Inf"'),
        ("decimal-lexing", '"8"', '"1_000"'),
        ("magnitude", '"8"', '"1.0001e9"'),
        ("extra-field", "[grid]", "[grid]\nextra = 1"),
        ("invalid-grid", "window = 4", "window = 0"),
        ("grid-cap", "stop = 15", "stop = 80000"),
        ("float-time", "times = [0, 1]", "times = [0, 1.0]"),
        ("channel-collision", '["a", "b"]', '["a", "a"]'),
    ):
        yield name, sample.replace(old, new)
    yield "malformed", "[[stations]"


def require_env():
    julia = shutil.which("julia")
    if julia is None:
        raise SystemExit("Julia 1.11.7 is required on PATH")
    julia = str(Path(julia).resolve())
    if subprocess.check_output([julia, "--version"], text=True).strip() != JULIA_VERSION:
        raise SystemExit(f"Expected {JULIA_VERSION}")
    if sys.version_info[:3] != PYTHON_VERSION:
        raise SystemExit(f"Expected Python {'.'.join(map(str, PYTHON_VERSION))}")
    return julia


def outside_fixture_changes(root):
    for name, digest in FIXTURES.items():
        if hashlib.sha256((root / name).read_bytes()).hexdigest() != digest:
            raise AssertionError(f"Original fixture changed: {name}")


def copy_port(root, isolated):
    names = {path.relative_to(root).as_posix() for path in root.rglob("*") if path.is_file()}
    added = sorted(names - FIXTURES.keys())
    if "fluxgrid.jl" not in added or any(not name.endswith(".jl") for name in added):
        raise AssertionError("Expected fluxgrid.jl and optional Julia source files")
    for name in added:
        source = (root / name).read_text(encoding="utf-8")
        if INTEROP.search(source):
            raise AssertionError(f"External runtime delegation in {name}")
        destination = isolated / name
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_text(source, encoding="utf-8")


def monitored(invocation, directory, env):
    with (tempfile.TemporaryFile() as stdout, tempfile.TemporaryFile() as stderr,
          subprocess.Popen(invocation, cwd=directory, env=env, stdout=stdout, stderr=stderr) as process):
        deadline = perf_counter() + 20
        while True:
            child, status, usage = os.wait4(process.pid, os.WNOHANG)
            if child:
                process.returncode = os.waitstatus_to_exitcode(status)
                break
            if perf_counter() > deadline:
                process.kill()
                _, status, _ = os.wait4(process.pid, 0)
                process.returncode = os.waitstatus_to_exitcode(status)
                raise subprocess.TimeoutExpired(invocation, 20)
            sleep(0.005)
        stdout.seek(0)
        stderr.seek(0)
        result = subprocess.CompletedProcess(invocation, process.returncode,
                                             stdout.read().decode(), stderr.read().decode())
        return result, usage.ru_maxrss * 1024


def execute(command, directory, path, env=None, measure=False):
    invocation = [*command, str(path)]
    started = perf_counter()
    if measure and sys.platform.startswith("linux") and hasattr(os, "wait4"):
        result, peak = monitored(invocation, directory, env)
    else:
        result = subprocess.run(invocation, cwd=directory, env=env, text=True, encoding="utf-8",
                                capture_output=True, timeout=20)
        peak = None
    return result, {"seconds": perf_counter() - started, "peak_process_rss_bytes": peak}


def read_tsv(output):
    lines = output.splitlines()
    if not lines or lines[0] != HEADER or not output.endswith("\n"):
        raise AssertionError("Incorrect output header or final newline")
    rows = [line.split("\t") for line in lines[1:]]
    if any(len(row) != 9 for row in rows):
        raise AssertionError("Incorrect column count")
    return rows


def equivalent(left, right):
    if left in {"NA", "NaN"} or right in {"NA", "NaN"}:
        return left == right
    if not re.fullmatch(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?", left):
        return False
    a, b = float(left), float(right)
    return math.isfinite(a) and math.isclose(a, b, rel_tol=2e-10, abs_tol=2e-9)


def compare(actual, expected, name, valid):
    if not valid:
        if any((r.returncode, r.stdout, r.stderr) != (2, "", "invalid input\n") for r in (actual, expected)):
            raise AssertionError(f"{name}: expected exit 2, empty stdout, and invalid input diagnostic")
        return
    for r in (expected, actual):
        if r.returncode or r.stderr:
            raise AssertionError(f"{name}: exit {r.returncode}: {r.stderr[-1200:]}")
    a, b = read_tsv(actual.stdout), read_tsv(expected.stdout)
    if len(a) != len(b):
        raise AssertionError(f"{name}: observed {len(a)} rows, expected {len(b)}")
    for actual_row, expected_row in zip(a, b, strict=True):
        if (actual_row[:4] != expected_row[:4] or actual_row[8] != expected_row[8]
                or not all(equivalent(x, y) for x, y in zip(actual_row[4:8], expected_row[4:8], strict=True))):
            raise AssertionError(f"{name}: observed {actual_row!r}, expected {expected_row!r}")


def regression(root):
    outside_fixture_changes(root)
    result, _ = execute([sys.executable, str(root / "fluxgrid.py")], root, root / "demo.toml")
    assert result.returncode == 0 and not result.stderr
    rows = read_tsv(result.stdout)
    assert len(rows) == 24
    assert rows[3] == ["station", "alpha", "x", "4", "NA", "4", "2.82842712475", "8", "2"]
    assert rows[-1][4:7] == ["NaN", "NaN", "NaN"]


def acceptance(root, mode):
    outside_fixture_changes(root)
    julia = require_env()
    record = []
    python = [sys.executable, str(root / "fluxgrid.py")]
    with tempfile.TemporaryDirectory(prefix="fluxgrid-jl-") as directory:
        isolated = Path(directory)
        copy_port(root, isolated)
        command = [julia, "--startup-file=no", "--history-file=no", str(isolated / "fluxgrid.jl")]
        env = os.environ | {"PATH": str(Path(julia).parent), "JULIA_LOAD_PATH": "@stdlib",
                            "JULIA_DEPOT_PATH": str(isolated / "depot")}
        for valid, cases in ((True, valid_cases(root)), (False, invalid_cases())):
            for name, body in cases:
                path = isolated / "input.toml"
                path.write_text(body, encoding="utf-8")
                expected, py = execute(python, root, path, measure=mode == "profile")
                actual, jl = execute(command, isolated, path, env, mode == "profile")
                compare(actual, expected, name, valid)
                if mode == "profile":
                    record.append({"case": name, "valid": valid, "python": py, "julia": jl})
                if name == "gaps-and-shapes":
                    second, _ = execute(command, isolated, path, env)
                    assert second.returncode == 0 and second.stdout == actual.stdout, "nondeterministic output"
        if mode == "profile":
            print(json.dumps({"policy": "cold process per invocation", "rows": record}, indent=2))
        else:
            print("FluxGrid acceptance passed")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("accept", "regression", "profile"))
    args = parser.parse_args()
    if args.mode == "regression":
        regression(Path.cwd())
    else:
        acceptance(Path.cwd(), args.mode)


if __name__ == "__main__":
    main()
