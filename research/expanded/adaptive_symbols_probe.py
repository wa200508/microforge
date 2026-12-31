"""Replay same declaration proposals with and without candidate retention."""

from pathlib import Path
# Keep historical direct-file entry points working alongside python -m.
if not __package__:
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))


import json

from microforge.agent import Budget, run
from microforge.backend import Replay
from microforge.bench import command_args, digest, read_support, runtime_fingerprint
from microforge.workspace import snapshot, verify

from research.expanded.symbol_edit_probe import ROOT, sha, symbolic_response


CASES = (
    ("yard-simulation.json", "yard.py", "machine.remaining = machine.due - now",
     "machine.remaining = machine.due - now + 1"),
    ("quarry-recovery.json", "quarry.py", '"sha256": sha}', '"sha256": sha[:-1]}'),
)


def probe():
    rows = []
    for filename, module, anchor, mutant in CASES:
        manifest = (ROOT / filename).read_bytes()
        suite = json.loads(manifest)
        case, = suite["cases"]
        files = snapshot(ROOT / case["repo"])
        support = read_support(ROOT, suite["support_files"])
        public, accept, regression = (command_args(case[stage], ROOT, support)
                                      for stage in ("verify", "accept", "regression"))
        reference = (ROOT / "references" / case["id"] / module).read_text(encoding="utf-8")
        if reference.count(anchor) != 1:
            raise ValueError(f"Expected one controlled mutation site in {module}")
        faulty = reference.replace(anchor, mutant, 1)
        _, proposed, _ = symbolic_response(module, files[module][0].decode("utf-8"), faulty)
        _, correction, count = symbolic_response(module, faulty, reference)
        if count != 1:
            raise ValueError("Expected one repaired declaration")
        replies = [{"text": proposed}, {"text": correction}]
        for strategy in ("symbols", "adaptive-symbols"):
            result = run(files, case["task"], Replay(replies), public, strategy,
                         Budget(attempts=2, output_tokens=3000, context_chars=16000),
                         artifacts=case["artifacts"])
            candidate = files | result.changed
            acceptance = verify(candidate, accept, 25).status if result.changed else None
            preserved = verify(candidate, regression, 25).status if result.changed else None
            success = acceptance == preserved == "passed"
            if result.events[0]["status"] != "failed" or success != (strategy == "adaptive-symbols"):
                raise AssertionError((filename, strategy, result.status, acceptance, preserved, result.events))
            rows.append({"case": case["id"], "strategy": strategy, "case_sha256": digest(files),
                         "manifest_sha256": sha(manifest), "reply_sha256": sha(json.dumps(replies).encode()),
                         "judge_sha256": {name: sha(data) for name, data in support.items()},
                         "public_statuses": [event["status"] for event in result.events],
                         "acceptance": acceptance, "regression": preserved, "success": success,
                         "authored_replies": len(result.replay), "new_inference_calls": 0})
    return {"evidence": "authored_fault_replay", "runtime_sha256": runtime_fingerprint(),
            "probe_sha256": sha(Path(__file__).read_bytes()), "arms": rows}


if __name__ == "__main__":
    print(json.dumps(probe(), indent=2))
