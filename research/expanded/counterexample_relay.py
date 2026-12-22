"""Compare self-review with independent executable challenges on live repairs."""

import argparse
from dataclasses import asdict, dataclass
import json
import os
from pathlib import Path
import subprocess
from time import monotonic
from urllib.request import Request

from microforge.backend import LocalBackend, Reply
from microforge.bench import digest, read_support, runtime_fingerprint, total_known
from microforge.journal import RecordedBackend
from microforge.workspace import check_command, snapshot, staged

from permissive_reference import checksum, judge, sandbox
from swarm_lendline import read, sha, write_new


SHELL = {"type": "function", "function": {
    "name": "bash", "description": "Run bash in the isolated candidate repository. Inspect, edit, or test files.",
    "parameters": {"type": "object", "properties": {"command": {"type": "string"}},
                   "required": ["command"], "additionalProperties": False},
}}
SYSTEM = ("You are working on a local software repository. Use the bash tool to read files, edit with heredocs or "
          "normal shell commands, and run Python tests. Work in /work. Read REQUIREMENTS.md first. Keep the "
          "provided requirements and public smoke test unchanged. Leave working code in the repository.")
DRAFT = "Implement the task in the working tree and run the public check."
REVIEW = ("Test the current candidate against a requirement. Look for differences that public smoke tests miss. "
          "Use a new concrete scenario and run it. If it demonstrates a defect, save one standalone Python "
          "assertion test as relay_probe.py in the repository root. Build test state in temporary directories. "
          "An assertion failure must show observed versus expected behavior. Do not change the application. "
          "If no defect is reproduced, leave no probe.")
REVISE = ("Finish the requested implementation starting with the current candidate. Inspect any supplied "
          "counterexample and fix its cause. Verify the counterexample and rerun the public check.")
PROBE = "relay_probe.py"


@dataclass(frozen=True)
class Limits:
    tokens: int
    seconds: int
    calls: int


DRAFT_LIMIT = Limits(8192, 1900, 10)
REVIEW_LIMIT = Limits(3000, 760, 6)
REVISE_LIMIT = Limits(6400, 1500, 9)


@dataclass(frozen=True)
class ToolReply(Reply):
    calls: tuple[dict, ...] = ()


class ShellBackend(LocalBackend):
    def complete(self, messages, limit, timeout, seed):
        body = {"model": self.model, "messages": messages, "tools": [SHELL], "tool_choice": "auto",
                "max_tokens": limit, "seed": seed, "temperature": self.temperature, "stream": False}
        request = Request(self.endpoint + "/chat/completions", json.dumps(body).encode(),
                          {"Content-Type": "application/json"})
        with self.opener.open(request, timeout=timeout) as response:
            payload = response.read(4_000_001)
        if len(payload) > 4_000_000:
            raise ValueError("Tool reply exceeds size limit")
        data = json.loads(payload)
        choice = data["choices"][0]
        message = choice["message"]
        usage = data.get("usage") or {}
        timings = data.get("timings") or {}
        milliseconds = timings.get("prompt_ms")
        return ToolReply(message.get("content") or "", usage.get("prompt_tokens"), usage.get("completion_tokens"),
                         timings.get("prompt_n"), milliseconds / 1000 if milliseconds is not None else None,
                         choice.get("finish_reason"), tuple(message.get("tool_calls") or ()))


def command(work, code, seconds):
    limit = min(25, seconds)
    argv = [*sandbox(work), "--", "/usr/bin/timeout", "--kill-after=1",
            str(limit), "/bin/bash", "-c", "ulimit -f 4096; " + code]
    return check_command(work, argv, limit + 2, output_bytes=5000)


def validated_commands(calls):
    commands = {}
    try:
        for call in calls:
            identity, fn = call["id"], call["function"]
            arguments = json.loads(fn["arguments"])
            code = arguments["command"]
            if (fn["name"] != "bash" or not isinstance(code, str) or not 1 <= len(code) <= 32000
                    or not isinstance(identity, str) or not identity or identity in commands):
                return None
            commands[identity] = code
    except (KeyError, TypeError, ValueError):
        return None
    return commands


def durable_record(path, row):
    with path.open("a", encoding="utf-8") as stream:
        stream.write(json.dumps(row) + "\n")
        stream.flush()
        os.fsync(stream.fileno())


def populate(folder, files):
    folder.mkdir()
    for name, (data, mode) in files.items():
        destination = folder / name
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(data)
        destination.chmod(mode)


def phase(directory, files, backend, messages, seed, limits):
    directory.mkdir(parents=True, exist_ok=True)
    final = directory / "finished.private.json"
    if final.exists():
        result = read(final)
        return result, snapshot(directory / result["invocation"] / "work")
    folder = directory / f"invocation-{len(list(directory.glob('invocation-*'))):03d}"
    folder.mkdir()
    work = folder / "work"
    populate(work, files)
    journal = folder / "inference.private.jsonl"
    tracked = RecordedBackend(backend, directory.name, lambda row: durable_record(journal, row))
    started = monotonic()
    remaining = limits.tokens
    actions = []
    interrupted = False
    for call_index in range(limits.calls):
        seconds = limits.seconds - (monotonic() - started)
        if remaining <= 0 or seconds <= 2:
            break
        limit = remaining
        try:
            reply = tracked.complete(messages, limit, seconds, seed + call_index)
        except (OSError, ValueError, KeyError, IndexError, TypeError):
            interrupted = True
            break
        write_new(folder / f"reply-{call_index + 1:03d}.private.json", asdict(reply))
        remaining -= reply.output_tokens if reply.output_tokens is not None else limit
        commands = validated_commands(reply.calls)
        if commands is None or (not commands and reply.finish_reason == "length"):
            actions.append({"status": "incomplete_tool_call" if reply.finish_reason == "length" else "invalid_tool_call"})
            messages = [*messages, {"role": "user", "content":
                "The last reply was incomplete or invalid. It made no changes. Use a smaller complete bash call."}]
            continue
        if not reply.calls:
            messages = [*messages, {"role": "assistant", "content": reply.text}]
            break
        messages = [*messages, {"role": "assistant", "content": reply.text, "tool_calls": list(reply.calls)}]
        for identity, code in commands.items():
            left = limits.seconds - (monotonic() - started)
            outcome = asdict(command(work, code, left - 1)) if left > 2 else {"status": "deadline"}
            actions.append({"status": outcome["status"], "returncode": outcome.get("returncode")})
            messages.append({"role": "tool", "tool_call_id": identity,
                             "content": json.dumps(outcome, ensure_ascii=False)})
        write_new(folder / "transcript.private.json", messages)
    write_new(folder / "transcript.private.json", messages)
    evidence = [json.loads(line) for line in journal.read_text().splitlines()] if journal.exists() else []
    result = {"invocation": folder.name, "state": "backend_error" if interrupted else "finished",
              "seconds": monotonic() - started, "journal": evidence, "shell_calls": actions,
              "transcript": messages}
    write_new(final, result)
    return result, snapshot(work)


def probe_result(files, script):
    with staged(files | {PROBE: script}) as work:
        return asdict(command(work, f"python3 {PROBE}", 25))


def challenge(candidate, reviewed):
    script = reviewed.get(PROBE)
    if script is None or len(script[0]) > 32000:
        return None, None
    outcome = probe_result(candidate, script)
    if outcome["returncode"] != 1 or "AssertionError" not in outcome["output"]:
        return None, outcome
    return script, outcome


def summarize_phase(row):
    events = row["journal"]
    attempts = [event for event in events if event["state"] == "started"]
    returned = [event for event in events if event["state"] == "returned"]
    return {"state": row["state"], "seconds": row["seconds"], "calls": len(attempts),
            "shell_calls": sum("returncode" in action for action in row["shell_calls"]), "returned": len(returned),
            "invalid_tool_turns": sum(action["status"] in ("incomplete_tool_call", "invalid_tool_call")
                                      for action in row["shell_calls"]),
            "tokens": {key: total_known(event.get(key) for event in returned) if len(returned) == len(attempts) else None
                       for key in ("input_tokens", "output_tokens", "processed_input_tokens")},
            "boundaries": [event["completion_boundary"] for event in returned]}


def assessed(files, original, root, case, support):
    changed = sorted(path for path in files.keys() | original.keys() if files.get(path) != original.get(path))
    checks = judge(files, root, case, support)
    return {"candidate_sha256": digest(files), "changed_files": changed, "checks": checks,
            "success": bool(changed) and checks["accept"] == "passed" and checks["regression"] in (None, "passed")}


def trial(args, profile, backend, manifest):
    source = manifest.read_bytes()
    suite = json.loads(source)
    case, = suite["cases"]
    root = manifest.parent
    original = snapshot(root / case["repo"])
    support = read_support(root, suite.get("support_files", []))
    args_seed = args.seed
    state = args.state / f"{case['id']}-{args_seed}"
    state.mkdir(exist_ok=True)
    inputs = {
        "evidence": "fresh_cpu_development", "case": case["id"], "seed": args_seed, "profile": profile,
        "source_revision": subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip(),
        "snapshot_sha256": digest(original), "manifest_sha256": sha(source),
        "support_sha256": {key: sha(value) for key, value in support.items()},
        "study_sha256": checksum(Path(__file__)), "runtime_sha256": runtime_fingerprint(),
        "limits": {key: asdict(value) for key, value in
                   (("draft", DRAFT_LIMIT), ("review", REVIEW_LIMIT), ("revise", REVISE_LIMIT))},
    }
    identity = state / "inputs.json"
    if identity.exists() and read(identity) != inputs:
        raise ValueError("Trial inputs changed")
    write_new(identity, inputs)
    result_path = state / "result.json"
    if result_path.exists():
        return read(result_path)

    base = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": case["task"]}]
    draft, candidate = phase(state / "draft", original, backend, [*base, {"role": "user", "content": DRAFT}],
                             args_seed, DRAFT_LIMIT)
    candidate.pop(PROBE, None)
    protected = {name: value for name, value in original.items() if name in {"REQUIREMENTS.md", "smoke.py"}}
    candidate.update(protected)
    arms = {}
    for mode in (("self", "peer") if args_seed % 2 else ("peer", "self")):
        print(f"{case['id']} {mode} review", flush=True)
        history = draft["transcript"] if mode == "self" else base
        reviewed, review_files = phase(state / mode / "review", candidate, backend,
                                       [*history, {"role": "user", "content": REVIEW}], args_seed + 100, REVIEW_LIMIT)
        script, observed = challenge(candidate, review_files)
        packet = REVISE
        revision_input = candidate.copy()
        if script is not None:
            revision_input[PROBE] = script
            packet += "\nThe isolated review reproduced this failure from relay_probe.py:\n" + observed["output"]
        else:
            packet += "\nThe review produced no admitted counterexample."
        print(f"{case['id']} {mode} revise, probe admitted={script is not None}", flush=True)
        revised, repaired = phase(state / mode / "revise", revision_input, backend,
                                  [*draft["transcript"], {"role": "user", "content": packet}],
                                  args_seed + 200, REVISE_LIMIT)
        repaired.pop(PROBE, None)
        repaired.update(protected)
        rerun = probe_result(repaired, script) if script is not None else None
        arms[mode] = {
            "review": summarize_phase(reviewed), "revision": summarize_phase(revised),
            "probe_admitted": script is not None, "probe_status": observed["status"] if observed else None,
            "same_probe_passes_revision": rerun["status"] == "passed" if rerun else None,
            "probe_sha256": sha(script[0]) if script is not None else None,
            **assessed(repaired, original, root, case, support),
        }
    result = inputs | {"draft": summarize_phase(draft) | assessed(candidate, original, root, case, support),
                       "arms": arms}
    write_new(result_path, result)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("state", "profile", "weights"):
        parser.add_argument(f"--{key}", type=Path, required=True)
    parser.add_argument("--seed", type=int, default=29)
    parser.add_argument("manifests", type=Path, nargs="+")
    args = parser.parse_args()
    profile = read(args.profile)
    if checksum(args.weights) != profile["weight_sha256"]:
        raise ValueError("Weights differ from the frozen profile")
    backend = ShellBackend(profile["endpoint"], profile["model"], "openai", profile["temperature"])
    args.state.mkdir(parents=True, exist_ok=True, mode=0o700)
    results = {}
    for manifest in args.manifests:
        result = trial(args, profile, backend, manifest.resolve())
        results[result["case"]] = result
        write_new(args.state / "summary.json", results)
        print(json.dumps({result["case"]: {name: arm["success"] for name, arm in result["arms"].items()}}), flush=True)


if __name__ == "__main__":
    main()
