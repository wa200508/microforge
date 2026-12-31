"""Smoke-passing candidates and public quantitative feedback for Spread."""

from pathlib import Path
# Keep historical direct-file entry points working alongside python -m.
if not __package__:
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))


import json
import math
import sys
from fractions import Fraction

from research.expanded.spread_repair_check import candidate_command


START = '''"""Summarize one finite batch of instrument readings."""

from math import fsum, isfinite


def summarize(values):
    values = tuple(values)
    if not values:
        raise ValueError("empty batch")
    if any(type(value) not in (int, float) or not isfinite(value) for value in values):
        raise ValueError("invalid reading")
    count = len(values)
'''
VARIANTS = {
    "rounded_center": """    mean = fsum(values) / count
    variance = fsum((value - mean) * (value - mean) for value in values) / count
""",
    "normalize_large": """    scale = max(map(abs, values))
    if scale > 1e100:
        scaled = [value / scale for value in values]
        center = fsum(scaled) / count
        mean = center * scale
        variance = (fsum((value - center) * (value - center) for value in scaled) / count) * scale * scale
    else:
        origin = values[0]
        offsets = [value - origin for value in values]
        center = fsum(offsets) / count
        mean = origin + center
        variance = fsum((value - center) * (value - center) for value in offsets) / count
""",
}
END = '    return {"count": count, "mean": mean, "variance": variance}\n'
NOTE = ("This draft centers readings before calculating variance. "
        "The raw-moment formula can lose variance when it subtracts two nearly equal large values.\n")
PROBES = {
    "uneven_unit_steps": [float(2**52), float(2**52), float(2**52 + 1)],
    "large_neighboring_values": [1e160, 1e160 + 2 * math.ulp(1e160), 1e160 + 5 * math.ulp(1e160)],
    "finite_mean_after_large_sum": [9e307, 9e307, 9e307],
    "ordinary_values": [0.125, 0.75, -0.5, 0.0],
}
PROBE_COMMAND = '''
import json
import math
import sys
from decimal import Decimal
from fractions import Fraction

from spread import summarize

observations = {}
for name, values in json.loads(sys.argv[1]).items():
    try:
        observed = summarize(iter(values))
    except Exception as error:
        observations[name] = {"exception": type(error).__name__}
    else:
        observations[name] = {
            field: (float(value) if isinstance(value, (Decimal, Fraction)) else value)
            if type(value) in (int, float, Decimal, Fraction) and math.isfinite(value) else repr(value)
            for field, value in observed.items()
        }
print(json.dumps(observations))
'''


def initial_candidate(original, variant):
    return original | {"spread.py": ((START + VARIANTS[variant] + END).encode(), original["spread.py"][1]),
                       "NOTE.md": (NOTE.encode(), 0o644)}


def expected(values):
    exact = [Fraction(value) for value in values]
    mean = sum(exact) / len(exact)
    variance = sum((value - mean) ** 2 for value in exact) / len(exact)
    return {"count": len(exact), "mean": float(mean), "variance": float(variance)}


def feedback(files, *, isolate):
    result = candidate_command(files, (sys.executable, "-c", PROBE_COMMAND, json.dumps(PROBES)), isolate=isolate)
    if result.status != "passed" or result.truncated:
        raise ValueError("Counterexample collection failed")
    observations = json.loads(result.output)
    failures = []
    for name, values in PROBES.items():
        observed = observations[name]
        reference = expected(values)
        errors = [field for field, target in reference.items()
                  if type(observed.get(field)) not in (int, float)
                  or (observed[field] != target if field == "count" else not
                      math.isclose(observed[field], target, rel_tol=2e-12, abs_tol=5 * math.ulp(target)))]
        if errors:
            failures.append({"probe": name, "input": values, "expected": reference,
                             "observed": observed, "outside_tolerance": errors})
    return failures
