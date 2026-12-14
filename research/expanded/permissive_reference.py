"""Run Pi with local llama.cpp and judge candidate workspaces separately."""

import argparse
import hashlib
import json
import subprocess
from pathlib import Path
from time import monotonic

from microforge.bench import digest, read_support
from microforge.workspace import snapshot, staged

from swarm_lendline import write_new


PI_RELEASE = "v1.10.0"
PI_ARCHIVE_SHA256 = "9d3ab63c88f9974b74526b206592f50b2ef6e5858a5016d174a0234b28a6bd82"
PYTHON = "/usr/bin/python3"
TASK_PREFIX = ("Work on the repository in the current directory. Inspect its source and public documentation, "
               "implement the requested change in the working tree, and run relevant checks.\n\n")
BOOT = r'''set -euo pipefail
seconds=$1
alias=$2
thinking=$3
reasoning=$4
shift 4
git init -q
git add -A
git -c user.name=Evaluation -c user.email=eval@localhost commit -qm starting
export LD_LIBRARY_PATH=/llama
/llama/llama-server -m /weights.gguf --alias "$alias" --host 127.0.0.1 --port 18084 \
  -ngl 0 -t 2 -c 16384 -np 1 --no-repack --jinja --reasoning "$reasoning" --reasoning-format deepseek \
  --reasoning-budget 1536 >&2 &
pid=$!
trap 'kill "$pid" 2>/dev/null || true; wait "$pid" || true' EXIT
for i in $(seq 1 90); do
    if curl --max-time 1 -fsS http://127.0.0.1:18084/health >/dev/null 2>&1; then break; fi
    kill -0 "$pid" || exit 70
    sleep 1
done
curl --max-time 2 -fsS http://127.0.0.1:18084/health >/dev/null
timeout --kill-after=5 "$seconds" /pi/pi --agent-dir /agent --mode json --no-session \
  --offline --no-extensions --no-mcp --no-skills --no-context-files --no-prompt-templates --no-themes \
  --tools read,bash,edit,write --model "local/$alias" --thinking "$thinking" -- "$1"
'''


def sandbox(work):
    return ["bwrap", "--unshare-all", "--die-with-parent", "--new-session", "--clearenv",
            "--ro-bind", "/usr", "/usr", "--ro-bind", "/bin", "/bin", "--ro-bind-try", "/lib", "/lib",
            "--ro-bind-try", "/lib64", "/lib64", "--dir", "/etc", "--ro-bind-try", "/etc/ld.so.cache", "/etc/ld.so.cache",
            "--proc", "/proc", "--dev", "/dev", "--tmpfs", "/tmp", "--dir", "/home",
            "--setenv", "HOME", "/home", "--setenv", "PATH", "/usr/bin:/bin", "--setenv", "LC_ALL", "C.UTF-8",
            "--bind", str(work), "/work", "--chdir", "/work"]


def checksum(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def summarize(log):
    finished = []
    incomplete = None
    tools = {}
    errors = []
    tool_errors = []
    stop_reasons = []
    for raw in log.read_bytes().splitlines():
        try:
            event = json.loads(raw)
        except ValueError:
            continue
        kind = event.get("type")
        if kind == "message_update" and event.get("usage"):
            incomplete = event["usage"]
        elif kind == "message_end":
            message = event.get("message", {})
            if message.get("role") == "assistant":
                finished.append(message.get("usage") or {})
                incomplete = None
                stop_reasons.append(message.get("stopReason"))
                if message.get("stopReason") == "error":
                    errors.append(message.get("errorMessage", "provider error")[:220])
        elif kind == "tool_execution_start":
            tool = event.get("toolName", "unknown")
            tools[tool] = tools.get(tool, 0) + 1
        elif kind == "tool_execution_end" and event.get("isError"):
            tool_errors.append(event.get("toolName", "unknown"))
    return {"assistant_turns": len(finished), "tools": tools, "provider_errors": errors,
            "tool_errors": tool_errors, "stop_reasons": stop_reasons,
            "reported_usage": {key: sum(row.get(key, 0) for row in finished)
                               for key in ("input", "output", "cacheRead", "cacheWrite", "totalTokens")},
            "turns_without_usage": sum(not row for row in finished), "partial_turn_usage": incomplete}


def judge(candidate, root, case, support):
    results = {}
    for phase in ("verify", "accept", "regression"):
        argv = case.get(phase, [])
        if not argv:
            results[phase] = None
            continue
        command = []
        for arg in argv:
            if arg == "{python}":
                arg = PYTHON
            elif arg.startswith("{support}/"):
                name = "support/" + arg.removeprefix("{support}/")
                if name not in support:
                    raise ValueError(f"Undeclared support file: {name}")
                arg = "/judge/" + name.removeprefix("support/")
            command.append(arg)
        with staged(candidate) as work:
            mounts = ["--ro-bind", str(root / "support"), "/judge"] if support else []
            finished = subprocess.run(sandbox(work) + mounts + ["--", "/usr/bin/timeout", "--kill-after=2", "60", *command],
                                      stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=70)
        results[phase] = "passed" if finished.returncode == 0 else "timeout" if finished.returncode == 124 else "failed"
    return results


def experiment(args):
    profile = json.loads(args.profile.read_bytes())
    if checksum(args.weights) != profile["weight_sha256"]:
        raise ValueError("Model weights do not match the profile")
    manifest = args.manifest.read_bytes()
    suite = json.loads(manifest)
    case, = (row for row in suite["cases"] if row["id"] == args.case)
    root = args.manifest.resolve().parent
    original = snapshot(root / case["repo"])
    support = read_support(root, suite.get("support_files", []))
    prompt = TASK_PREFIX + case["task"]
    identity = {"evidence": "fresh_live_conventional_reference", "case": case["id"], "group": suite.get("group", "development"),
                "profile": profile, "snapshot_sha256": digest(original), "manifest_sha256": hashlib.sha256(manifest).hexdigest(),
                "judge_sha256": {name: hashlib.sha256(data).hexdigest() for name, data in support.items()},
                "seconds_limit": args.seconds, "pi_release": PI_RELEASE, "pi_archive_sha256": PI_ARCHIVE_SHA256,
                "pi_binary_sha256": checksum(args.pi), "server_binary_sha256": checksum(args.server),
                "runner_sha256": checksum(Path(__file__)), "prompt_sha256": hashlib.sha256(prompt.encode()).hexdigest()}
    args.state.mkdir(mode=0o700, parents=True)
    write_new(args.state / "inputs.private.json", identity)
    settings = args.state / "agent"
    settings.mkdir()
    model = {"id": profile["alias"], "reasoning": profile["reasoning"] == "on", "contextWindow": 16384,
             "maxTokens": 4096, "samplingParams": {"temperature": profile["temperature"], "seed": profile["seed"]},
             "compat": {"supportsDeveloperRole": False, "supportsReasoningEffort": False}}
    write_new(settings / "models.json", {"providers": {"local": {"baseUrl": "http://127.0.0.1:18084/v1",
                                                               "api": "openai-completions", "apiKey": "local", "models": [model]}}})
    log = args.state / "events.private.jsonl"
    transport = args.state / "server.private.log"
    with staged(original) as work, log.open("xb") as output, transport.open("xb") as errors:
        command = sandbox(work) + ["--ro-bind", str(args.pi.resolve().parent), "/pi",
                                    "--ro-bind", str(args.server.resolve().parent), "/llama",
                                    "--ro-bind", str(args.weights.resolve()), "/weights.gguf", "--bind", str(settings.resolve()), "/agent",
                                    "--", "/bin/bash", "-c", BOOT, "pi-reference", str(args.seconds), profile["alias"],
                                    profile["thinking"], profile["reasoning"], prompt]
        started = monotonic()
        try:
            exit_code = subprocess.run(command, stdout=output, stderr=errors, timeout=args.seconds + 105).returncode
        except subprocess.TimeoutExpired:
            exit_code = 124
        elapsed = monotonic() - started
        candidate = snapshot(work)
    archive = args.state / "candidate.private"
    archive.mkdir(mode=0o700)
    for name, (data, mode) in candidate.items():
        path = archive / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        path.chmod(mode)
    judge_started = monotonic()
    checks = judge(candidate, root, case, support)
    changed = sorted(path for path in original.keys() | candidate.keys() if original.get(path) != candidate.get(path))
    result = identity | {"agent_exit_code": exit_code, "agent_seconds": elapsed, "changed_files": changed,
                         "candidate_sha256": digest(candidate), "checks": checks, "usage": summarize(log),
                         "judge_seconds": monotonic() - judge_started,
                         "success": checks["accept"] == "passed" and checks["regression"] in (None, "passed")}
    write_new(args.state / "report.json", result)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for flag in ("manifest", "state", "profile", "pi", "server", "weights"):
        parser.add_argument(f"--{flag}", required=True, type=Path)
    parser.add_argument("--case", required=True)
    parser.add_argument("--seconds", default=900, type=int)
    options = parser.parse_args()
    if options.seconds < 1:
        parser.error("Agent runtime must be positive")
    print(json.dumps(experiment(options), indent=2))
