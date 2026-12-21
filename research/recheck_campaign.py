"""Run the CPU research recheck, keeping original verdicts and restart journals."""

import argparse
from collections import Counter
from contextlib import closing
import hashlib
import json
import os
from pathlib import Path
import shutil
import signal
import sqlite3
import subprocess
import sys
from time import monotonic, sleep
from urllib.error import URLError
from urllib.request import ProxyHandler, build_opener

from microforge.agent import Budget
from microforge.bench import evaluate

from expanded.run_matrix import ENTRY, abandoned_attempts, newest_journal
from expanded.swarm_lendline import read, write_new
from measurement_audit import case_result, case_summary, check_pair, historical, walked_attempts


ROOT = Path(__file__).resolve().parents[1]
ENGINEERING = "benchmarks/engineering/suite.json"
SMOKE = "benchmarks/smoke.json"
PROFILE_FILE = "benchmarks/expanded/profiles/small-model-allocation-cpu.json"
REFERENCE = "45fffd92f11d4e3015cd5039e69ed00e7f74bbae"
LEASE = "lease-api"
QUEUE = "delayed-retry"
CASE_SECONDS = 600
ENDPOINT = "http://127.0.0.1:18082"


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT)


def sha(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def control_jobs():
    def control(name, *argv, requires=None):
        return {"id": name, "evidence": "apparatus_control", "argv": argv, "requires": requires, "timeout": 240}

    rows = [
        control("unit", "-m", "unittest", "discover", "-s", "tests", "-q"),
        control("smoke-authored", "-c", ENTRY, SMOKE, "--evidence", "mock"),
        control("kernel-100", "research/kernel_experiment.py", "--activate-standby"),
        control("engineering-stock-and-reference", "benchmarks/engineering/check_suite.py", requires="node"),
        control("engineering-public-contracts", "benchmarks/engineering/check_suite.py", "{state}/contracts/suite.json",
                requires="node"),
    ]
    for manifest in sorted((ROOT / "benchmarks/expanded").glob("*.json")):
        name = manifest.stem
        command = ["benchmarks/expanded/check_suite.py"]
        if name != "fluxgrid-translation":
            command.append(manifest.relative_to(ROOT).as_posix())
        rows.append(control(f"fixture-{name}", *command, requires="julia" if name == "fluxgrid-translation" else None))
    for name in ("swarm_peers", "swarm_peer_branch", "prediction_study", "rule_prediction_study",
                 "numeric_rule_diagnostic", "spread_repair_study", "spread_knowledge_probe", "call_binding_study"):
        rows.append(control(name, f"research/expanded/{name}.py", "--check-controls"))
    for name in ("yard_scope_probe", "yard_binding_probe", "symbol_edit_probe", "adaptive_symbols_probe",
                 "range_edit_probe", "lendline_causal_control", "evidence_controls", "swarm_lendline"):
        rows.append(control(name, f"research/expanded/{name}.py"))
    rows.extend([
        control("causal-lendline-control", "research/expanded/causal_collaboration.py", "--case", "lendline",
                "--check-probes", "--state", "{invocation}/analysis"),
        control("causal-quarry-control", "research/expanded/causal_collaboration.py", "--case", "quarry",
                "--check-probes", "--state", "{invocation}/analysis"),
        control("citation-control", "research/expanded/swarm_citations.py", "--mode", "scripted",
                "--state", "{invocation}/analysis", "--invocation-gate", "--output-tokens", "4096"),
        control("organization-control", "research/expanded/organization_probe.py", "--output", "{invocation}/analysis"),
        control("retrieval-at-scale", "research/expanded/lendline_scale_probe.py", "{invocation}/variants",
                "--sites", "96", "--sites", "384", "--budget", "2400", "--budget", "6000"),
        control("workshop-100-registered", "research/expanded/swarm_workshop.py", "--evidence", "mock",
                "--population", "100"),
    ])
    return rows


def live_jobs():
    def case(name, task, cap, *, attempts=1, strategy="baseline", manifest=ENGINEERING, context=8000):
        return {"id": name, "evidence": "fresh_cpu", "kind": "case", "case": task, "manifest": manifest,
                "strategy": strategy, "seed": 29, "timeout": CASE_SECONDS + 70,
                "budget": {"output_tokens": cap, "attempts": attempts, "context_chars": context,
                           "seconds": CASE_SECONDS, "check_seconds": 30}}

    def study(name, script, *argv, seconds=1200):
        return {"id": name, "evidence": "fresh_cpu", "kind": "study", "timeout": seconds,
                "argv": [f"research/expanded/{script}.py", "--state", "{job}/analysis", "--profile", "{state}/profile.json",
                         "--weights", "{weights}", *argv]}

    rows = [case(f"cap-{task}-{cap}", task, cap) for task in (QUEUE, LEASE) for cap in (512, 2048, 4096)]
    rows.extend([case(f"split-{task}", task, 4096, attempts=2) for task in (QUEUE, LEASE)])
    rows.extend([
        case("lease-public-feedback", LEASE, 4096, attempts=2, manifest="{state}/contracts/suite.json"),
        case("lease-operation-feedback", LEASE, 4096, attempts=2, manifest="{state}/lease-contracts/suite.json"),
        case("lease-context-baseline", LEASE, 4096, context=1200),
        case("lease-context-hybrid", LEASE, 4096, context=1200, strategy="hybrid"),
        study("binding-spread", "call_binding_study", "--case", "spread"),
        study("binding-relay", "call_binding_study", "--case", "relay"),
        study("causal-lendline", "causal_collaboration", "--case", "lendline", "--tokens-per-call", "1024"),
        study("causal-quarry", "causal_collaboration", "--case", "quarry", "--tokens-per-call", "1024"),
        study("citation-full-report", "swarm_citations", "--mode", "live", "--invocation-gate",
              "--output-tokens", "4096", "--seconds", "600", seconds=1400),
        study("peer-note-calibration", "swarm_peers", "--population", "2", "--rounds", "2",
              "--mode", "private", "--tokens-per-turn", "512", seconds=550),
    ])
    rows.extend(case(f"smoke-{strategy}-{item['id']}", item["id"], 1024, manifest=SMOKE, strategy=strategy, context=1200)
                for item in read(ROOT / SMOKE)["cases"] for strategy in ("baseline", "hybrid"))
    rows.extend(case(f"engineering-{item['id']}", item["id"], 4096) for item in read(ROOT / ENGINEERING)["cases"]
                if item["id"] not in (QUEUE, LEASE))
    rows.extend([
        study("spread-repair", "spread_repair_study", "--variant", "rounded_center", seconds=1450),
        study("rules-spread", "rule_prediction_study", "--case", "spread"),
        study("rules-quarry", "rule_prediction_study", "--case", "quarry"),
    ])
    for mode in ("private", "immediate"):
        rows.append(study(f"peers-eight-{mode}", "swarm_peers", "--population", "8", "--rounds", "2",
                          "--mode", mode, "--tokens-per-turn", "512", seconds=1550) | {"admission": "peer-note-calibration"})
    return rows


def archive_pair(directory):
    results, texts = {}, {}
    matched = None
    for count, label in ((1, "baseline-29-a1"), (2, "baseline-29-a2")):
        path = directory / label / "report.private.json"
        original = read(path)
        settings = {key: original[key] for key in ("model", "strategy", "seed", "sampling", "runtime_sha256",
                                                   "manifest_sha256", "support_sha256")}
        settings["budget"] = {key: value for key, value in original["budget"].items() if key != "attempts"}
        if matched is not None and settings != matched:
            raise ValueError("Archived arms do not use the same runtime, sampling, and total allowance")
        matched = settings
        case_ids = [row["id"] for row in original["cases"]]
        replay = evaluate(ROOT / ENGINEERING, original["strategy"], Budget(**original["budget"]), original["seed"],
                          None, "replay", original["model"], replay_report=original, case_ids=case_ids)
        verdict = lambda row: (row["id"], row["success"], row["acceptance"], row["regression"], row["agent_status"])
        if list(map(verdict, original["cases"])) != list(map(verdict, replay["cases"])):
            raise ValueError("Archived verdict changed on replay")
        results[count] = {row["id"]: case_summary(row) for row in replay["cases"]}
        texts[count] = {row["id"]: row["replay"][0]["text"] for row in original["cases"]}
    return {"evidence": "archived_reply_replay", "new_inference_calls": 0, "original_verdicts_reproduced": True,
            "comparisons": {case: check_pair(results[2][case], results[1][case], texts[2][case], texts[1][case])
                            for case in (QUEUE, LEASE)}}


def referenced_groups():
    data = json.loads(git("show", f"{REFERENCE}:research/results/overnight-measurement-audit.json"))
    groups = {}
    for row in data["records"]:
        if row["kind"] == "case":
            key = (row["model"], row["suite"], row["workflow"], row["budget"]["output_tokens"],
                   row["budget"]["attempts"], row["budget"]["seconds"])
            outcomes = [(key, row["outcome"])]
        else:
            outcomes = [((row["model"], "binding", row["case"], row["tokens_per_call"], arm, row["seconds_per_call"]),
                         result) for arm, result in row["arms"].items()]
        for key, outcome in outcomes:
            item = groups.setdefault(key, {"model": key[0], "suite": key[1], "workflow_or_case": key[2],
                                           "cap": key[3], "attempts_or_encoding": key[4], "seconds": key[5],
                                           "observations": 0, "passed": 0})
            item["observations"] += 1
            item["passed"] += outcome["success"] is True
    return {"source_revision": REFERENCE, "hardware": data["source_environment"]["gpu"],
            "evidence": "archived_deployment_observations", "new_inference_calls": 0, "groups": list(groups.values())}


def audit(state, args):
    paths = [ROOT / item for item in git("ls-files", ":(glob)research/**/results/*.json")
             .decode().splitlines() if not Path(item).name.startswith("recheck-")]
    result = historical(paths, ROOT)
    if args.allocation_archive:
        result["allocation_replay"] = archive_pair(args.allocation_archive)
    if args.reference_audit:
        result["larger_branch"] = referenced_groups()
    write_new(state / "historical-audit.json", result)


def case_command(job, folder, profile, expand):
    index = len(list(folder.glob("run-*.private.jsonl")))
    previous = newest_journal(folder)
    command = ["-c", ENTRY, expand(job["manifest"]), "--case", job["case"], "--evidence", "cpu", "--trace",
               "--strategy", job["strategy"], "--seed", str(job["seed"]), "--model", profile["model"],
               "--endpoint", profile["endpoint"], "--temperature", str(profile["temperature"]), "--api", profile["api"],
               "--journal", str(folder / f"run-{index:04}.private.jsonl"),
               "--inference-journal", str(folder / f"inference-{index:04}.private.jsonl")]
    for name, value in job["budget"].items():
        command.extend(("--" + name.replace("_", "-"), str(value)))
    if previous:
        command.extend(("--resume-from", str(previous)))
    return command


def run_process(command, stdout, stderr, deadline, *, env):
    with stdout.open("wb") as sink, stderr.open("wb") as logs:
        with subprocess.Popen(command, cwd=ROOT, stdout=sink, stderr=logs, env=env, start_new_session=True) as child:
            try:
                return child.wait(timeout=max(0.01, deadline - monotonic()))
            except (subprocess.TimeoutExpired, KeyboardInterrupt):
                try:
                    if os.name == "posix":
                        os.killpg(child.pid, signal.SIGKILL)
                    else:
                        child.kill()
                except ProcessLookupError:
                    pass
                child.wait()
                raise


def study_summary(report):
    selected = {key: report[key] for key in ("case", "mode", "population", "rounds", "cooperation", "outcomes",
                                            "role_count", "initial_correct", "selected_conflicts", "runtime_sha256",
                                            "snapshot_sha256", "starting_snapshot_sha256", "manifest_sha256",
                                            "judge_sha256", "source_sha256", "public_evidence_sha256", "catalogue_sha256",
                                            "token_cap", "seconds_per_arm", "tokens_per_call", "seconds_per_call",
                                            "seed", "tokens_per_turn", "seconds_per_turn", "setup_seconds",
                                            "this_invocation_seconds", "serial_dispatch_concurrency",
                                            "resident_model_instances", "public_packet_sha256", "transfer_inputs_sha256")
                if key in report}
    selected["arms"] = {name: {key: row[key] for key in ("state", "status", "success", "correct", "corrected_initial",
                                                       "regressed_initial", "checks", "judge", "accepted_roles",
                                                       "verification_seconds") if key in row}
                        for name, row in report.get("arms", {}).items()}
    selected["attempts"] = list(walked_attempts(report))
    if "rules_compiled" in report:
        selected["rules_submitted"] = report["rules_submitted"]
        selected["rules_compiled"] = report["rules_compiled"]
        keys = ("state", "prediction_scores", "case_count", "correct", "evidence_distinguishes_decision",
                "invalid_rule_results", "new_inference_calls")
        selected["prediction_outcomes"] = {name: {key: report[name][key] for key in keys if key in report[name]}
                                           for name in ("direct", "rules", "transfer")}
    if "valid_notes" in report:
        selected["valid_notes"] = len(report["valid_notes"])
        selected["scheduled_turns"] = report["population"] * report["rounds"]
        selected["max_topics_possible"] = min(report["role_count"], selected["scheduled_turns"])
        resources = report["resources"]
        selected["resources"] = {key: resources[key] for key in (
            "inference_calls", "generated_tokens", "logical_input_tokens", "processed_input_tokens",
            "reserved_output_tokens") if key in resources}
        selected["attempted_agents"] = resources["attempted_agents"]
        selected["completed_agents"] = resources["completed_all_turns_agents"]
    return selected


def control_verdict(name, outfile):
    if name == "smoke-authored":
        summary = read(outfile)["summary"]
        return summary["cases"] > 0 and summary["successes"] == summary["cases"]
    if name == "kernel-100":
        report = read(outfile)
        return report["logical_agents"] == report["activated_agents"] == 100 and report["integration_passed"] is True
    return True


def run_job(job, state, args, profile, deadline, env):
    folder = state / "jobs" / job["id"]
    folder.mkdir(parents=True, exist_ok=True)
    if job.get("requires") and not shutil.which(job["requires"], path=env.get("PATH")):
        return {"status": "unavailable", "required_executable": job["requires"]}
    if "admission" in job:
        gate = read(state / "jobs" / job["admission"] / "outcome.json")
        if gate.get("status") != "completed" or gate["result"].get("valid_notes", 0) < 4:
            return {"status": "not_admitted", "admission": "four valid calibration turns required"}
    index = len(list(folder.glob("invocation-*")))
    invocation = folder / f"invocation-{index:04}"
    invocation.mkdir()

    def expand(arg):
        return arg.replace("{state}", str(state)).replace("{job}", str(folder)).replace(
            "{invocation}", str(invocation)).replace("{weights}", str(args.weights))

    is_case = job.get("kind") == "case"
    command = (case_command(job, folder, profile, expand) if is_case else [expand(arg) for arg in job["argv"]])
    outfile = invocation / "stdout.private.log"
    limit = min(deadline, monotonic() + job["timeout"])
    exitcode = run_process([sys.executable, *command], outfile, invocation / "stderr.private.log", limit, env=env)
    if exitcode:
        return {"status": "execution_error", "exit_code": exitcode}
    if job["evidence"] == "apparatus_control" and not control_verdict(job["id"], outfile):
        return {"status": "control_failed", "stdout_sha256": sha(outfile)}
    result = {"stdout_sha256": sha(outfile)}
    if is_case:
        report = read(outfile)
        write_new(folder / "report.private.json", report)
        result = case_result(report)
    elif job.get("kind") == "study":
        result = study_summary(read(outfile))
    return {"status": "completed", "result": result}


def summarize(state):
    plan = read(state / "plan.json")
    rows = []
    case_reports = {}
    for job in plan["jobs"]:
        folder = state / "jobs" / job["id"]
        path = folder / "outcome.json"
        interrupted = folder / "interrupted.json"
        row = read(path) if path.exists() else read(interrupted) if interrupted.exists() else {"status": "pending"}
        if job.get("kind") == "case" and folder.exists():
            prior = abandoned_attempts(folder)
            if prior:
                row["abandoned_inference"] = [{key: event.get(key) for key in (
                    "attempt", "state", "seed", "request_sha256", "reserved_tokens", "output_tokens",
                    "input_tokens", "processed_input_tokens", "completion_boundary")} for event in prior]
        rows.append({"job": job, **row})
        if row["status"] == "completed" and job.get("kind") == "case":
            case_reports[job["id"]] = (row["result"]["case"], read(folder / "report.private.json")["cases"][0])
    comparisons = []
    for task in (QUEUE, LEASE):
        for label in (f"cap-{task}-512", f"cap-{task}-2048", f"split-{task}"):
            wide = f"cap-{task}-4096"
            if label in case_reports and wide in case_reports:
                left, right = case_reports[label], case_reports[wide]
                text = lambda case: case["replay"][0]["text"] if case["replay"] else None
                comparisons.append({"case": task, "short": label, "wide": wide,
                                    **check_pair(left[0], right[0], text(left[1]), text(right[1]))})
    status = {kind: dict(Counter(row["status"] for row in rows if row["job"]["evidence"] == kind))
              for kind in ("apparatus_control", "fresh_cpu")}
    return {"source_revision": plan["source_revision"], "profile": plan["profile"], "status": status,
            "completion_comparisons": comparisons, "rows": rows}


def replay_completed(state, summary):
    """Check completed case verdicts with archived replies and no live backend."""
    rows = []
    for row in summary["rows"]:
        job = row["job"]
        if job.get("kind") != "case" or row["status"] != "completed":
            continue
        source = read(state / "jobs" / job["id"] / "report.private.json")
        original, = source["cases"]
        if len(original["replay"]) != len(original["attempts"]):
            rows.append({"job": job["id"], "status": "missing_returned_reply"})
            continue
        manifest = ROOT / job["manifest"].replace("{state}", str(state.resolve()))
        replay = evaluate(manifest, source["strategy"], Budget(**source["budget"]), source["seed"], None,
                          "replay", source["model"], trace=True, replay_report=source, case_ids=(job["case"],))
        replacement, = replay["cases"]
        same = all(original[field] == replacement[field] for field in ("acceptance", "regression", "success", "agent_status", "patch"))
        rows.append({"job": job["id"], "status": "matched" if same else "diverged"})
    return {"evidence": "archived_reply_replay", "new_inference_calls": 0, "cases": rows}


def serve(args, state, env):
    probe = build_opener(ProxyHandler({}))

    def healthy():
        try:
            with probe.open(ENDPOINT + "/health", timeout=1) as response:
                return response.status == 200
        except (OSError, URLError):
            return False

    if healthy():
        raise ValueError("The campaign endpoint is already occupied")
    with (state / "server.private.log").open("ab") as logs:
        child = subprocess.Popen([str(args.server), "-m", str(args.weights), "--alias", "qwen35-4b", "--host",
                                  "127.0.0.1", "--port", "18082", "-ngl", "0", "-t", "2", "-c", "16384", "-np",
                                  "1", "--no-repack", "--cache-ram", "0", "--no-cache-prompt", "--reasoning", "off"],
                                 env=env, stdout=logs, stderr=subprocess.STDOUT)
    for _ in range(60):
        if child.poll() is not None or healthy():
            break
        sleep(1)
    if child.poll() is None and healthy():
        return child
    if child.poll() is None:
        child.terminate()
    child.wait()
    raise ValueError("The local inference server did not become ready")


def run(args):
    state = args.state.resolve()
    state.mkdir(parents=True, exist_ok=True, mode=0o700)
    profile = {key: value for key, value in read(ROOT / PROFILE_FILE).items()
               if key in ("evidence", "checkpoint", "weight_sha256", "quantization", "model", "api", "endpoint", "temperature")}
    profile |= {"seed": 29, "backend_revision": "llama.cpp CPU, two threads, 16384 context, one slot, reasoning off, cache off"}
    if not args.offline and sha(args.weights) != profile["weight_sha256"]:
        raise ValueError("Model weights differ from the pinned checkpoint")
    jobs = control_jobs() + ([] if args.offline else live_jobs())
    if args.only:
        requested = set(args.only)
        if not requested <= {job["id"] for job in jobs}:
            raise ValueError("Requested job is outside the selected campaign")
        requested.update(job["admission"] for job in jobs if job["id"] in requested and "admission" in job)
        jobs = [job for job in jobs if job["id"] in requested]
    plan = json.loads(json.dumps({"source_revision": git("rev-parse", "HEAD").decode().strip(), "profile": profile,
                                 "server_sha256": None if args.offline else sha(args.server), "jobs": jobs,
                                 "archive": str(args.allocation_archive), "reference_audit": args.reference_audit}))
    marker = state / "plan.json"
    if marker.exists() and read(marker) != plan:
        raise ValueError("Campaign inputs changed. Use a new state directory.")
    if not marker.exists():
        write_new(marker, plan)
        write_new(state / "profile.json", profile)
    temporary = state / "tmp"
    temporary.mkdir(exist_ok=True)
    env = os.environ | {"PYTHONPATH": str(ROOT / "src"), "TMPDIR": str(temporary)}
    if args.julia_bin:
        env["PATH"] = str(args.julia_bin) + os.pathsep + env["PATH"]
    deadline = monotonic() + args.seconds
    if not (state / "historical-audit.json").exists():
        audit(state, args)
    if not (state / "contracts/suite.json").exists():
        subprocess.run([sys.executable, "research/engineering-cycle/prepare_feedback.py", str(state / "contracts"),
                        "--contracts"], env=env, cwd=ROOT, check=True)
    if any(job["id"] == "lease-operation-feedback" for job in jobs) and not (state / "lease-contracts/suite.json").exists():
        subprocess.run([sys.executable, "research/engineering-cycle/prepare_feedback.py", str(state / "lease-contracts"),
                        "--contracts", "--lease-operation-checks"], env=env, cwd=ROOT, check=True)
    server = None
    try:
        for job in jobs:
            marker = state / "jobs" / job["id"] / "outcome.json"
            if marker.exists():
                continue
            if monotonic() >= deadline:
                break
            if job["evidence"] == "fresh_cpu" and server is None:
                server = serve(args, state, env)
            try:
                result = run_job(job, state, args, profile, deadline, env)
            except subprocess.TimeoutExpired:
                if monotonic() >= deadline:
                    write_new(marker.with_name("interrupted.json"), {"status": "interrupted", "reason": "campaign deadline"})
                    break
                result = {"status": "interrupted", "reason": "per-job deadline"}
            except (OSError, ValueError, KeyError, TypeError) as exc:
                result = {"status": "execution_error", "error_type": type(exc).__name__}
            write_new(marker, result)
            write_new(state / "summary.json", summarize(state))
            print(f"{job['id']} {result['status']}", flush=True)
    finally:
        if server is not None:
            server.terminate()
            try:
                server.wait(timeout=10)
            except subprocess.TimeoutExpired:
                server.kill()
                server.wait()
        summary = summarize(state)
        write_new(state / "summary.json", summary)
        print(json.dumps(summary["status"]), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--state", type=Path, required=True)
    parser.add_argument("--weights", type=Path)
    parser.add_argument("--server", type=Path)
    parser.add_argument("--julia-bin", type=Path)
    parser.add_argument("--allocation-archive", type=Path)
    parser.add_argument("--reference-audit", action="store_true")
    parser.add_argument("--offline", action="store_true")
    parser.add_argument("--only", action="append", help="Run a named job in a separate campaign state")
    parser.add_argument("--summarize", action="store_true")
    parser.add_argument("--replay-completed", action="store_true")
    parser.add_argument("--seconds", type=int, default=4500)
    args = parser.parse_args()
    if args.summarize or args.replay_completed:
        summary = summarize(args.state)
        print(json.dumps(replay_completed(args.state, summary) if args.replay_completed else summary, indent=2))
        return
    if not args.offline and not (args.weights and args.server):
        parser.error("Supply --server and --weights for live CPU inference, or use --offline")
    if args.seconds <= 0:
        parser.error("Choose a positive execution window")
    for key in ("weights", "server", "julia_bin", "allocation_archive"):
        if getattr(args, key) is not None:
            setattr(args, key, getattr(args, key).resolve())
    args.state.mkdir(parents=True, exist_ok=True, mode=0o700)
    with closing(sqlite3.connect(args.state / "runner.sqlite", timeout=0)) as lock:
        lock.execute("BEGIN EXCLUSIVE")
        run(args)


if __name__ == "__main__":
    main()
