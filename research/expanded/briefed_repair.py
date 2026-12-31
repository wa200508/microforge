"""Test whether deterministic source orientation improves ordinary shell-based repair."""

from pathlib import Path
# Keep historical direct-file entry points working alongside python -m.
if not __package__:
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))


import argparse
from dataclasses import asdict, replace
import json

from microforge.bench import digest, read_support
from microforge.retrieval import section_context
from microforge.workspace import snapshot

from research.expanded.counterexample_relay import (
    DRAFT, DRAFT_LIMIT, PROBE, SYSTEM, ShellBackend, assessed, phase, summarize_phase,
)
from research.expanded.permissive_reference import checksum
from research.expanded.swarm_lendline import read, sha, write_new


def experiment(manifest, state, backend, profile, seed, chars, limits=DRAFT_LIMIT):
    raw = manifest.read_bytes()
    suite = json.loads(raw)
    case, = suite["cases"]
    state = state / case["id"]
    root = manifest.parent
    original = snapshot(root / case["repo"])
    support = read_support(root, suite.get("support_files", []))
    source = {path: value for path, value in original.items() if path.startswith("src/")} or {
        path: value for path, value in original.items() if path.endswith(".py") and path != "smoke.py"}
    evidence = section_context(source, case["task"], chars) if chars else ""
    identity = {
        "evidence": "fresh_cpu_architecture_validation", "case": case["id"], "profile": profile, "seed": seed,
        "briefing_chars": chars, "briefing_sha256": sha(evidence.encode()), "snapshot_sha256": digest(original),
        "manifest_sha256": sha(raw), "judge_sha256": {key: sha(value) for key, value in support.items()},
        "runner_sha256": checksum(Path(__file__)),
        "paired_harness_sha256": checksum(Path(phase.__code__.co_filename)),
        "limits": asdict(limits),
    }
    state.mkdir(parents=True, exist_ok=True)
    marker = state / "briefing-inputs.json"
    if marker.exists() and read(marker) != identity:
        raise ValueError("Briefing inputs changed")
    write_new(marker, identity)
    messages = [
        {"role": "system", "content": SYSTEM},
        {"role": "user", "content": case["task"]},
    ]
    if evidence:
        messages.append({"role": "user", "content":
                         "These excerpts come from the starting snapshot. You can read the full files." + evidence})
    messages.append({"role": "user", "content": DRAFT})
    run, candidate = phase(state / "draft", original, backend, messages, seed, limits)
    candidate.pop(PROBE, None)
    candidate.update({name: value for name, value in original.items() if name in {"REQUIREMENTS.md", "smoke.py"}})
    result = identity | {"draft": summarize_phase(run) | assessed(candidate, original, root, case, support)}
    write_new(state / "result.json", result)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for flag in ("state", "profile", "weights"):
        parser.add_argument(f"--{flag}", type=Path, required=True)
    parser.add_argument("--seed", type=int, default=29)
    parser.add_argument("--chars", type=int, default=6000)
    parser.add_argument("--max-calls", type=int, default=DRAFT_LIMIT.calls)
    parser.add_argument("--seconds", type=int, default=DRAFT_LIMIT.seconds)
    parser.add_argument("manifests", type=Path, nargs="+")
    args = parser.parse_args()
    if not 0 <= args.chars <= 16000 or min(args.max_calls, args.seconds) < 1:
        parser.error("Choose 0–16,000 briefing characters and positive call and time limits")
    limits = replace(DRAFT_LIMIT, calls=args.max_calls, seconds=args.seconds)
    profile = read(args.profile)
    if checksum(args.weights) != profile["weight_sha256"]:
        raise ValueError("Weights differ from the frozen profile")
    backend = ShellBackend(profile["endpoint"], profile["model"], "openai", profile["temperature"])
    results = {}
    for manifest in args.manifests:
        result = experiment(manifest.resolve(), args.state, backend, profile, args.seed, args.chars, limits)
        results[result["case"]] = result
        write_new(args.state / "summary.json", results)
        print(json.dumps({result["case"]: result["draft"]["success"]}), flush=True)


if __name__ == "__main__":
    main()
