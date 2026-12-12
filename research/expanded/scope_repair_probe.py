"""Replay an indexed CPU response with and without the verified closure repair."""
import argparse
import hashlib
import json
from pathlib import Path

from microforge.agent import Budget, run
from microforge.backend import Replay
from microforge.bench import command_args, digest, read_support, runtime_fingerprint
from microforge.workspace import snapshot, verify


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def compare(manifest, private_trace):
    raw = manifest.read_bytes()
    specification = json.loads(raw)
    trace = json.loads(private_trace.read_bytes())
    if (trace["manifest_sha256"] != sha(raw) or trace["strategy"] != "indexed"
            or trace["evidence"] not in ("cpu", "deployment") or len(trace["cases"]) != 1):
        raise ValueError("Expected a single-case live indexed trace for this manifest")
    row, = trace["cases"]
    case = next(item for item in specification["cases"] if item["id"] == row["id"])
    files = snapshot(manifest.parent / case["repo"])
    support = read_support(manifest.parent, specification.get("support_files", []))
    if (digest(files) != row["snapshot_sha256"] or
            {name: sha(data) for name, data in support.items()} != trace.get("support_sha256", {})):
        raise ValueError("Trace fixture or judge has changed")
    replies = row["replay"]
    if len(replies) != 1:
        raise ValueError("Expected one complete recorded reply")
    public, accept, regression = [command_args(case[phase], manifest.parent, support)
                                  for phase in ("verify", "accept", "regression")]
    budget = Budget(**trace["budget"])
    artifacts = case.get("artifacts", ()) if trace.get("check_artifacts", False) else ()
    trials = []
    for strategy in ("indexed", "indexed-repair"):
        result = run(files, case["task"], Replay(replies), public, strategy, budget, trace["seed"],
                     artifacts=artifacts)
        checked = files | result.changed
        reached = result.status == "passed"
        final = verify(checked, accept, budget.check_seconds).status if reached else None
        preserved = verify(checked, regression, budget.check_seconds).status if reached else None
        trials.append({"strategy": strategy, "agent_status": result.status,
                       "acceptance": final, "regression": preserved, "recorded_replies_consumed": len(result.replay),
                       "deterministic_repairs": [operation for event in result.events
                                                 for operation in event.get("verified_repair_chain", ())],
                       "new_inference_calls": 0})
    return {"evidence": "replay", "source_evidence": trace["evidence"], "case": case["id"],
            "case_sha256": row["snapshot_sha256"], "judge_sha256": trace.get("support_sha256", {}),
            "manifest_sha256": trace["manifest_sha256"], "recorded_reply_sha256": sha(json.dumps(replies).encode()),
            "source_runtime_sha256": trace["runtime_sha256"], "replay_runtime_sha256": runtime_fingerprint(),
            "model": trace["model"], "seed": trace["seed"], "budget": trace["budget"], "arms": trials}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("private_trace", type=Path)
    args = parser.parse_args()
    print(json.dumps(compare(args.manifest, args.private_trace), indent=2))
