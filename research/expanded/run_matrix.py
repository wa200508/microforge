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
    return plan["budget"] | {key: arm[key] for key in ("output_tokens",) if key in arm}


def validate(plan):
    if (plan["role"] not in ROLE or plan["evidence"] not in {"cpu", "deployment"}
            or not isinstance(plan["workers"], int) or plan["workers"] <= 0):
        raise ValueError("Expected a declared suite role, live evidence, and positive workers")
    Budget(**plan["budget"])
    LocalBackend(plan["endpoint"], plan["model"], plan["api"], plan["temperature"])
    arms = [(arm["strategy"], arm["seed"], arm_budget(plan, arm)["output_tokens"]) for arm in plan["arms"]]
    if (not arms or len(set(arms)) != len(arms)
            or any(strategy not in STRATEGIES or type(seed) is not int or seed < 0
                   or type(tokens) is not int or tokens <= 0 for strategy, seed, tokens in arms)):
        raise ValueError("Expected unique supported strategy, seed, and output-budget combinations")
    for key in ("checkpoint", "weight_sha256", "backend_revision", "quantization"):
        if not isinstance(plan[key], str) or not plan[key]:
            raise ValueError(f"Missing model or backend metadata: {key}")
    if len(plan["weight_sha256"]) != 64 or any(c not in "0123456789abcdef" for c in plan["weight_sha256"]):
        raise ValueError("Expected a SHA-256 model digest")


def freeze(plan_file, lock_file, weights):
    plan = load(plan_file)
    validate(plan)
    with weights.open("rb") as stream:
        actual = hashlib.file_digest(stream, "sha256").hexdigest()
    if actual != plan["weight_sha256"]:
        raise ValueError("Model weights differ from the declared digest")
    write_new(lock_file, {"schema": 1, "plan": plan, **runtime()})


def suite_identity(manifest, role):
    raw = manifest.read_bytes()
    specification = json.loads(raw)
    if specification.get("group", "development") != role:
        raise ValueError("Manifest group must match the frozen experiment role")
    root = manifest.parent
    return {
        "manifest_sha256": sha(raw),
        "support_sha256": {name: sha(data) for name, data in
                           read_support(root, specification.get("support_files", [])).items()},
        "snapshot_sha256": {case["id"]: digest(snapshot((root / case["repo"]).resolve()))
                            for case in specification["cases"]},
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
    suffix = f"-{arm['output_tokens']}t" if "output_tokens" in arm else ""
    folder = out / f"{strategy}-{seed}{suffix}"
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
    identity = {"lock_sha256": sha(lock_file.read_bytes()), **suite_identity(manifest, plan["role"])}
    out.mkdir(mode=0o700, parents=True, exist_ok=True)
    marker = out / "inputs.private.json"
    if marker.exists():
        if load(marker) != identity:
            raise ValueError("Frozen plan or suite content changed since the first arm")
    else:
        write_new(marker, identity)
    rows = []
    for arm in plan["arms"]:
        if suite_identity(manifest, plan["role"]) != {k: v for k, v in identity.items() if k != "lock_sha256"}:
            raise ValueError("Suite content changed during the run")
        result = run_arm(manifest, plan, arm, out)
        rows.append({"strategy": arm["strategy"], "seed": arm["seed"],
                     "output_budget": arm_budget(plan, arm)["output_tokens"], **result["summary"]})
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
    run = actions.add_parser("run")
    run.add_argument("lock", type=Path)
    run.add_argument("manifest", type=Path)
    run.add_argument("output", type=Path)
    args = parser.parse_args()
    try:
        if args.action == "freeze":
            freeze(args.plan, args.lock, args.weights)
        else:
            execute(args.lock, args.manifest, args.output)
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as exc:
        parser.exit(2, f"run_matrix: {exc}\n")


if __name__ == "__main__":
    main()
