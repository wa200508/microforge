"""Run a frozen, resumable CPU campaign over capable budgets and peer populations."""

import argparse
from collections import Counter
from contextlib import ExitStack, closing, contextmanager
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
from time import monotonic, sleep
from urllib.error import URLError
from urllib.request import ProxyHandler, build_opener

from recheck_campaign import (
    ROOT, ENGINEERING, case_command, case_result, git, read, run_process, sha, study_summary, write_new,
)
from expanded.run_matrix import abandoned_attempts

PROFILE_DIR = ROOT / "benchmarks/expanded/profiles"
HOST, PORT = "127.0.0.1", 18092
ENDPOINT = f"http://{HOST}:{PORT}"
CHECKPOINTS = {"qwen35-4b": "small-model-allocation-cpu", "qwen3-4b": "swarm-citations-qwen3-4b"}


def schedule():
    jobs = []
    for population, seed in ((32, 29), (8, 29), (16, 29), (32, 41)):
        for model in CHECKPOINTS:
            for mode in ("private", "immediate") if seed == 29 else ("immediate", "private"):
                jobs.append({
                    "id": f"peer-{model}-{population}-{mode}-{seed}", "kind": "peer",
                    "model": model, "reasoning": False, "population": population,
                    "rounds": 64 // population, "mode": mode, "seed": seed,
                    "tokens_per_turn": 512, "timeout": 6300,
                })
        if population == 32 and seed == 29:
            for reasoning in (True, False):
                for cap, task in ((2048, "delayed-retry"), (8192, "delayed-retry"),
                                  (8192, "checkpoint-upgrade"), (8192, "lease-api")):
                    jobs.append({
                        "id": f"repair-qwen35-{task}-{cap}-reasoning-{int(reasoning)}",
                        "kind": "case", "model": "qwen35-4b", "reasoning": reasoning, "case": task,
                        "manifest": ENGINEERING, "strategy": "baseline", "seed": 29, "timeout": 2670,
                        "budget": {"output_tokens": cap, "attempts": 1, "context_chars": 8000,
                                   "seconds": 2600, "check_seconds": 30},
                    })
    return jobs


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def campaign_profile(job, server_version):
    base = read(PROFILE_DIR / (CHECKPOINTS[job["model"]] + ".json"))
    profile = {key: base[key] for key in ("checkpoint", "weight_sha256", "quantization", "model")}
    return profile | {
        "evidence": "cpu", "endpoint": ENDPOINT + "/v1", "api": "openai",
        "temperature": 0.2, "seed": job["seed"],
        "backend_revision": f"{server_version}, CPU two threads, context 16384, one slot, "
                            f"no prompt caching, reasoning {'1536 tokens' if job['reasoning'] else 'off'}",
    }


def healthy():
    try:
        with build_opener(ProxyHandler({})).open(ENDPOINT + "/health", timeout=1) as response:
            return response.status == 200
    except (OSError, URLError):
        return False


@contextmanager
def server(args, state, job, weights):
    if healthy():
        raise ValueError("The overnight inference endpoint is occupied")
    settings = ["--reasoning", "on", "--reasoning-format", "deepseek", "--reasoning-budget", "1536"] if job[
        "reasoning"] else ["--reasoning", "off"]
    name = f"{job['model']}-reasoning-{int(job['reasoning'])}"
    command = [str(args.server), "-m", str(weights), "--alias", job["model"], "--host", HOST, "--port", str(PORT),
               "-ngl", "0", "-t", "2", "-c", "16384", "-np", "1", "--no-repack",
               "--cache-ram", "0", "--no-cache-prompt", *settings]
    with (state / f"server-{name}.private.log").open("ab") as logs:
        process = subprocess.Popen(command, stdout=logs, stderr=subprocess.STDOUT)
        try:
            for _ in range(90):
                if healthy():
                    break
                if process.poll() is not None:
                    raise RuntimeError(f"Inference server exited with status {process.returncode}")
                sleep(1)
            else:
                raise TimeoutError("Inference server failed to start")
            yield process
        finally:
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()


def execute(job, folder, profile, weights, deadline, env):
    folder.mkdir(exist_ok=True)
    attempt = folder / f"invocation-{len(list(folder.glob('invocation-*'))):04}"
    attempt.mkdir()
    if job["kind"] == "peer":
        profile_path = folder / "profile.json"
        write_new(profile_path, profile)
        command = ["research/expanded/swarm_peers.py", "--state", str(folder / "analysis"),
                   "--profile", str(profile_path), "--weights", str(weights), "--seconds-per-turn", "90"]
        for key in ("mode", "population", "rounds", "tokens_per_turn"):
            command.extend(("--" + key.replace("_", "-"), str(job[key])))
    else:
        command = case_command(job, folder, profile, str)
    outfile = attempt / "stdout.private.log"
    exitcode = run_process([sys.executable, *command], outfile, attempt / "stderr.private.log",
                           min(deadline, monotonic() + job["timeout"]), env=env)
    if exitcode:
        return {"status": "execution_error", "exit_code": exitcode}
    report = read(outfile)
    result = study_summary(report) if job["kind"] == "peer" else case_result(report)
    return {"status": "completed", "result": result}


def summary(state, active=None):
    plan = read(state / "plan.json")
    rows = []
    for job in plan["jobs"]:
        folder = state / job["id"]
        outcome = folder / "outcome.json"
        progress = folder / "progress.json"
        status = read(outcome) if outcome.exists() else read(progress) if progress.exists() else {"status": "pending"}
        row = {"job": job, **status}
        if job["kind"] == "case" and folder.exists():
            prior = abandoned_attempts(folder)
            if prior:
                row["unreturned_inference"] = [{key: event.get(key) for key in (
                    "attempt", "seed", "request_sha256", "reserved_tokens", "output_tokens",
                    "completion_boundary", "state")} for event in prior]
        rows.append(row)
    return {"evidence": "fresh_cpu_development", "source_revision": plan["source_revision"], "updated": now(),
            "status": dict(Counter(row["status"] for row in rows)), "active": active, "rows": rows}


def run(args):
    state = args.state
    jobs = schedule()
    if args.hours <= 0:
        raise ValueError("The campaign needs a positive execution window")
    if git("status", "--porcelain").strip():
        raise ValueError("Use a clean, frozen repository checkout")
    version = subprocess.check_output([str(args.server), "--version"], stderr=subprocess.STDOUT,
                                      text=True, timeout=10).splitlines()[0]
    plan = {
        "source_revision": git("rev-parse", "HEAD").decode().strip(), "server_sha256": sha(args.server),
        "profiles": {job["id"]: campaign_profile(job, version) for job in jobs}, "jobs": jobs,
    }
    marker = state / "plan.json"
    if marker.exists() and read(marker) != plan:
        raise ValueError("Existing state belongs to different experiment inputs")
    weights = {model: args.weights_dir / (model + ".gguf") for model in CHECKPOINTS}
    for model, path in weights.items():
        expected = read(PROFILE_DIR / (CHECKPOINTS[model] + ".json"))["weight_sha256"]
        if sha(path) != expected:
            raise ValueError(f"Unexpected weight hash for {model}")
    if not marker.exists():
        write_new(marker, plan)
    deadline = monotonic() + args.hours * 3600
    temporary = state / "tmp"
    temporary.mkdir(exist_ok=True)
    env = os.environ | {"PYTHONPATH": str(ROOT / "src"), "TMPDIR": str(temporary)}
    write_new(state / "summary.json", summary(state))
    with ExitStack() as resources:
        running_key = client = None
        for job in jobs:
            folder = state / job["id"]
            outcome = folder / "outcome.json"
            if outcome.exists():
                continue
            if monotonic() >= deadline or shutil.disk_usage(state).free < 24 * 1024**2:
                break
            folder.mkdir(exist_ok=True)
            write_new(folder / "progress.json", {"status": "running", "started": now()})
            write_new(state / "summary.json", summary(state, job["id"]))
            key = (job["model"], job["reasoning"])
            try:
                if running_key != key or client.poll() is not None:
                    resources.close()
                    running_key = None
                    client = resources.enter_context(server(args, state, job, weights[job["model"]]))
                    running_key = key
                result = execute(job, folder, plan["profiles"][job["id"]], weights[job["model"]], deadline, env)
            except subprocess.TimeoutExpired:
                write_new(folder / "progress.json", {"status": "interrupted", "at": now()})
                write_new(state / "summary.json", summary(state))
                break
            except (OSError, ValueError, KeyError, RuntimeError) as exc:
                result = {"status": "infrastructure_error", "error": str(exc)}
            write_new(outcome, result | {"finished": now()})
            write_new(state / "summary.json", summary(state))
            print(job["id"], result["status"], flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--state", type=Path, required=True)
    parser.add_argument("--server", type=Path)
    parser.add_argument("--weights-dir", type=Path)
    parser.add_argument("--hours", type=float, default=7.5)
    parser.add_argument("--summarize", action="store_true")
    args = parser.parse_args()
    args.state = args.state.resolve()
    if args.summarize:
        print(json.dumps(summary(args.state), indent=2))
        return
    if not args.server or not args.weights_dir:
        parser.error("Provide the local server and the directory containing both pinned GGUF files")
    args.server, args.weights_dir = args.server.resolve(), args.weights_dir.resolve()
    args.state.mkdir(parents=True, exist_ok=True, mode=0o700)
    with closing(sqlite3.connect(args.state / "run.lock.sqlite", timeout=0)) as lock:
        lock.execute("BEGIN EXCLUSIVE")
        run(args)


if __name__ == "__main__":
    main()
