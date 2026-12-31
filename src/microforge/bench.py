"""MicroBench manifests, independent scoring and reproducible JSON reports."""
import hashlib
import json
import platform
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from threading import Lock
from time import monotonic

from .agent import run
from .strategies import resolve
from .backend import Replay
from .bundle import finish_bundle, write_case
from .journal import RecordedBackend
from .workspace import safe_path, snapshot, verify


def runtime_fingerprint():
    modules = Path(__file__).parent.glob("*.py")
    index = {module.name: hashlib.sha256(module.read_bytes()).hexdigest()
             for module in sorted(modules)}
    return hashlib.sha256(json.dumps(index).encode()).hexdigest()


def total_known(values):
    values = list(values)
    return sum(values) if all(value is not None for value in values) else None


def digest(files):
    index = [(name, hashlib.sha256(data).hexdigest(), mode)
             for name, (data, mode) in sorted(files.items())]
    return hashlib.sha256(json.dumps(index).encode()).hexdigest()


def read_support(root, names):
    if not isinstance(names, list):
        raise ValueError("support_files must be a list")
    files = {}
    seen = set()
    for name in names:
        name = safe_path(name)
        if not name.startswith("support/") or name.casefold() in seen:
            raise ValueError(f"Expected a unique path under support/: {name}")
        seen.add(name.casefold())
        files[name] = (root / name).read_bytes()
    return files


def command_args(argv, root, support_files):
    if not isinstance(argv, list) or any(not isinstance(arg, str) or not arg for arg in argv):
        raise ValueError("Verification commands must be executable argument arrays")
    args = []
    for part in argv:
        if part == "{python}":
            part = sys.executable
        elif part.startswith("{support}/"):
            name = "support/" + part.removeprefix("{support}/")
            if name not in support_files:
                raise ValueError(f"Verifier support file is undeclared: {name}")
            part = str(root / name)
        args.append(part)
    return tuple(args)


def evaluate(manifest, strategy, budget, seed, make_backend, evidence, model,
             trace=False, replay_report=None, archive=None, case_ids=(), progress=None, workers=1, sampling=None, *,
             resume=None, on_start=None, check_artifacts=False, on_inference=None, permissive_json=False,
             permissive_blocks=False):
    raw = manifest.read_bytes()
    spec = json.loads(raw)
    if not isinstance(spec, dict) or spec.get("version") != 1 or not isinstance(spec.get("cases"), list) or not spec["cases"]:
        raise ValueError("MicroBench requires a version 1 manifest with at least one case")
    root = manifest.resolve().parent
    support = read_support(root, spec.get("support_files", []))
    support_hashes = {name: hashlib.sha256(data).hexdigest() for name, data in support.items()}
    raw_digest = hashlib.sha256(raw).hexdigest()
    saved = {}
    if evidence == "replay":
        if not replay_report or replay_report.get("manifest_sha256") != raw_digest:
            raise ValueError("Replay requires a trace report for the same manifest")
        if replay_report.get("support_sha256", {}) != support_hashes:
            raise ValueError("Verifier support files changed since the recorded run")
        if (replay_report["strategy"], replay_report["budget"], replay_report["seed"]) != (
                strategy, vars(budget), seed):
            raise ValueError("Replay requires the original strategy, budget and seed")
        if replay_report.get("check_artifacts", False) != check_artifacts:
            raise ValueError("Replay requires the original artifact-check setting")
        if replay_report.get("permissive_json", False) != permissive_json:
            raise ValueError("Replay requires the original reply-parser mode")
        if replay_report.get("permissive_blocks", False) != permissive_blocks:
            raise ValueError("Replay requires the original block-parser mode")
        saved = {row["id"]: row for row in replay_report["cases"]}
    if workers < 1:
        raise ValueError("workers must be positive")
    requested = set(case_ids)
    cases = {case["id"]: case for case in spec["cases"]}
    if len(cases) != len(spec["cases"]):
        raise ValueError("Duplicate case IDs in manifest")
    unknown = requested - cases.keys()
    if unknown:
        raise ValueError(f"Unknown cases: {', '.join(sorted(unknown))}")
    selected = [case for identity, case in cases.items() if not requested or identity in requested]
    configuration = {
        "schema": 1, "manifest_sha256": raw_digest, "support_sha256": support_hashes,
        "runtime_sha256": runtime_fingerprint(),
        "cases": [case["id"] for case in selected], "strategy": strategy, "seed": seed,
        "budget": vars(budget), "evidence": evidence, "model": model, "workers": workers,
        "sampling": sampling, "trace": trace or archive is not None,
        "permissive_json": permissive_json,
        "permissive_blocks": permissive_blocks,
    }
    if check_artifacts:
        configuration["check_artifacts"] = True
    restored = {}
    if resume is not None:
        previous, restored = resume
        if previous != configuration or restored.keys() - {case["id"] for case in selected}:
            raise ValueError("Journal configuration does not match this benchmark run")
    if on_start is not None:
        on_start(configuration)
    bundled = {}
    archive_lock = Lock()

    def evaluate_case(index, case):
        started = monotonic()
        identity = case["id"]
        repo = (root / case["repo"]).resolve()
        if any(repo in (root / name).resolve().parents for name in support):
            raise ValueError(f"Verifier support files must be outside case {identity}'s repository")
        files = snapshot(repo)
        if archive is not None:
            with archive_lock:
                bundled[index] = case | {"repo": write_case(archive, index, files)}
        public, accept, regression = [
            command_args(case.get(key, []), root, support)
            for key in ("verify", "accept", "regression")
        ]
        if not accept:
            raise ValueError(f"Case {identity} requires an acceptance command")
        file_digest = digest(files)
        if identity in restored:
            if restored[identity].get("snapshot_sha256") != file_digest:
                raise ValueError(f"Snapshot changed for {identity} since the saved run")
            return restored[identity].copy()
        if evidence == "replay":
            if saved[identity]["snapshot_sha256"] != file_digest:
                raise ValueError(f"Snapshot changed for case {identity}")
            backend = Replay(saved[identity]["replay"])
        elif evidence == "mock":
            backend = Replay(case["replay"])
        else:
            backend = make_backend()
        if on_inference is not None:
            backend = RecordedBackend(backend, identity, on_inference)
        artifacts = case.get("artifacts", []) if check_artifacts else ()
        profile = resolve(strategy)
        focus = case.get("retrieval_focus", ()) if profile.focus else ()
        plan = case.get("public_observations") if profile.observations else None
        contract = case.get("report_contract") if profile.flow == "report" else None
        result = run(files, case["task"], backend, public, strategy, budget, seed, artifacts=artifacts, focus=focus,
                     observation_plan=plan, report_contract=contract, permissive_json=permissive_json,
                     permissive_blocks=permissive_blocks)
        if evidence == "replay" and result.observations is not None:
            recorded = saved[identity].get("observations", {})
            if recorded.get("sha256") != result.observations["sha256"]:
                raise ValueError(f"Observation output changed since the recorded run for {identity}")
        candidate = files | result.changed
        judging_started = monotonic()
        acceptance = verify(candidate, accept, budget.check_seconds) if result.changed else None
        preservation = (verify(candidate, regression, budget.check_seconds)
                        if regression and result.changed else None)
        accepted = acceptance.status if acceptance else None
        regressed = preservation.status if preservation else None
        success = accepted == "passed" and regressed in (None, "passed")
        row = {
            "id": identity, "category": case.get("category"), "snapshot_sha256": file_digest,
            "success": success, "agent_status": result.status, "acceptance": accepted,
            "regression": regressed, "attempts": result.events,
            "agent_seconds": result.elapsed_seconds, "total_seconds": monotonic() - started,
            "judging_seconds": monotonic() - judging_started if result.changed else 0,
            "failure": None if success else (
                result.status if accepted is None else
                f"acceptance_{accepted}" if accepted != "passed" else f"regression_{regressed}"
            ),
        }
        if result.preflight is not None:
            row["preflight"] = result.preflight
        if result.observations is not None:
            row["observations"] = result.observations
        if result.bound_sections:
            row["bound_report_sections"] = result.bound_sections
        if trace or archive is not None:
            row["replay"] = result.replay
            row["patch"] = result.patch
            row["public_failures"] = result.verification_logs
            row["judge_logs"] = {
                name: check.output for name, check in (("acceptance", acceptance), ("regression", preservation))
                if check is not None and check.status != "passed"
            }
        return row

    started = monotonic()
    completed = {}
    if workers == 1:
        for index, case in enumerate(selected):
            completed[index] = evaluate_case(index, case)
            if progress is not None:
                progress(completed[index])
    else:
        with ThreadPoolExecutor(max_workers=min(workers, len(selected))) as executor:
            pending = {executor.submit(evaluate_case, index, case): index
                       for index, case in enumerate(selected)}
            for future in as_completed(pending):
                row = future.result()
                completed[pending[future]] = row
                if progress is not None:
                    progress(row)
    rows = [completed[index] for index in range(len(selected))]
    wall_seconds = monotonic() - started
    events = [event for row in rows for event in row["attempts"]]
    regressions = [row["regression"] for row in rows if row["regression"] in ("passed", "failed")]
    report = {
        "schema": 1, "evidence": evidence, "strategy": strategy, "model": model,
        "seed": seed, "budget": vars(budget), "workers": workers, "platform": platform.platform(),
        "python": platform.python_version(),
        "manifest_sha256": raw_digest, "runtime_sha256": configuration["runtime_sha256"],
        "permissive_json": permissive_json, "permissive_blocks": permissive_blocks,
        "summary": {
            "cases": len(rows), "successes": sum(row["success"] for row in rows),
            "regressions": regressions.count("failed"), "regression_evaluated": len(regressions),
            "total_seconds": sum(row["total_seconds"] for row in rows),
            "wall_seconds": wall_seconds,
            "inference_calls": len(events),
            "judging_seconds": total_known(row.get("judging_seconds") for row in rows),
            "input_tokens": total_known(event["input_tokens"] for event in events),
            "output_tokens": total_known(event["output_tokens"] for event in events),
            "processed_input_tokens": total_known(event.get("processed_input_tokens") for event in events),
            "prompt_seconds": total_known(event.get("prompt_seconds") for event in events),
            "peak_host_bytes": None, "peak_gpu_bytes": None, "energy_joules": None,
        },
        "cases": rows,
    }
    if restored:
        report["resumed_cases"] = [row["id"] for row in rows if row["id"] in restored]
    collected = [row["observations"] for row in rows if "observations" in row]
    if collected:
        report["summary"]["observation_seconds"] = sum(entry["seconds"] for entry in collected)
        report["summary"]["observation_steps"] = sum(len(entry["steps"]) for entry in collected)
    if sampling is not None:
        report["sampling"] = sampling
    if check_artifacts:
        report["check_artifacts"] = True
    if support_hashes:
        report["support_sha256"] = support_hashes
    if archive is not None:
        finish_bundle(archive, [bundled[index] for index in range(len(rows))], report, support)
        if not trace:
            for row in rows:
                del row["replay"], row["patch"], row["judge_logs"], row["public_failures"]
    return report
