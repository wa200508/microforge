"""Compare source review with revision after quantitative counterexamples."""

import argparse
import ast
import hashlib
import json
from pathlib import Path
from time import monotonic

from microforge.backend import LocalBackend
from microforge.bench import command_args, digest, read_support, runtime_fingerprint
from microforge.kernel import Agent, Kernel
from microforge.workspace import snapshot

from causal_cases import ROOT
from causal_collaboration import account
from spread_repair_cases import VARIANTS, feedback, initial_candidate
from spread_repair_check import check
from swarm_lendline import object_schema, read, sha, write_new


MANIFEST = ROOT / "spread-stability.json"
MAX_TOKENS = 2048
MAX_SECONDS = 690
ARMS = ("source_review", "counterexample_review")
ARTIFACTS = ("spread.py", "NOTE.md")
OBJECTIVE = ("Revise the supplied Spread implementation to satisfy TASK.md. Return the complete replacement "
             "contents for spread.py and NOTE.md as JSON strings. Preserve the public API and input validation, "
             "use the Python standard library, and account for the full specified input domain. "
             "Use any supplied counterexamples as evidence about the starting candidate.")


def load():
    manifest = read(MANIFEST)
    case, = manifest["cases"]
    original = snapshot(ROOT / case["repo"])
    support = read_support(ROOT, manifest["support_files"])
    commands = {phase: command_args(case[phase], ROOT, support) for phase in ("verify", "accept", "regression")}
    return original, support, commands


def diagnose(start, commands, isolate):
    initial_checks = check(start, commands, isolate=isolate)
    if initial_checks != {"verify": "passed", "accept": "failed", "regression": "passed"}:
        raise ValueError(f"Unexpected starting behavior {initial_checks}")
    failures = feedback(start, isolate=isolate)
    if not failures:
        raise ValueError("Public probes must find at least one quantitative failure")
    return initial_checks, failures[:2]


def request(kernel, arm, packet, seed):
    schema = object_schema({name: {"type": "string"} for name in ARTIFACTS})
    if arm not in kernel.results():
        kernel.add(Agent(arm, "software repair reviewer", OBJECTIVE, packet, max_tokens=MAX_TOKENS,
                         max_seconds=MAX_SECONDS, output_schema=schema))
    if kernel.results()[arm]["state"] == "pending":
        kernel.dispatch(tokens=MAX_TOKENS, seconds=MAX_SECONDS, seed=seed, identity=arm)
    result = kernel.results()[arm]
    return result["output"] if result["state"] == "completed" else None


def grade(start, answer, commands):
    if (not isinstance(answer, dict) or set(answer) != set(ARTIFACTS)
            or any(type(text) is not str or not text.strip() or len(text) > 15000 for text in answer.values())):
        return {"state": "invalid_artifact", "success": False}
    try:
        ast.parse(answer["spread.py"])
        artifacts = {name: (text.encode(), start[name][1]) for name, text in answer.items()}
    except (SyntaxError, ValueError):
        return {"state": "invalid_python", "success": False}
    candidate = start | artifacts
    started = monotonic()
    checks = check(candidate, commands, isolate=True)
    return {"state": "judged", "candidate_sha256": digest(candidate), "checks": checks,
            "success": all(value == "passed" for value in checks.values()),
            "verification_seconds": monotonic() - started}


def study(variant, state, profile, backend):
    original, support, commands = load()
    start = initial_candidate(original, variant)
    started = monotonic()
    initial_checks, observed = diagnose(start, commands, isolate=True)
    observation_seconds = monotonic() - started
    identity = {
        "variant": variant, "profile": profile, "starting_snapshot_sha256": digest(start),
        "fixture_sha256": digest(original), "manifest_sha256": sha(MANIFEST.read_bytes()),
        "judge_sha256": {name: sha(data) for name, data in support.items()},
        "runner_sha256": sha(Path(__file__).read_bytes()),
        "counterexample_source_sha256": sha(Path(feedback.__code__.co_filename).read_bytes()),
        "judge_bridge_sha256": sha(Path(check.__code__.co_filename).read_bytes()),
        "runtime_sha256": runtime_fingerprint(), "tokens_per_call": MAX_TOKENS, "seconds_per_call": MAX_SECONDS,
        "counterexample_sha256": sha(json.dumps(observed, sort_keys=True).encode()),
    }
    state.mkdir(parents=True, exist_ok=True, mode=0o700)
    marker = state / "inputs.private.json"
    if marker.exists() and read(marker) != identity:
        raise ValueError("Frozen repair study differs from this run")
    if not marker.exists():
        write_new(marker, identity)
    kernel = Kernel(state / "findings.sqlite", backend, journal_dispatch=True, max_context_chars=16000)
    for arm, attempt in kernel.results().items():
        if attempt["state"] == "running":
            kernel.transition(arm, "cancel")
    shared = {"files": {name: start[name][0].decode() for name in ("TASK.md", *ARTIFACTS)},
              "public_smoke": initial_checks["verify"]}
    answers = {}
    for arm in ARMS:
        packet = shared | {"public_counterexamples": observed if arm == "counterexample_review" else []}
        answers[arm] = request(kernel, arm, packet, profile["seed"])
    events = kernel.dispatch_history()
    arms = {arm: grade(start, answer, commands) | {
        "resources": account([event for event in events if event["id"] == arm], True)
    } for arm, answer in answers.items()}
    result = identity | {"evidence": "fresh_live_repair_of_authored_candidates", "starting_checks": initial_checks,
                         "public_counterexamples": observed, "shared_prepare_seconds": observation_seconds,
                         "arms": arms}
    write_new(state / "report.json", result)
    return result


def controls(isolate):
    original, _, commands = load()
    outcomes = {}
    for variant in VARIANTS:
        start = initial_candidate(original, variant)
        baseline, observed = diagnose(start, commands, isolate)
        outcomes[variant] = {"checks": baseline, "public_counterexamples": observed}
    reference = original | snapshot(ROOT / "references" / "spread-stability")
    positive = check(reference, commands, isolate=isolate)
    if any(status != "passed" for status in positive.values()):
        raise ValueError(f"Authored reference must pass ({positive})")
    return {"evidence": "authored_controls", "isolated": isolate, "reference": positive, "variants": outcomes}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--variant", choices=VARIANTS)
    parser.add_argument("--check-controls", action="store_true")
    parser.add_argument("--isolate", action="store_true", help="Run authored controls through the live sandbox")
    for name in ("state", "profile", "weights"):
        parser.add_argument(f"--{name}", type=Path)
    args = parser.parse_args()
    if args.check_controls:
        if any((args.variant, args.state, args.profile, args.weights)):
            parser.error("Use --check-controls without live inputs")
        result = controls(args.isolate)
    else:
        if not all((args.variant, args.state, args.profile, args.weights)) or args.isolate:
            parser.error("Use a variant, state, profile and weights for isolated live repair")
        profile = read(args.profile)
        with args.weights.open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != profile["weight_sha256"]:
                parser.error("Weights differ from the declared digest")
        backend = LocalBackend(profile["endpoint"], profile["model"], profile["api"], profile["temperature"])
        result = study(args.variant, args.state, profile, backend)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
