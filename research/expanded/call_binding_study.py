"""Compare expression and typed call bindings with public-test-guided enumeration."""

from pathlib import Path
# Keep historical direct-file entry points working alongside python -m.
if not __package__:
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))


import argparse
import hashlib
import json
from time import monotonic

from microforge.backend import LocalBackend
from microforge.bench import digest, runtime_fingerprint
from microforge.kernel import Agent, Kernel
from microforge.workspace import verify

from research.expanded.call_binding import Bindings
from research.expanded.call_binding_cases import AUTHORED_CHOICES, NAMES, load
from research.expanded.causal_collaboration import account, choices
from research.expanded.swarm_lendline import object_schema, read, sha, write_new


MAX_TOKENS = 1024
MAX_SECONDS = 420
ARMS = ("expressions", "typed_calls")
OBJECTIVES = {
    "expressions": "For each declared slot, return one Python call expression string. Choose a named routine "
                   "from the catalog and use only positional local names from the allowed positions. "
                   "The runtime will add imports and replace the target expression.",
    "typed_calls": "For each declared slot, choose a named routine and its positional arguments. "
                   "Return an object with call and arguments. The runtime will add imports and replace the target expression.",
}


def schema(case, arm):
    if arm == "expressions":
        return object_schema({site: {"type": "string"} for site in case.bindings.sites})
    fields = {}
    for key, site in case.bindings.sites.items():
        allowed = dict.fromkeys(value for position in site.arguments for value in position)
        fields[key] = object_schema({"call": choices(routine.name for routine in site.routines),
                                     "arguments": {"type": "array", "items": choices(allowed),
                                                   "maxItems": len(site.arguments)}})
    return object_schema(fields)


def request(kernel, case, arm, seed):
    if arm not in kernel.results():
        kernel.add(Agent(arm, "library call reviewer", OBJECTIVES[arm], case.packet, max_tokens=MAX_TOKENS,
                         max_seconds=MAX_SECONDS, output_schema=schema(case, arm)))
    if kernel.results()[arm]["state"] == "pending":
        kernel.dispatch(tokens=MAX_TOKENS, seconds=MAX_SECONDS, seed=seed, identity=arm)
    result = kernel.results()[arm]
    return result["output"] if result["state"] == "completed" else None


def grade(case, candidate, plan, *, known_public=None):
    started = monotonic()
    public = case.review_public(candidate) if known_public is None else known_public
    checks = {"public": public}
    for phase in ("accept", "regression"):
        checks[phase] = verify(candidate, case.commands[phase], 25).status
    return {"state": "judged", "bindings": plan, "candidate_sha256": digest(candidate), "checks": checks,
            "success": all(status == "passed" for status in checks.values()), "verification_seconds": monotonic() - started}


def evaluate(case, arm, answer):
    started = monotonic()
    try:
        plan = case.bindings.decode_expressions(answer) if arm == "expressions" else answer
        candidate = case.bindings.apply(case.files, plan)
    except (SyntaxError, ValueError, TypeError, RecursionError):
        return {"state": "invalid_binding", "success": False}
    binding_seconds = monotonic() - started
    return grade(case, candidate, plan) | {"binding_seconds": binding_seconds}


def enumerate_public(case):
    started = monotonic()
    tried = 0
    candidate = None
    for plan in case.bindings.plans():
        tried += 1
        proposal = case.bindings.apply(case.files, plan)
        if case.review_public(proposal) == "passed":
            candidate = proposal
            break
    public_seconds = monotonic() - started
    result = (grade(case, candidate, plan, known_public="passed") if candidate else
              {"state": "no_public_pass", "success": False})
    return result | {"evidence": "deterministic_public_search", "inference_calls": 0,
                     "candidates_tested": tried, "public_search_seconds": public_seconds}


def controls():
    results = {}
    for name in NAMES:
        case = load(name)
        initial = grade(case, case.files, None)
        authored = evaluate(case, "typed_calls", AUTHORED_CHOICES[name])
        if initial["checks"] != {"public": "failed", "accept": "failed", "regression": "passed"}:
            raise ValueError(f"Unexpected starting checks for {name}: {initial['checks']}")
        if not authored["success"]:
            raise ValueError(f"Authored choices did not pass for {name}")
        # Exercise snapshot validation and the same call registry used by both encodings.
        try:
            case.bindings.apply(case.files | {"changed.txt": (b"changed", 0o644)}, AUTHORED_CHOICES[name])
        except ValueError:
            stale_rejected = True
        else:
            raise ValueError("A stale binding target compiled")
        bad = {key: "unlisted.call()" for key in case.bindings.sites}
        if evaluate(case, "expressions", bad)["state"] != "invalid_binding":
            raise ValueError("An unlisted call compiled")
        results[name] = {"starting": initial["checks"], "authored": authored, "stale_snapshot_rejected": stale_rejected,
                         "deterministic_public_search": enumerate_public(case)}
    return {"evidence": "authored_and_deterministic_controls", "cases": results}


def study(name, state, profile, backend):
    case = load(name)
    source = (Path(__file__), Path(Bindings.apply.__code__.co_filename), Path(load.__code__.co_filename))
    identity = {"case": name, "profile": profile, "snapshot_sha256": digest(case.files),
                "packet_sha256": sha(json.dumps(case.packet).encode()), "runtime_sha256": runtime_fingerprint(),
                "source_sha256": {path.name: sha(path.read_bytes()) for path in source},
                "manifest_sha256": case.manifest_sha256, "judge_sha256": case.judge_sha256,
                "public_evidence_sha256": case.public_evidence_sha256,
                "tokens_per_call": MAX_TOKENS, "seconds_per_call": MAX_SECONDS}
    state.mkdir(parents=True, exist_ok=True, mode=0o700)
    marker = state / "inputs.private.json"
    if marker.exists() and read(marker) != identity:
        raise ValueError("Frozen call-binding experiment differs from the saved run")
    if not marker.exists():
        write_new(marker, identity)
    kernel = Kernel(state / "findings.sqlite", backend, journal_dispatch=True, max_context_chars=16000)
    for agent, attempt in kernel.results().items():
        if attempt["state"] == "running":
            kernel.transition(agent, "cancel")
    answers = {arm: request(kernel, case, arm, profile["seed"]) for arm in ARMS}
    events = kernel.dispatch_history()
    arms = {arm: evaluate(case, arm, answer) | {
        "resources": account([event for event in events if event["id"] == arm], True)
    } for arm, answer in answers.items()}
    result = identity | {"evidence": "fresh_live", "arms": arms}
    write_new(state / "report.json", result)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check-controls", action="store_true")
    parser.add_argument("--case", choices=NAMES)
    for name in ("state", "profile", "weights"):
        parser.add_argument(f"--{name}", type=Path)
    args = parser.parse_args()
    if args.check_controls:
        if any((args.case, args.state, args.profile, args.weights)):
            parser.error("Run controls without model arguments")
        result = controls()
    else:
        if not all((args.case, args.state, args.profile, args.weights)):
            parser.error("Provide a case, state, profile and weights")
        profile = read(args.profile)
        with args.weights.open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != profile["weight_sha256"]:
                parser.error("Weights differ from the declared digest")
        backend = LocalBackend(profile["endpoint"], profile["model"], profile["api"], profile["temperature"])
        result = study(args.case, args.state, profile, backend)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
