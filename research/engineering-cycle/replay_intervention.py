"""Score saved replies with a new editor or public checker on unchanged source."""
import argparse
import hashlib
import json
from pathlib import Path

from microforge.agent import STRATEGIES, Budget, run
from microforge.backend import Replay
from microforge.bench import command_args, digest, read_support, runtime_fingerprint
from microforge.workspace import snapshot, verify


def compare(record_path, manifest, strategy, selected):
    original = json.loads(record_path.read_bytes())
    raw = manifest.read_bytes()
    suite = json.loads(raw)
    root = manifest.resolve().parent
    support = read_support(root, suite.get("support_files", []))
    cases = {case["id"]: case for case in suite["cases"]}
    saved = {row["id"]: row for row in original["cases"]}
    budget = Budget(**original["budget"])
    rows = []
    for identity in selected or saved:
        case, row = cases[identity], saved[identity]
        files = snapshot(root / case["repo"])
        if digest(files) != row["snapshot_sha256"]:
            raise ValueError(f"Source changed for {identity}")
        public = command_args(case.get("verify", []), root, support)
        result = run(files, case["task"], Replay(row["replay"]), public, strategy, budget, original["seed"])
        statuses = {}
        for label in ("accept", "regression"):
            command = command_args(case.get(label, []), root, support)
            statuses[label] = verify(files | result.changed, command, budget.check_seconds).status \
                if command and result.changed else None
        rows.append({
            "id": identity, "snapshot_sha256": row["snapshot_sha256"],
            "original_success": row["success"],
            "success": statuses["accept"] == "passed" and statuses["regression"] in (None, "passed"),
            "acceptance": statuses["accept"], "regression": statuses["regression"],
            "attempts": [{key: value for key, value in event.items() if key != "detail"}
                         for event in result.events],
        })
    return {
        "evidence": "replay", "model": original["model"], "strategy": strategy,
        "seed": original["seed"], "new_model_calls": 0, "runtime_sha256": runtime_fingerprint(),
        "original_runtime_sha256": original.get("runtime_sha256"),
        "original_manifest_sha256": original["manifest_sha256"],
        "manifest_sha256": hashlib.sha256(raw).hexdigest(),
        "support_sha256": {name: hashlib.sha256(data).hexdigest() for name, data in support.items()},
        "cases": rows,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("record", type=Path, help="Saved private MicroBench trace report")
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--strategy", choices=STRATEGIES, default="adaptive")
    parser.add_argument("--case", action="append")
    args = parser.parse_args()
    print(json.dumps(compare(args.record, args.manifest, args.strategy, args.case), indent=2))


if __name__ == "__main__":
    main()
