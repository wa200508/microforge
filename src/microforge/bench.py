"""MicroBench manifests, independent scoring and reproducible JSON reports."""
import hashlib
import json
import platform
import sys
from time import monotonic

from .agent import run
from .backend import Replay
from .bundle import finish_bundle, write_case
from .workspace import snapshot, verify


def total_known(values):
    values = list(values)
    return sum(values) if all(value is not None for value in values) else None


def digest(files):
    index = [(name, hashlib.sha256(data).hexdigest(), mode)
             for name, (data, mode) in sorted(files.items())]
    return hashlib.sha256(json.dumps(index).encode()).hexdigest()


def evaluate(manifest, strategy, budget, seed, make_backend, evidence, model,
             trace=False, replay_report=None, archive=None):
    raw = manifest.read_bytes()
    spec = json.loads(raw)
    if not isinstance(spec, dict) or spec.get("version") != 1 or not isinstance(spec.get("cases"), list) or not spec["cases"]:
        raise ValueError("MicroBench requires a version 1 manifest with at least one case")
    raw_digest = hashlib.sha256(raw).hexdigest()
    saved = {}
    if evidence == "replay":
        if not replay_report or replay_report.get("manifest_sha256") != raw_digest:
            raise ValueError("Replay requires a trace report for the same manifest")
        if (replay_report["strategy"], replay_report["budget"], replay_report["seed"]) != (
                strategy, vars(budget), seed):
            raise ValueError("Replay requires the original strategy, budget and seed")
        saved = {row["id"]: row for row in replay_report["cases"]}
    rows = []
    bundled = []
    ids = set()
    for case in spec["cases"]:
        started = monotonic()
        identity = case["id"]
        if identity in ids:
            raise ValueError(f"Duplicate case ID: {identity}")
        ids.add(identity)
        files = snapshot(manifest.parent / case["repo"])
        if archive is not None:
            bundled.append(case | {"repo": write_case(archive, len(rows), files)})
        commands = [case.get(key, []) for key in ("verify", "accept", "regression")]
        for argv in commands:
            if not isinstance(argv, list) or any(not isinstance(arg, str) or not arg for arg in argv):
                raise ValueError("Verification commands must be executable argument arrays")
        public, accept, regression = [tuple(sys.executable if part == "{python}" else part
                                            for part in argv) for argv in commands]
        if not accept:
            raise ValueError(f"Case {identity} requires an acceptance command")
        file_digest = digest(files)
        if evidence == "replay":
            if saved[identity]["snapshot_sha256"] != file_digest:
                raise ValueError(f"Snapshot changed for case {identity}")
            backend = Replay(saved[identity]["replay"])
        elif evidence == "mock":
            backend = Replay(case["replay"])
        else:
            backend = make_backend()
        result = run(files, case["task"], backend, public, strategy, budget, seed)
        accepted = verify(files | result.changed, accept, budget.check_seconds).status if result.changed else None
        regressed = (verify(files | result.changed, regression, budget.check_seconds).status
                     if regression and result.changed else None)
        success = accepted == "passed" and regressed in (None, "passed")
        row = {
            "id": identity, "category": case.get("category"), "snapshot_sha256": file_digest,
            "success": success, "agent_status": result.status, "acceptance": accepted,
            "regression": regressed, "attempts": result.events,
            "agent_seconds": result.elapsed_seconds, "total_seconds": monotonic() - started,
            "failure": None if success else (
                result.status if accepted is None else
                f"acceptance_{accepted}" if accepted != "passed" else f"regression_{regressed}"
            ),
        }
        if trace or archive is not None:
            row["replay"] = result.replay
            row["patch"] = result.patch
        rows.append(row)
    events = [event for row in rows for event in row["attempts"]]
    regressions = [row["regression"] for row in rows if row["regression"] in ("passed", "failed")]
    report = {
        "schema": 1, "evidence": evidence, "strategy": strategy, "model": model,
        "seed": seed, "budget": vars(budget), "platform": platform.platform(),
        "python": platform.python_version(),
        "manifest_sha256": raw_digest,
        "summary": {
            "cases": len(rows), "successes": sum(row["success"] for row in rows),
            "regressions": regressions.count("failed"), "regression_evaluated": len(regressions),
            "total_seconds": sum(row["total_seconds"] for row in rows),
            "input_tokens": total_known(event["input_tokens"] for event in events),
            "output_tokens": total_known(event["output_tokens"] for event in events),
            "processed_input_tokens": total_known(event.get("processed_input_tokens") for event in events),
            "prompt_seconds": total_known(event.get("prompt_seconds") for event in events),
            "peak_host_bytes": None, "peak_gpu_bytes": None, "energy_joules": None,
        },
        "cases": rows,
    }
    if archive is not None:
        finish_bundle(archive, bundled, report)
        if not trace:
            for row in rows:
                del row["replay"], row["patch"]
    return report
