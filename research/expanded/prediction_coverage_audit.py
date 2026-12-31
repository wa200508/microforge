"""Re-evaluate recorded predictions against all declared probes."""

from pathlib import Path
# Keep historical direct-file entry points working alongside python -m.
if not __package__:
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))


import argparse
import json
import sqlite3
from contextlib import closing
from time import monotonic

from microforge.bench import digest
from microforge.workspace import snapshot, staged

from research.expanded.causal_cases import ROOT
from research.expanded.prediction_cases import DIAGNOSES, PANEL, observe_probe
from research.expanded.prediction_study import consensus, survivors, table
from research.expanded.swarm_lendline import read, sha


def evaluate(predictions, hypotheses, observations):
    if predictions is None:
        return {"status": "invalid_prediction", "survivors": None, "diagnosis": None}
    remaining = list(hypotheses)
    for row in observations:
        remaining = survivors(remaining, predictions[row["probe"]], row["outcome"])
    if not remaining:
        return {"status": "all_predictions_refuted", "survivors": [], "diagnosis": None}
    if len(remaining) > 1:
        return {"status": "underdetermined", "survivors": remaining, "diagnosis": None}
    claim, = remaining
    supported = any(predictions[row["probe"]][claim] == row["outcome"] for row in observations)
    return {"status": "selected" if supported else "unconfirmed_survivor", "survivors": remaining,
            "diagnosis": claim if supported else None}


def audit(state):
    report_path = state / "report.json"
    report = read(report_path)
    name = report["case"]
    case = PANEL[name]
    files = snapshot(ROOT / "fixtures" / case.fixture)
    if report["evidence"] != "fresh_live" or report["snapshot_sha256"] != digest(files):
        raise ValueError("Coverage audit requires a live run on the recorded snapshot")
    db = (state / "findings.sqlite").resolve()
    with closing(sqlite3.connect(db.as_uri() + "?mode=ro", uri=True)) as connection:
        saved = dict(connection.execute("SELECT id, output FROM agents"
                                        " WHERE state='completed' AND id IN ('predict', 'independent')"))
    first, second = (table(case, json.loads(saved[agent])) if report["prediction_scores"][phase] else None
                     for agent, phase in (("predict", "first"), ("independent", "independent")))
    measured = []
    for probe in case.probes:
        started = monotonic()
        with staged(files) as root:
            observation = observe_probe(name, root, probe)
        measured.append({"observation": observation, "seconds": monotonic() - started})
    observations = [row["observation"] for row in measured]
    arms = {}
    for name_of_arm, predictions in (("single_table", first), ("independent_agreement", consensus(first, second))):
        original = report["arms"][name_of_arm]
        full = evaluate(predictions, case.choices, observations)
        arms[name_of_arm] = {"original_diagnosis": original["decision"], "original_correct": original["correct"],
                             "original_probes": [row["probe"] for row in original["observations"]],
                             "full_coverage": full | {"correct": full["diagnosis"] == DIAGNOSES[name]}}
    return {"evidence": "retrospective_fixed_predictions", "model": report["profile"]["model"], "case": name,
            "live_report_sha256": sha(report_path.read_bytes()), "snapshot_sha256": report["snapshot_sha256"],
            "audit_source_sha256": sha(Path(__file__).read_bytes()), "new_inference_calls": 0,
            "all_observations": measured, "arms": arms}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("state", type=Path)
    args = parser.parse_args()
    print(json.dumps(audit(args.state), indent=2))
