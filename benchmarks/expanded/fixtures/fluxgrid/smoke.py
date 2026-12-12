"""Public smoke test for the Julia CLI using the included demo."""
import math
import subprocess
import sys


def execute(*command):
    result = subprocess.run(command, text=True, capture_output=True, timeout=20)
    if result.returncode:
        raise SystemExit(f"CLI exited {result.returncode}\n{result.stderr[-1800:]}")
    return [line.split("\t") for line in result.stdout.splitlines()]


def close(left, right):
    return math.isclose(float(left), float(right), rel_tol=1e-9, abs_tol=1e-10)


expected = execute(sys.executable, "fluxgrid.py", "demo.toml")
actual = execute("julia", "--startup-file=no", "fluxgrid.jl", "demo.toml")
if len(expected) != len(actual):
    raise SystemExit(f"Expected {len(expected)} TSV lines, got {len(actual)}")
if actual[0] != expected[0]:
    raise SystemExit(f"Incorrect header: {actual[0]!r}")
for a, b in zip(actual[1:], expected[1:], strict=True):
    if (len(a) != 9 or a[:4] != b[:4] or a[8] != b[8]
            or any(x != y and (x in {"NA", "NaN"} or y in {"NA", "NaN"} or not close(x, y))
                   for x, y in zip(a[4:8], b[4:8], strict=True))):
        raise SystemExit(f"Expected {b!r}, got {a!r}")
