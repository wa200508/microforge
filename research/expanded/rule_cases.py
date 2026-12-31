"""Matched public and withheld probe inputs for executable predictions."""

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

from research.expanded.causal_cases import count, run
from research.expanded.prediction_cases import PANEL, SPREAD_READINGS


NAMES = ("quarry", "spread")
PHASES = ("after-read", "before-commit", "after-commit", "after-stage", "after-publish")
QUARRY_PROBES = {
    "public": {"before_commit": ("before-commit", 2), "before_receipt": ("after-commit", 2),
               "after_receipt": ("after-publish", 2)},
    "transfer": {"early_read": ("after-read", 1), "late_stage": ("after-stage", 3),
                 "after_commit_many": ("after-commit", 4), "after_publish_many": ("after-publish", 7),
                 "before_commit_many": ("before-commit", 5)},
}
SPREAD_PROBES = {
    "public": SPREAD_READINGS,
    "transfer": {"negative_offset": (-2**30, -2**30 - 1.0), "ties_at_small_scale": (0.5, 1.5),
                 "constant": (9.0, 9.0), "large_square_overflow": (1e155, math.nextafter(1e155, math.inf)),
                 "moderate_offset": (2**20, 2**20 + 1.0)},
}
PARAMETERS = {
    "quarry": {
        "rows": "Number of rows in a batch. Repeat the same input after the selected interruption.",
        "past_commit": "The interruption point is after the ordinary SQLite commit boundary.",
        "past_publish": "The interruption point is after the final receipt has been made visible.",
    },
    "spread": {"left": "First reading as a binary64 float.", "right": "Second reading as a binary64 float."},
}
RETURN_TYPES = {
    "quarry": "Return the integer row count after repeating the batch. Use None if the hypothesis is unspecified.",
    "spread": "Return 'positive' or 'zero' for the resulting variance. Use None if the hypothesis is unspecified.",
}


def probes(name, group):
    if name == "spread":
        return {key: {"left": float(pair[0]), "right": float(pair[1])} for key, pair in SPREAD_PROBES[group].items()}
    return {key: {"rows": rows, "past_commit": PHASES.index(point) >= 2, "past_publish": point == "after-publish"}
            for key, (point, rows) in QUARRY_PROBES[group].items()}


def labels(name, inputs):
    if name == "spread":
        return ("zero", "positive")
    return (str(inputs["rows"]), str(inputs["rows"] * 2))


def reference(name, values):
    if name == "quarry":
        rows = values["rows"]
        ordinary = rows * (2 if values["past_commit"] else 1)
        return {"a": str(ordinary), "b": str(rows if values["past_publish"] else ordinary),
                "c": None if values["past_publish"] else str(rows)}
    left, right = values["left"], values["right"]
    mean = (left + right) / 2
    raw = (left * left + right * right) / 2 - mean * mean
    centered = ((left - mean) * (left - mean) + (right - mean) * (right - mean)) / 2
    return {"a": "zero" if round(left) == round(right) else "positive",
            "b": "positive" if raw > 0 else "zero", "c": "positive" if centered > 0 else "zero"}


def observe(name, group, probe, root):
    if name == "spread":
        values = probes(name, group)[probe]
        pair = [values["left"], values["right"]]
        command = ("from spread import summarize; import json, sys; "
                   "print(json.dumps(summarize(json.loads(sys.argv[1]))))")
        result = check_command(root, (sys.executable, "-c", command, json.dumps(pair)), 10)
        if result.status != "passed" or result.truncated:
            raise ValueError(f"Spread command failed ({result.status})")
        variance = json.loads(result.output)["variance"]
        if not math.isfinite(variance) or variance < 0:
            raise ValueError("Spread returned an unexpected variance")
        exact = ((Fraction(pair[1]) - Fraction(pair[0])) / 2) ** 2
        return {"probe": probe, "outcome": "positive" if variance > 0 else "zero",
                "variance": variance, "exact_variance": str(exact)}

    point, rows = QUARRY_PROBES[group][probe]
    (root / "input.json").write_text(json.dumps([{"material": "sand", "units": row + 1} for row in range(rows)]),
                                     encoding="utf-8")
    (root / "store").mkdir()
    wrapper = ("import os, runpy, sys; os.environ['QUARRY_STOP'] = sys.argv.pop(1); "
               "runpy.run_path('quarry.py', run_name='__main__')")
    arguments = ("store", "import", "sample", "input.json")
    run(root, ("-c", wrapper, point, *arguments), 75)
    database = root / "store" / "quarry.db"
    before = count(database, "SELECT COUNT(*) FROM loads")
    receipt = (root / "store" / "receipts" / "sample.json").is_file()
    run(root, ("-c", wrapper, "", *arguments), 0)
    after = count(database, "SELECT COUNT(*) FROM loads")
    return {"probe": probe, "outcome": str(after), "rows_before_repeat": before, "receipt_before_repeat": receipt,
            "rows_after_repeat": after}


def public_packet(name):
    public = probes(name, "public")
    return {
        "question": PANEL[name].question, "hypotheses": PANEL[name].choices, "input_fields": PARAMETERS[name],
        "output": RETURN_TYPES[name],
        "probes": {key: {"inputs": inputs, "possible_outcomes": labels(name, inputs)} for key, inputs in public.items()},
    }
