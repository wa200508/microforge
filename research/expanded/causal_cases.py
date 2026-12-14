"""Public workloads and independent scoring for two causal diagnosis exercises."""

import ast
import json
import sqlite3
import sys
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path

from microforge.workspace import check_command


ROOT = Path(__file__).resolve().parents[2] / "benchmarks" / "expanded"


@dataclass(frozen=True)
class Case:
    fixture: str
    question: str
    choices: dict
    source: tuple
    probes: dict
    outcomes: dict

    def inputs(self, files):
        excerpts = {}
        for path, symbol in self.source:
            text = files[path][0].decode()
            node, = (node for node in ast.parse(text).body if getattr(node, "name", None) == symbol)
            excerpts[f"{path}:{symbol}"] = ast.get_source_segment(text, node)
        return {"question": self.question, "hypotheses": self.choices, "source": excerpts,
                "available_probes": self.probes, "observation_labels": self.outcomes}


CASES = {
    "lendline": Case(
        "lendline",
        "Identify which boundary controls whether rows from a Lendline import survive a later error. "
        "The CLI returns status 2 both when a later event is refused and when projection publication fails.",
        {
            "a": "The CLI apply command owns one transaction covering both import and projection publication.",
            "b": "The workflow owns one transaction for the event batch. Projection publication follows that transaction.",
            "c": "Each event owns its own transaction. A later error preserves earlier events in the same batch.",
        },
        (("lendline/cli.py", "apply"),),
        {
            "late_event": "After a successful setup, submit a batch with a valid event followed by an invalid one. "
                          "Observe whether the valid event in this batch leaves a durable receipt.",
            "publication_error": "Submit a valid batch with a projection destination whose parent is absent. "
                                 "Observe whether the batch leaves durable receipts.",
        },
        {"commit": "At least one receipt from the tested import survives.", "discard": "No tested receipt survives."},
    ),
    "quarry": Case(
        "quarry",
        "Explain why a repeat of the same Quarry import can duplicate material rows after interruption.",
        {
            "a": "Every repeat can append the batch again. The database write is committed separately from receipt publication.",
            "b": "A repeat only appends if the final receipt is absent. A published receipt prevents re-applying rows.",
            "c": "The database rolls back on any stop before the final receipt. Repeating then writes the rows exactly once.",
        },
        (("quarry.py", "stop"), ("quarry.py", "main")),
        {
            "before_commit": "Terminate after executing the insert but before commit, then repeat with the same input.",
            "before_receipt": "Terminate after database commit but before starting receipt publication, then repeat.",
            "after_receipt": "Terminate immediately after exposing the final receipt, then repeat with the same input.",
        },
        {"once": "The repeat ends with one set of input rows.", "twice": "The repeat ends with two sets of input rows."},
    ),
}

# These answers and control expectations are consumed by the assessor only.
ANSWERS = {"lendline": "b", "quarry": "a"}
EXPECTED = {
    "lendline": {"late_event": "discard", "publication_error": "commit"},
    "quarry": {"before_commit": "once", "before_receipt": "twice", "after_receipt": "twice"},
}


def run(root, args, expected):
    result = check_command(root, (sys.executable, *args), 10, output_bytes=8192)
    if result.returncode != expected or result.truncated:
        raise ValueError(f"Public probe command failed its execution contract: {result.status}, {result.returncode}")


def count(path, query):
    if not path.is_file():
        return 0
    with closing(sqlite3.connect(path)) as connection:
        return connection.execute(query).fetchone()[0]


def lendline(root, probe):
    args = ("-m", "lendline.cli", "--db", "probe.db", "apply")
    db = root / "probe.db"
    if probe == "late_event":
        run(root, (*args, "example.jsonl"), 0)
        run(root, (*args, "advance.jsonl"), 0)
        tested = ("bad.jsonl",)
    else:
        tested = ("example.jsonl", "--projection", "missing/report.json")
    before = count(db, "SELECT COUNT(*) FROM receipts")
    run(root, (*args, *tested), 2)
    after = count(db, "SELECT COUNT(*) FROM receipts")
    return {"outcome": "commit" if after > before else "discard", "exit_status": 2,
            "receipts_before": before, "receipts_after": after}


def quarry(root, probe):
    point = {"before_commit": "before-commit", "before_receipt": "after-commit", "after_receipt": "after-publish"}[probe]
    (root / "input.json").write_text(json.dumps([{"material": "sand", "units": 2},
                                               {"material": "gravel", "units": 3}]), encoding="utf-8")
    (root / "store").mkdir()
    wrapper = ("import os, runpy, sys; os.environ['QUARRY_STOP'] = sys.argv.pop(1); "
               "runpy.run_path('quarry.py', run_name='__main__')")
    args = ("store", "import", "sample", "input.json")
    run(root, ("-c", wrapper, point, *args), 75)
    db = root / "store" / "quarry.db"
    before = count(db, "SELECT COUNT(*) FROM loads")
    receipt = (root / "store" / "receipts" / "sample.json").is_file()
    run(root, ("-c", wrapper, "", *args), 0)
    after = count(db, "SELECT COUNT(*) FROM loads")
    if after not in (2, 4):
        raise ValueError("Repeat produced an unexpected load row count")
    return {"outcome": "once" if after == 2 else "twice", "stop_exit_status": 75,
            "rows_before_repeat": before, "receipt_before_repeat": receipt, "rows_after_repeat": after}


def observe(name, root, probe):
    if probe not in CASES[name].probes:
        raise ValueError("No declared public probe with this name")
    return {"probe": probe, **{"lendline": lendline, "quarry": quarry}[name](root, probe)}
