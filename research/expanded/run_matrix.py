"""Freeze and execute local MicroBench arms with per-arm restart journals."""

import argparse
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

from microforge.agent import STRATEGIES, Budget
from microforge.bench import digest, read_support, runtime_fingerprint
from microforge.bundle import json_bytes, private_open
from microforge.journal import read_journal
from microforge.workspace import snapshot
from microforge.backend import LocalBackend

ENTRY = "from microforge.cli import bench_main; raise SystemExit(bench_main())"
ROLE = {"development", "architecture-validation", "held-out"}
CHECKPOINT_FIELDS = {"checkpoint", "weight_sha256", "quantization", "model"}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def write_new(path, document):
    with private_open(path) as output:
        output.write(json_bytes(document))


def load(path):
    return json.loads(path.read_bytes())


def runtime():
    return {"runtime_sha256": runtime_fingerprint(),
            "runner_sha256": sha(Path(__file__).read_bytes()),
            "python": sys.version.split()[0]}


def arm_budget(plan, arm):
    return plan["budget"] | {key: arm[key] for key in ("output_tokens", "attempts") if key in arm}


def arm_directory(arm):
    name = f"{arm['strategy']}-{arm['seed']}"
    if "output_tokens" in arm:
        name += f"-{arm['output_tokens']}t"
    if "attempts" in arm:
        name += f"-a{arm['attempts']}"
    return name


def validate(plan):
    if (plan["role"] not in ROLE or plan["evidence"] not in {"cpu", "deployment"}
            or not isinstance(plan["workers"], int) or plan["workers"] <= 0):
        raise ValueError("Expected a declared suite role, live evidence, and positive workers")
    Budget(**plan["budget"])
    case_ids = plan.get("case_ids", [])
    if (not isinstance(case_ids, list) or any(not isinstance(case, str) or not case for case in case_ids)
            or len(set(case_ids)) != len(case_ids)):
        raise ValueError("Case selection must be a list of unique IDs")
    LocalBackend(plan["endpoint"], plan["model"], plan["api"], plan["temperature"])
    arms = []
    for arm in plan["arms"]:
        budget = Budget(**arm_budget(plan, arm))
        strategy, seed = arm["strategy"], arm["seed"]
        if (strategy not in STRATEGIES or type(seed) is not int or seed < 0 or
                type(budget.output_tokens) is not int or budget.output_tokens <= 0 or
                type(budget.attempts) is not int or budget.attempts <= 0):
            raise ValueError("Expected a supported strategy, nonnegative seed, and positive token and attempt budgets")
        arms.append((strategy, seed, budget.output_tokens, budget.attempts))
    if not arms or len(set(arms)) != len(arms):
        raise ValueError("Expected unique strategy, seed, and budget combinations")
    for key in ("checkpoint", "weight_sha256", "backend_revision", "quantization"):
        if not isinstance(plan[key], str) or not plan[key]:
            raise ValueError(f"Missing model or backend metadata: {key}")
    if len(plan["weight_sha256"]) != 64 or any(c not in "0123456789abcdef" for c in plan["weight_sha256"]):
        raise ValueError("Expected a SHA-256 model digest")


def freeze(plan_file, lock_file, weights, profile=None):
    plan = load(plan_file)
    profiles = plan.pop("profiles", None)
    if profiles is not None:
        if not isinstance(profiles, dict) or profile not in profiles:
            raise ValueError("Pick a named checkpoint profile from this study")
        selected = profiles[profile]
        if not isinstance(selected, dict) or selected.keys() != CHECKPOINT_FIELDS:
            raise ValueError("Checkpoint profiles may only specify model and weight metadata")
        plan.update(selected)
    elif profile is not None:
        raise ValueError("This plan has no named checkpoint profiles")
    validate(plan)
    with weights.open("rb") as stream:
        actual = hashlib.file_digest(stream, "sha256").hexdigest()
    if actual != plan["weight_sha256"]:
        raise ValueError("Model weights differ from the declared digest")
    write_new(lock_file, {"schema": 1, "plan": plan, **runtime()})


def suite_identity(manifest, role, case_ids=()):
    raw = manifest.read_bytes()
    specification = json.loads(raw)
    if specification.get("group", "development") != role:
        raise ValueError("Manifest group must match the frozen experiment role")
    root = manifest.parent
    cases = {case["id"]: case for case in specification["cases"]}
    if len(cases) != len(specification["cases"]) or not set(case_ids) <= cases.keys():
        raise ValueError("Expected unique manifest IDs and a known case selection")
    return {
        "manifest_sha256": sha(raw),
        "support_sha256": {name: sha(data) for name, data in
                           read_support(root, specification.get("support_files", [])).items()},
        "snapshot_sha256": {case["id"]: digest(snapshot((root / case["repo"]).resolve()))
                            for case_id, case in cases.items() if not case_ids or case_id in case_ids},
    }


def newest_journal(directory):
    candidates = []
    for path in sorted(directory.glob("run-*.private.jsonl")):
        with path.open("rb") as stream:
            if not stream.readline().endswith(b"\n"):
                continue
        candidates.append((len(read_journal(path)[1]), path))
    return max(candidates)[1] if candidates else None


def abandoned_attempts(folder):
    """Account for attempts from cases that had no durable case row in that invocation."""
    abandoned = []
    for path in sorted(folder.glob("inference-*.private.jsonl")):
        case_journal = path.with_name(path.name.replace("inference-", "run-", 1))
        with case_journal.open("rb") as stream:
            has_header = stream.readline().endswith(b"\n")
        completed = read_journal(case_journal)[1] if has_header else {}
        attempts = {}
        with path.open("rb") as stream:
            header = stream.readline()
            if not header.endswith(b"\n"):
                continue
            if json.loads(header).get("type") != "microbench-inference":
                raise ValueError("Invalid inference journal header")
            for line in stream:
                if not line.endswith(b"\n"):
                    break
                row = json.loads(line)
                attempts[(row["case"], row["attempt"])] = row
        abandoned.extend(row for (case, _), row in attempts.items() if case not in completed)
    return abandoned


def run_arm(manifest, plan, arm, out):
    strategy, seed = arm["strategy"], arm["seed"]
    folder = out / arm_directory(arm)
    folder.mkdir(mode=0o700, exist_ok=True)
    report = folder / "report.private.json"
    if report.exists():
        return load(report)
    previous = newest_journal(folder)
    index = len(list(folder.glob("run-*.private.jsonl")))
    journal = folder / f"run-{index:04d}.private.jsonl"
    pending = folder / f"result-{index:04d}.private.json"
    command = [
        sys.executable, "-c", ENTRY, str(manifest), "--strategy", strategy, "--seed", str(seed),
        "--workers", str(plan["workers"]), "--evidence", plan["evidence"], "--model", plan["model"],
        "--api", plan["api"], "--endpoint", plan["endpoint"], "--temperature", str(plan["temperature"]),
        "--journal", str(journal), "--progress",
        "--inference-journal", str(folder / f"inference-{index:04d}.private.jsonl"),
    ]
    if plan.get("private_trace", False):
        command.append("--trace")
    if plan.get("check_artifacts", False):
        command.append("--check-artifacts")
    for name, value in arm_budget(plan, arm).items():
        command.extend(["--" + name.replace("_", "-"), str(value)])
    for case_id in plan.get("case_ids", []):
        command.extend(["--case", case_id])
    if previous:
        command.extend(["--resume-from", str(previous)])
    with private_open(pending) as stream:
        subprocess.run(command, stdout=stream, check=True)
    data = load(pending)
    abandoned = abandoned_attempts(folder)
    if abandoned:
        data["abandoned_inference"] = {
            "requests": len(abandoned),
            "requests_without_returned_usage": sum(row.get("output_tokens") is None for row in abandoned),
            "known_generated_tokens": sum(row.get("output_tokens") or 0 for row in abandoned),
            "known_processed_input_tokens": sum(row.get("processed_input_tokens") or 0 for row in abandoned),
        }
        with pending.open("wb") as stream:
            stream.write(json_bytes(data))
    os.replace(pending, report)
    return data


def execute(lock_file, manifest, out):
    frozen = load(lock_file)
    if frozen["schema"] != 1 or any(frozen.get(key) != value for key, value in runtime().items()):
        raise ValueError("Runtime or experiment runner changed since freeze")
    plan = frozen["plan"]
    validate(plan)
    manifest = manifest.resolve()
    case_ids = plan.get("case_ids", [])
    suite = suite_identity(manifest, plan["role"], case_ids)
    identity = {"lock_sha256": sha(lock_file.read_bytes()), **suite}
    out.mkdir(mode=0o700, parents=True, exist_ok=True)
    marker = out / "inputs.private.json"
    if marker.exists():
        if load(marker) != identity:
            raise ValueError("Frozen plan or suite content changed since the first arm")
    else:
        write_new(marker, identity)
    rows = []
    for arm in plan["arms"]:
        if suite_identity(manifest, plan["role"], case_ids) != suite:
            raise ValueError("Suite content changed during the run")
        result = run_arm(manifest, plan, arm, out)
        budget = Budget(**arm_budget(plan, arm))
        rows.append({"strategy": arm["strategy"], "seed": arm["seed"],
                     "output_budget": budget.output_tokens, "attempt_budget": budget.attempts, **result["summary"]})
        if "abandoned_inference" in result:
            rows[-1]["abandoned_inference"] = result["abandoned_inference"]
        print(json.dumps(rows[-1]), flush=True)
    combined = {"role": plan["role"], "evidence": plan["evidence"], "plan_sha256": identity["lock_sha256"],
                "runtime_sha256": frozen["runtime_sha256"], "manifest_sha256": identity["manifest_sha256"],
                "checkpoint": plan["checkpoint"], "quantization": plan["quantization"],
                "weight_sha256": plan["weight_sha256"], "backend_revision": plan["backend_revision"],
                "arms": rows}
    if not (out / "summary.json").exists():
        write_new(out / "summary.json", combined)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="action", required=True)
    fixed = actions.add_parser("freeze")
    fixed.add_argument("plan", type=Path)
    fixed.add_argument("lock", type=Path)
    fixed.add_argument("--weights", required=True, type=Path)
    fixed.add_argument("--profile", help="Select a named checkpoint profile from a shared plan")
    run = actions.add_parser("run")
    run.add_argument("lock", type=Path)
    run.add_argument("manifest", type=Path)
    run.add_argument("output", type=Path)
    args = parser.parse_args()
    try:
        if args.action == "freeze":
            freeze(args.plan, args.lock, args.weights, args.profile)
        else:
            execute(args.lock, args.manifest, args.output)
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as exc:
        parser.exit(2, f"run_matrix: {exc}\n")


if __name__ == "__main__":
    main()
