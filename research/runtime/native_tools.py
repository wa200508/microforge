"""Resumable native-tool episodes and executable evidence handoffs.

Callers inject a command runner. Choosing Docker for one campaign does not
change another experiment's sandbox or install process-global hooks.
"""
from dataclasses import asdict, dataclass
import json
import os
from time import monotonic

from microforge.backend import Reply
from microforge.journal import RecordedBackend
from microforge.workspace import check_command, snapshot, staged
from .isolation import sandbox
from .jsonio import read, write_new

PROBE = "relay_probe.py"


@dataclass(frozen=True)
class Limits:
    tokens: int
    seconds: int
    calls: int


@dataclass(frozen=True)
class ToolReply(Reply):
    calls: tuple[dict, ...] = ()


def command(work, code, seconds, *, sandbox_factory=None):
    if sandbox_factory is None:
        sandbox_factory = sandbox
    limit = min(25, seconds)
    argv = [*sandbox_factory(work), "--", "/usr/bin/timeout", "--kill-after=1",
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


def phase(directory, files, backend, messages, seed, limits, *, command_runner=None):
    if command_runner is None:
        command_runner = command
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
            outcome = asdict(command_runner(work, code, left - 1)) if left > 2 else {"status": "deadline"}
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


def probe_result(files, script, *, command_runner=None):
    if command_runner is None:
        command_runner = command
    with staged(files | {PROBE: script}) as work:
        return asdict(command_runner(work, f"python3 {PROBE}", 25))


def challenge(candidate, reviewed, *, command_runner=None):
    script = reviewed.get(PROBE)
    if script is None or len(script[0]) > 32000:
        return None, None
    outcome = probe_result(candidate, script, command_runner=command_runner)
    if outcome["returncode"] != 1 or "AssertionError" not in outcome["output"]:
        return None, outcome
    return script, outcome
