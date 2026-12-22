"""Test whether deterministic source orientation improves ordinary shell-based repair."""

import argparse
import json
from pathlib import Path

from microforge.bench import digest, read_support
from microforge.retrieval import section_context
from microforge.workspace import snapshot

from counterexample_relay import (
    DRAFT, DRAFT_LIMIT, PROBE, SYSTEM, ShellBackend, assessed, phase, summarize_phase,
)
from permissive_reference import checksum
from swarm_lendline import read, sha, write_new


def experiment(manifest, state, backend, profile, seed, chars):
    raw = manifest.read_bytes()
    suite = json.loads(raw)
    case, = suite["cases"]
    state = state / case["id"]
    root = manifest.parent
    original = snapshot(root / case["repo"])
    support = read_support(root, suite.get("support_files", []))
    source = {path: value for path, value in original.items() if path.startswith("src/")} or {
        path: value for path, value in original.items() if path.endswith(".py") and path != "smoke.py"}
    evidence = section_context(source, case["task"], chars)
    identity = {
        "evidence": "fresh_cpu_architecture_validation", "case": case["id"], "profile": profile, "seed": seed,
        "briefing_chars": chars, "briefing_sha256": sha(evidence.encode()), "snapshot_sha256": digest(original),
        "manifest_sha256": sha(raw), "judge_sha256": {key: sha(value) for key, value in support.items()},
        "runner_sha256": checksum(Path(__file__)),
        "paired_harness_sha256": checksum(Path(phase.__code__.co_filename)),
    }
    state.mkdir(parents=True, exist_ok=True)
    marker = state / "briefing-inputs.json"
    if marker.exists() and read(marker) != identity:
        raise ValueError("Briefing inputs changed")
    write_new(marker, identity)
    messages = [
        {"role": "system", "content": SYSTEM},
        {"role": "user", "content": case["task"]},
        {"role": "user", "content": "These excerpts come from the starting snapshot. You can read the full files."
         + evidence},
        {"role": "user", "content": DRAFT},
    ]
    run, candidate = phase(state / "briefed-draft", original, backend, messages, seed, DRAFT_LIMIT)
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
    parser.add_argument("manifests", type=Path, nargs="+")
    args = parser.parse_args()
    if not 0 < args.chars <= 16000:
        parser.error("Choose a positive source context allowance up to 16,000 characters")
    profile = read(args.profile)
    if checksum(args.weights) != profile["weight_sha256"]:
        raise ValueError("Weights differ from the frozen profile")
    backend = ShellBackend(profile["endpoint"], profile["model"], "openai", profile["temperature"])
    results = {}
    for manifest in args.manifests:
        result = experiment(manifest.resolve(), args.state, backend, profile, args.seed, args.chars)
        results[result["case"]] = result
        write_new(args.state / "summary.json", results)
        print(json.dumps({result["case"]: result["draft"]["success"]}), flush=True)


if __name__ == "__main__":
    main()
