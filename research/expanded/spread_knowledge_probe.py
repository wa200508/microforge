"""Test plain Python repairs with and without offline library documentation."""

from pathlib import Path
# Keep historical direct-file entry points working alongside python -m.
if not __package__:
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))


import argparse
import ast
import hashlib
import json
from time import monotonic

from microforge.agent import Run, infer
from microforge.backend import LocalBackend
from microforge.bench import digest, runtime_fingerprint
from microforge.journal import RecordedBackend
from microforge.workspace import snapshot

from research.expanded.causal_cases import ROOT
from research.expanded.spread_repair_cases import feedback, initial_candidate
from research.expanded.spread_repair_check import check
from research.expanded.spread_repair_study import MANIFEST, MAX_SECONDS, MAX_TOKENS, diagnose, grade, load
from research.expanded.swarm_lendline import read, sha, write_new


VARIANT = "rounded_center"
EXTENDED_TOKENS = 4096
EXTENDED_SECONDS = 1080
REFERENCE = Path(__file__).resolve().parent / "references" / "python-statistics.md"
SYSTEM = (
    "Repair the supplied Spread module according to TASK.md. Return only the complete Python source for spread.py. "
    "Write the explanation requested for NOTE.md as the module docstring. The runner copies the docstring to NOTE.md. "
    "Use the Python standard library and preserve input validation and the one-shot iterable interface."
)
ARMS = ("plain_source", "offline_reference")


def has_reasoning_marker(text):
    return isinstance(text, str) and text.lstrip().partition("\n")[0].rstrip("\r") == "</think>"


def bind_source(text):
    if not isinstance(text, str) or len(text) > 15000:
        return {"state": "invalid_artifact", "success": False}, None
    if has_reasoning_marker(text):
        text = text.lstrip().partition("\n")[2]
    lines = text.strip().splitlines()
    if len(lines) >= 2 and lines[0] in ("```python", "```py", "```") and lines[-1] == "```":
        lines = lines[1:-1]
    code = "\n".join(lines) + "\n"
    try:
        note = ast.get_docstring(ast.parse(code))
    except (SyntaxError, ValueError):
        return {"state": "invalid_python", "success": False}, None
    if not note or not note.strip():
        return {"state": "missing_note", "success": False}, None
    return None, {"spread.py": code, "NOTE.md": note + "\n"}


def run_arm(backend, state, arm, message, seed, tokens, seconds):
    response = state / f"{arm}.response.private.json"
    journal = state / f"{arm}.inference.private.json"
    if response.exists():
        return read(response)
    if journal.exists():
        record = read(journal)
        return {"text": None, "event": record | {"status": "interrupted_before_candidate_persistence"}}
    recorded = RecordedBackend(backend, arm, lambda row: write_new(journal, row))
    history = Run()
    reply, event = infer(recorded, history, SYSTEM, message, tokens, seconds, seed, arm)
    safe_event = {key: value for key, value in event.items() if key != "detail"}
    data = {"text": reply.text if reply is not None else None, "event": safe_event}
    write_new(response, data)
    return data


def experiment(state, profile, backend, previous=None):
    original, support, commands = load()
    start = initial_candidate(original, VARIANT)
    prepared_at = monotonic()
    initial_checks, cases = diagnose(start, commands, isolate=True)
    prepare_seconds = monotonic() - prepared_at
    document = REFERENCE.read_text(encoding="utf-8")
    packet = {"files": {name: start[name][0].decode() for name in ("TASK.md", "spread.py", "NOTE.md")},
              "public_smoke": initial_checks["verify"], "public_counterexamples": cases}
    messages = {arm: json.dumps(packet | ({"offline_reference": document} if arm == "offline_reference" else {}),
                                sort_keys=True) for arm in ARMS}
    identity = {
        "variant": VARIANT, "profile": profile, "starting_snapshot_sha256": digest(start),
        "manifest_sha256": sha(MANIFEST.read_bytes()), "reference_sha256": sha(document.encode()),
        "judge_sha256": {name: sha(data) for name, data in support.items()},
        "runtime_sha256": runtime_fingerprint(), "runner_sha256": sha(Path(__file__).read_bytes()),
        "judge_bridge_sha256": sha(Path(check.__code__.co_filename).read_bytes()),
        "counterexample_source_sha256": sha(Path(feedback.__code__.co_filename).read_bytes()),
        "system_sha256": sha(SYSTEM.encode()),
        "prompt_sha256": {arm: sha(message.encode()) for arm, message in messages.items()},
        "tokens_per_call": MAX_TOKENS, "seconds_per_call": MAX_SECONDS,
    }
    if previous:
        report_path = previous / "report.json"
        prior = read(report_path)
        keys = ("variant", "profile", "starting_snapshot_sha256", "manifest_sha256", "reference_sha256",
                "judge_sha256", "system_sha256", "prompt_sha256", "tokens_per_call", "seconds_per_call")
        if any(prior[key] != identity[key] for key in keys):
            raise ValueError("The extension requires identical prompts, starting state, judge and profile")
        messages = {arm: message for arm, message in messages.items()
                    if prior["arms"][arm]["inference"].get("finish_reason") == "length"}
        if not messages:
            raise ValueError("No saved response reached the generated-token cap")
        identity.update(tokens_per_call=EXTENDED_TOKENS, seconds_per_call=EXTENDED_SECONDS,
                        extended_report_sha256=sha(report_path.read_bytes()))
    state.mkdir(parents=True, exist_ok=True, mode=0o700)
    marker = state / "inputs.private.json"
    if marker.exists() and read(marker) != identity:
        raise ValueError("Frozen plain-source experiment differs from this run")
    if not marker.exists():
        write_new(marker, identity)
    answers = {arm: run_arm(backend, state, arm, message, profile["seed"],
                            identity["tokens_per_call"], identity["seconds_per_call"])
               for arm, message in messages.items()}
    outcome = {}
    for arm, data in answers.items():
        rejected, candidate = bind_source(data["text"])
        outcome[arm] = (rejected or grade(start, candidate, commands, check_probes=True)) | {"inference": data["event"]}
    evidence = "fresh_generation_budget_extension" if previous else "fresh_live_knowledge_diagnostic"
    result = identity | {"evidence": evidence, "starting_checks": initial_checks,
                         "public_counterexamples": cases, "shared_prepare_seconds": prepare_seconds, "arms": outcome}
    write_new(state / "report.json", result)
    return result


def recheck(previous):
    report_path = previous / "report.json"
    report = read(report_path)
    original, support, commands = load()
    start = initial_candidate(original, VARIANT)
    if (report["starting_snapshot_sha256"] != digest(start)
            or report["manifest_sha256"] != sha(MANIFEST.read_bytes())
            or report["judge_sha256"] != {name: sha(data) for name, data in support.items()}):
        raise ValueError("Saved plain-source run has a different fixture or judge")
    outcome = {}
    for arm in ARMS:
        response = previous / f"{arm}.response.private.json"
        text = read(response)["text"] if response.is_file() else None
        rejected, candidate = bind_source(text)
        outcome[arm] = (rejected or grade(start, candidate, commands, check_probes=True)) | {
            "transport_marker_removed": has_reasoning_marker(text),
            "original_state": report["arms"][arm]["state"],
            "original_success": report["arms"][arm]["success"],
        }
    return {"evidence": "saved_plain_source_recheck", "model": report["profile"]["model"],
            "original_report_sha256": sha(report_path.read_bytes()), "new_inference_calls": 0,
            "binder_source_sha256": sha(Path(__file__).read_bytes()), "arms": outcome}


def controls(isolate):
    original, _, commands = load()
    files = snapshot(ROOT / "references" / "spread-stability")
    note = files["NOTE.md"][0].decode()
    source = repr(note) + "\n" + files["spread.py"][0].decode()
    rejected, artifacts = bind_source("</think>\n\n```python\n" + source + "\n```")
    if rejected or bind_source("def example(): pass")[0]["state"] != "missing_note":
        raise ValueError("Plain source binder did not enforce the NOTE artifact")
    candidate = original | {name: (value.encode(), files[name][1]) for name, value in artifacts.items()}
    checks = check(candidate, commands, isolate=isolate)
    if any(result != "passed" for result in checks.values()):
        raise ValueError(f"Plain source control failed ({checks})")
    return {"evidence": "authored_plain_source_control", "isolated": isolate, "checks": checks}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check-controls", action="store_true")
    parser.add_argument("--isolate", action="store_true")
    parser.add_argument("--previous", type=Path, help="Rebind a saved plain-source response without inference")
    parser.add_argument("--extend-from", type=Path, help="Rerun length-limited responses with a larger budget")
    for name in ("state", "profile", "weights"):
        parser.add_argument(f"--{name}", type=Path)
    args = parser.parse_args()
    if args.check_controls and not any((args.state, args.profile, args.weights, args.previous, args.extend_from)):
        result = controls(args.isolate)
    elif args.previous and not any((args.check_controls, args.state, args.profile, args.weights, args.isolate, args.extend_from)):
        result = recheck(args.previous)
    elif not (args.check_controls or args.isolate or args.previous) and all((args.state, args.profile, args.weights)):
        profile = read(args.profile)
        with args.weights.open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != profile["weight_sha256"]:
                parser.error("Weights differ from the declared digest")
        backend = LocalBackend(profile["endpoint"], profile["model"], profile["api"], profile["temperature"])
        result = experiment(args.state, profile, backend, args.extend_from)
    else:
        parser.error("Supply either an authored control or a live state, profile and weights")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
