"""Measure closure repair on controlled authored faults in Yard."""
import hashlib
import json
from pathlib import Path

from microforge.agent import Budget, run
from microforge.backend import Replay
from microforge.bench import command_args, digest, read_support, runtime_fingerprint
from microforge.workspace import snapshot, verify


ROOT = Path(__file__).resolve().parents[2] / "benchmarks" / "expanded"


def replace_once(source, anchor, replacement):
    if source.count(anchor) != 1:
        raise ValueError(f"Expected one anchor for the authored fault: {anchor!r}")
    return source.replace(anchor, replacement, 1)


def trials():
    raw = (ROOT / "yard-simulation.json").read_bytes()
    specification = json.loads(raw)
    case, = specification["cases"]
    original = snapshot(ROOT / case["repo"])
    support = read_support(ROOT, specification["support_files"])
    smoke, accept, regression = (
        command_args(case[phase], ROOT, support)
        for phase in ("verify", "accept", "regression")
    )
    authored = (ROOT / "references" / case["id"] / "yard.py").read_text(encoding="utf-8")
    missing = replace_once(authored, "        nonlocal sequence\n", "")
    extra_fault = replace_once(missing, "machine.remaining = machine.due - now",
                               "machine.remaining = machine.due - now + 1")
    unclear_binding = replace_once(missing, "    sequence = 0\n", "    sequence = int()\n")
    matrix = (
        ("missing-declaration", "indexed", missing, None, False),
        ("missing-declaration", "indexed-repair", missing, "passed", True),
        ("additional-behavioral-fault", "indexed-repair", extra_fault, "failed", False),
        ("binding-outside-operator-contract", "indexed-repair", unclear_binding, None, False),
    )
    rows = []
    for item, strategy, candidate, expected_repair, expected_success in matrix:
        edits = [{"path": "yard.py", "old": original["yard.py"][0].decode(), "new": candidate}]
        result = run(original, case["task"], Replay([{"text": json.dumps(edits)}]), smoke,
                     strategy, Budget(attempts=1, context_chars=8000, seconds=30, check_seconds=15))
        repair = result.events[0].get("closure_scope_repair")
        accepted = verify(original | result.changed, accept, 15).status if result.status == "passed" else None
        preserved = verify(original | result.changed, regression, 15).status if result.status == "passed" else None
        success = accepted == preserved == "passed"
        if repair != expected_repair or success != expected_success:
            raise AssertionError((item, strategy, result.events, repair, accepted, preserved))
        rows.append({"fault": item, "strategy": strategy, "candidate_sha256": hashlib.sha256(candidate.encode()).hexdigest(),
                     "repair_verification": repair, "acceptance": accepted, "regression": preserved,
                     "authored_replies": len(result.replay), "new_inference_calls": 0})
    return {"evidence": "authored_fault_replay", "fixture_sha256": digest(original),
            "runtime_sha256": runtime_fingerprint(), "manifest_sha256": hashlib.sha256(raw).hexdigest(),
            "support_sha256": {key: hashlib.sha256(content).hexdigest() for key, content in support.items()},
            "trials": rows}


if __name__ == "__main__":
    print(json.dumps(trials(), indent=2))
