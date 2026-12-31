"""Check whether the cited observation logically separates the stated hypotheses."""

from pathlib import Path
# Keep historical direct-file entry points working alongside python -m.
if not __package__:
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))


import argparse
import json

from research.expanded.causal_cases import CASES


# Deductions from each public hypothesis. None means that the hypothesis makes
# no prediction for that intervention. This audit never participates in inference.
IMPLICATIONS = {
    "lendline": {
        "late_event": {"a": "discard", "b": "discard", "c": "commit"},
        "publication_error": {"a": "discard", "b": "commit", "c": "commit"},
    },
    "quarry": {
        "before_commit": {"a": "once", "b": "once", "c": "once"},
        "before_receipt": {"a": "twice", "b": "twice", "c": "once"},
        "after_receipt": {"a": "twice", "b": "once", "c": None},
    },
}


def check_plan(plan, matrix):
    if not plan or plan["probe"] == "none":
        return None
    possible = matrix[plan["probe"]]
    return {role: {"hypothesis": plan[role], "predicted": plan[f"{role}_prediction"], "implied": possible[plan[role]]}
            for role in ("claim", "rival")}


def audit(report):
    name = report["case"]
    matrix = IMPLICATIONS[name]
    if set(matrix) != set(CASES[name].probes):
        raise ValueError("Audit and public probes differ")
    measured = {row["observation"]["probe"]: row["observation"]["outcome"] for row in report["observations"]}
    result = {}
    for arm, entry in report["arms"].items():
        tested = {row["probe"]: measured[row["probe"]] for row in entry["comparisons"]}
        possible = sorted(choice for choice in CASES[name].choices
                          if all(matrix[probe][choice] in (None, value) for probe, value in tested.items()))
        separating = []
        if report["initial"] and entry.get("final"):
            incumbent = report["initial"]["claim"]
            selected = entry["final"]["claim"]
            separating = sorted(probe for probe, value in tested.items()
                                if matrix[probe][selected] == value and matrix[probe][incumbent] not in (None, value))
        cited_separating = bool(entry.get("final") and entry["final"]["basis"] in separating
                               and entry["final"]["claim"] in possible)
        result[arm] = {"tested_outcomes": tested, "compatible_hypotheses": possible,
                       "separating_probes": separating, "cited_separating_probe": cited_separating,
                       "independently_grounded_correction": entry["corrected_initial"] and cited_separating,
                       "investigator_predictions": check_plan(entry.get("review"), matrix)}
    return {"case": name, "evidence": "post_run_semantic_audit",
            "initial_predictions": check_plan(report["initial"], matrix), "arms": result}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path)
    args = parser.parse_args()
    print(json.dumps(audit(json.loads(args.report.read_bytes())), indent=2))
