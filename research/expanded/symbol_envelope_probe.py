"""Replay a recorded declaration candidate through the current verifier."""

import argparse
import hashlib
import json
from pathlib import Path

from microforge.agent import Budget, run
from microforge.backend import Replay
from microforge.bench import command_args, digest, read_support, runtime_fingerprint
from microforge.workspace import snapshot, verify


def sha(data):
    return hashlib.sha256(data).hexdigest()


def compare(manifest, private_trace):
    raw = manifest.read_bytes()
    spec = json.loads(raw)
    trace = json.loads(private_trace.read_bytes())
    if trace.get("strategy") != "symbols" or trace["manifest_sha256"] != sha(raw):
        raise ValueError("Expected a symbols trace for the same manifest")
    saved, = trace["cases"]
    case = next(item for item in spec["cases"] if item["id"] == saved["id"])
    base = manifest.parent
    files = snapshot(base / case["repo"])
    support = read_support(base, spec["support_files"])
    judge_hashes = {name: sha(data) for name, data in support.items()}
    if digest(files) != saved["snapshot_sha256"] or judge_hashes != trace["support_sha256"]:
        raise ValueError("The original snapshot or judge has changed")
    public, accept, regression = (command_args(case[key], base, support)
                                  for key in ("verify", "accept", "regression"))
    budget = Budget(**trace["budget"])
    required = case.get("artifacts", ()) if trace.get("check_artifacts") else ()
    result = run(files, case["task"], Replay(saved["replay"]), public, "symbols", budget, trace["seed"],
                 artifacts=required)
    candidate = files | result.changed
    acceptance = verify(candidate, accept, budget.check_seconds).status if result.changed else None
    preserved = verify(candidate, regression, budget.check_seconds).status if result.changed else None
    return {"evidence": "recorded_inference_replay", "case": case["id"], "model": trace["model"], "seed": trace["seed"],
            "source_runtime_sha256": trace["runtime_sha256"], "runtime_sha256": runtime_fingerprint(),
            "manifest_sha256": sha(raw), "snapshot_sha256": saved["snapshot_sha256"], "judge_sha256": judge_hashes,
            "recorded_reply_sha256": sha(json.dumps(saved["replay"]).encode()), "probe_sha256": sha(Path(__file__).read_bytes()),
            "original": {"agent_status": saved["agent_status"], "acceptance": saved["acceptance"],
                         "regression": saved["regression"]},
            "replay": {"agent_status": result.status, "acceptance": acceptance, "regression": preserved,
                       "completed_headers": sum(event.get("completed_module_header", False) for event in result.events),
                       "event_statuses": [event["status"] for event in result.events],
                       "new_inference_calls": 0, "recorded_replies": len(result.replay)}}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("private_trace", type=Path)
    args = parser.parse_args()
    print(json.dumps(compare(args.manifest, args.private_trace), indent=2))
