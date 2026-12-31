"""Public probes and offline reference predictions for the prediction study."""

from pathlib import Path
# Keep historical direct-file entry points working alongside python -m.
if not __package__:
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))


import json
import math
import sys
from fractions import Fraction

from microforge.workspace import check_command

from research.expanded.causal_cases import ANSWERS, CASES, EXPECTED, Case, observe
from research.expanded.causal_prediction_audit import IMPLICATIONS


SPREAD_READINGS = {
    "offset_fraction": (2**30, 2**30 + 0.5),
    "near_zero": (0.0, 0.5),
    "offset_integer": (2**30, 2**30 + 1.0),
}
SPREAD = Case(
    "spread",
    "Distinguish mechanisms that could account for a zero population variance on two different readings.",
    {
        "a": "Round the readings to whole numbers, with ties rounded to even. Then compute the centered variance exactly.",
        "b": "Use binary64 to subtract the squared mean from the mean of the squared readings. Clip negative results to zero.",
        "c": "Use binary64 to compute the mean and then average the squared deviations of the original readings from that mean.",
    },
    (),
    {name: f"Calculate the variance of the pair {list(pair)}." for name, pair in SPREAD_READINGS.items()},
    {"zero": "The reported population variance is zero.", "positive": "The reported population variance is positive."},
)
PANEL = CASES | {"spread": SPREAD}

# Frozen before current inference. Use these predictions only in the offline
# assessor and authored controls. None denotes an unspecified consequence.
REFERENCE = IMPLICATIONS | {
    "spread": {
        "offset_fraction": {"a": "zero", "b": "zero", "c": "positive"},
        "near_zero": {"a": "zero", "b": "positive", "c": "positive"},
        "offset_integer": {"a": "positive", "b": "zero", "c": "positive"},
    }
}
DIAGNOSES = ANSWERS | {"spread": "b"}
CONTROL_OUTCOMES = EXPECTED | {
    "spread": {probe: row["b"] for probe, row in REFERENCE["spread"].items()}
}


def observe_probe(name, root, probe):
    if name != "spread":
        return observe(name, root, probe)
    pair = SPREAD_READINGS[probe]
    command = ("from spread import summarize; import json, sys; "
               "print(json.dumps(summarize(json.loads(sys.argv[1]))))")
    trial = check_command(root, (sys.executable, "-c", command, json.dumps(pair)), 10)
    if trial.status != "passed" or trial.truncated:
        raise ValueError(f"Spread probe failed its execution contract ({trial.status})")
    measured = json.loads(trial.output)["variance"]
    if not math.isfinite(measured) or measured < 0:
        raise ValueError("Spread probe produced an unexpected variance")
    expected = ((Fraction(pair[1]) - Fraction(pair[0])) / 2) ** 2
    return {"probe": probe, "outcome": "positive" if measured > 0 else "zero",
            "variance": measured, "exact_variance": str(expected)}
