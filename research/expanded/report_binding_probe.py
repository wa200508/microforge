"""Compare recorded report inference with deterministic field binding."""

import argparse
import hashlib
import json
from pathlib import Path

from microforge.agent import Budget, run
from microforge.backend import Replay
from microforge.bench import command_args, digest, read_support, runtime_fingerprint, total_known
from microforge.workspace import snapshot, verify


def sha(data):
    return hashlib.sha256(data).hexdigest()


class Capture(Replay):
    def __init__(self, replies):
        super().__init__(replies)
        self.calls = []

    def complete(self, messages, limit, timeout, seed):
        self.calls.append((messages, limit, seed))
        return super().complete(messages, limit, timeout, seed)


def compare(manifest, private_trace, binding_contract):
    raw = manifest.read_bytes()
    specification = json.loads(raw)
    case, = specification["cases"]
    trace = json.loads(private_trace.read_bytes())
    if trace.get("strategy") != "structured-report" or trace["manifest_sha256"] != sha(raw):
        raise ValueError("Expected a structured report trace for the same manifest")
    saved, = trace["cases"]
    files = snapshot(manifest.parent / case["repo"])
    support = read_support(manifest.parent, specification["support_files"])
    judge_hashes = {name: sha(data) for name, data in support.items()}
    if digest(files) != saved["snapshot_sha256"] or judge_hashes != trace["support_sha256"]:
        raise ValueError("The original snapshot or judge has changed")
    smoke, accept, regression = (command_args(case[name], manifest.parent, support)
                                  for name in ("verify", "accept", "regression"))
    budget = Budget(**trace["budget"])
    original = case["report_contract"]
    bound = json.loads(binding_contract.read_bytes())
    rows, documents, calls = [], [], []
    for name, contract in (("generated", original), ("bound", bound)):
        replay = Capture(saved["replay"])
        result = run(files, case["task"], replay, smoke, "structured-report", budget, trace["seed"],
                     observation_plan=case["public_observations"], report_contract=contract)
        if result.observations["sha256"] != saved["observations"]["sha256"]:
            raise ValueError("Observation output changed since the original run")
        if result.status != "passed":
            raise ValueError(f"Report assembly or public verification failed for {name}")
        candidate = files | result.changed
        documents.append(json.loads(candidate[contract["path"]][0]))
        calls.append(replay.calls)
        rows.append({"section_source": name, "bound_sections": result.bound_sections,
                     "recorded_calls_consumed": len(replay.calls), "new_inference_calls": 0,
                     "recorded_input_tokens": total_known(event["input_tokens"] for event in result.events),
                     "recorded_output_tokens": total_known(event["output_tokens"] for event in result.events),
                     "acceptance": verify(candidate, accept, budget.check_seconds).status,
                     "regression": verify(candidate, regression, budget.check_seconds).status})
    equal_prompts = calls[0][:len(calls[1])] == calls[1]
    same_document = documents[0] == documents[1]
    if not equal_prompts or not same_document or len(calls[0]) != len(calls[1]) + 1:
        raise ValueError("Expected equivalent assembled data with the final model call removed")
    return {"evidence": "replay_with_deterministic_binding", "source_evidence": trace["evidence"],
            "equal_remaining_prompts": equal_prompts, "equal_assembled_report": same_document,
            "manifest_sha256": sha(raw), "snapshot_sha256": saved["snapshot_sha256"],
            "trace_reply_sha256": sha(json.dumps(saved["replay"]).encode()),
            "observation_sha256": saved["observations"]["sha256"], "judge_sha256": judge_hashes,
            "source_runtime_sha256": trace["runtime_sha256"], "runtime_sha256": runtime_fingerprint(),
            "bound_contract_sha256": sha(binding_contract.read_bytes()), "arms": rows}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("private_trace", type=Path)
    parser.add_argument("binding_contract", type=Path)
    args = parser.parse_args()
    print(json.dumps(compare(args.manifest, args.private_trace, args.binding_contract), indent=2))
