"""Validate each engineering fixture independently, then run the mock benchmark."""
import argparse
import json
from pathlib import Path

from microforge.agent import Budget
from microforge.bench import command_args, evaluate, read_support
from microforge.workspace import snapshot, verify


def check(manifest):
    root = manifest.resolve().parent
    spec = json.loads(manifest.read_text(encoding="utf-8"))
    support = read_support(root, spec["support_files"])
    budget = Budget()
    for case in spec["cases"]:
        original = snapshot(root / case["repo"])
        for key, expected in (("accept", "failed"), ("regression", "passed")):
            command = command_args(case[key], root, support)
            outcome = verify(original, command, budget.check_seconds)
            if outcome.status != expected:
                raise SystemExit(f"{case['id']} stock {key}: expected {expected}, "
                                 f"got {outcome.status}\n{outcome.output}")
    report = evaluate(manifest, "baseline", budget, 0, None, "mock", None)
    failures = [row["id"] for row in report["cases"] if not row["success"]]
    if failures:
        raise SystemExit(f"Reference solutions failed: {', '.join(failures)}")
    count = report["summary"]["cases"]
    print(f"{count} starting fixtures rejected, {count} regression baselines passed, "
          f"{count} reference solutions accepted.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", nargs="?", type=Path, default=Path(__file__).with_name("suite.json"))
    check(parser.parse_args().manifest)
