"""Compare a blinded investigator with matched single-reviewer controls."""

from pathlib import Path
# Keep historical direct-file entry points working alongside python -m.
if not __package__:
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))


import argparse
import hashlib
import json
from time import monotonic

from microforge.backend import LocalBackend, Replay
from microforge.bench import digest, runtime_fingerprint, total_known
from microforge.kernel import Agent, Kernel
from microforge.workspace import snapshot, staged

from research.expanded.causal_cases import ANSWERS, CASES, EXPECTED, ROOT, observe
from research.expanded.swarm_lendline import object_schema, read, sha, write_new


ARMS = ("source_only", "single_with_evidence", "independent_investigator")
PROPOSE = ("Select the most plausible hypothesis and a rival. Request a probe and predict its observable outcome "
           "under each hypothesis. Where possible, choose a probe for which the predictions differ.")
INVESTIGATE = ("Compare the predictions with the available evidence. Select a hypothesis and a rival. Request "
               "a different probe and predict both outcomes if more evidence is needed. Use none when ready to conclude.")
REVISE = ("Choose the best supported hypothesis. Select the observed probe that supports it, or source or "
          "uncertain as appropriate. Use earlier suggestions as hypotheses. Base your decision on the evidence provided.")


def choices(values):
    return {"type": "string", "enum": list(values)}


def plan_schema(case, probes):
    return object_schema({"claim": choices(case.choices), "rival": choices(case.choices), "probe": choices(probes),
                          "claim_prediction": choices(case.outcomes), "rival_prediction": choices(case.outcomes)})


def ask(kernel, identity, role, goal, packet, schema, tokens, seconds, seed, dependencies=()):
    if identity not in kernel.results():
        kernel.add(Agent(identity, role, goal, packet, dependencies, max_tokens=tokens,
                         max_seconds=seconds, output_schema=schema))
    if kernel.results()[identity]["state"] == "pending":
        kernel.dispatch(tokens=tokens, seconds=seconds, seed=seed, identity=identity)
    attempt = kernel.results()[identity]
    answer = attempt["output"] if attempt["state"] == "completed" else None
    properties = schema["properties"]
    if (not isinstance(answer, dict) or answer.keys() != properties.keys()
            or any(answer[key] not in field["enum"] for key, field in properties.items())):
        return None
    return answer


def get_observation(name, state, files, probe):
    target = state / f"observation-{probe}.private.json"
    if not target.exists():
        started = monotonic()
        with staged(files) as root:
            observation = observe(name, root, probe)
        write_new(target, {"observation": observation, "seconds": monotonic() - started})
    return read(target)


def evidence_for(name, state, files, kernel, agent, proposal):
    recorded = get_observation(name, state, files, proposal["probe"])
    observation = recorded["observation"]
    outcome = observation["outcome"]
    comparison = {"probe": proposal["probe"], "matches": sorted(
        proposal[identity] for identity in ("claim", "rival") if proposal[f"{identity}_prediction"] == outcome
    )}
    fact = json.dumps(observation, sort_keys=True)
    kernel.record_finding(f"observed:{proposal['probe']}", sha(fact.encode()), agent, "verified", fact)
    return observation, comparison


def observed_packet(packet, observations):
    return packet | {"observations": list(observations)}


def investigate(name, state, files, kernel, packet, initial, arm, cap, seconds, seed):
    case = CASES[name]
    observations = []
    comparisons = []
    if arm != "source_only":
        observation, comparison = evidence_for(name, state, files, kernel, "initial", initial)
        observations.append(observation)
        comparisons.append(comparison)

    identity = arm + "-review"
    independent = arm == "independent_investigator"
    role = "independent investigator" if independent else "repository reviewer"
    inputs = observed_packet(packet, observations)
    if independent:
        # Expose the rival predictions symmetrically, with the initial preference withheld.
        inputs["prior_predictions"] = {initial[choice]: initial[f"{choice}_prediction"]
                                       for choice in ("claim", "rival")}
        inputs["requested_probe"] = initial["probe"]
    allowed_probes = ("none", *(probe for probe in case.probes if probe != initial["probe"]))
    review = ask(kernel, identity, role, INVESTIGATE, inputs, plan_schema(case, allowed_probes),
                 cap, seconds, seed + 1, () if independent else ("initial",))
    if review is None or review["claim"] == review["rival"]:
        return {"status": "invalid_investigation", "comparisons": comparisons}
    if arm != "source_only" and review["probe"] != "none":
        observation, comparison = evidence_for(name, state, files, kernel, identity, review)
        observations.append(observation)
        comparisons.append(comparison)

    final_schema = object_schema({"claim": choices(case.choices),
                                  "basis": choices(("source", "uncertain", *(row["probe"] for row in observations)))})
    final = ask(kernel, arm + "-final", "repository reviewer", REVISE, observed_packet(packet, observations),
                final_schema, cap, seconds, seed + 2, ("initial", identity))
    return {"status": "completed" if final else "invalid_revision", "review": review,
            "final": final, "comparisons": comparisons}


def account(history, live):
    history = [{key: value for key, value in row.items() if key != "error"} for row in history]
    return {"dispatches": history, "inference_calls": len(history) if live else 0,
            "reserved_output_tokens": sum(row["reserved_tokens"] for row in history),
            "generated_tokens": total_known(row.get("output_tokens") for row in history) if live else 0,
            "logical_input_tokens": total_known(row.get("input_tokens") for row in history) if live else 0,
            "processed_input_tokens": total_known(row.get("processed_input_tokens") for row in history) if live else 0}


def study(name, state, backend, profile, cap, seconds, seed, check_probes):
    case = CASES[name]
    files = snapshot(ROOT / "fixtures" / case.fixture)
    packet = case.inputs(files)
    frozen = {"case": name, "snapshot_sha256": digest(files), "packet_sha256": sha(json.dumps(packet).encode()),
              "study_sha256": sha(Path(__file__).read_bytes()),
              "case_source_sha256": sha(Path(observe.__code__.co_filename).read_bytes()),
              "runtime_sha256": runtime_fingerprint(), "seed": seed,
              "profile": profile, "tokens_per_call": cap, "seconds_per_call": seconds, "check_probes": check_probes}
    state.mkdir(parents=True, exist_ok=True, mode=0o700)
    marker = state / "inputs.private.json"
    if marker.exists() and read(marker) != frozen:
        raise ValueError("Run inputs have changed. Use a new state directory.")
    if not marker.exists():
        write_new(marker, frozen)
    if check_probes:
        for probe, expected in EXPECTED[name].items():
            data = get_observation(name, state, files, probe)["observation"]
            if data["outcome"] != expected:
                raise ValueError(f"Unexpected observation for {probe}")

    kernel = Kernel(state / "findings.sqlite", backend, journal_dispatch=True, max_context_chars=12000)
    for identity, attempt in kernel.results().items():
        if attempt["state"] == "running":
            kernel.transition(identity, "cancel")
    initial = ask(kernel, "initial", "repository reviewer", PROPOSE, packet,
                  plan_schema(case, case.probes), cap, seconds, seed)
    if initial and initial["claim"] != initial["rival"]:
        arms = {arm: investigate(name, state, files, kernel, packet, initial, arm, cap, seconds, seed) for arm in ARMS}
    else:
        arms = {arm: {"status": "invalid_initial_hypothesis", "comparisons": []} for arm in ARMS}

    # Assess only after every attempted revision has been persisted.
    correct = ANSWERS[name]
    history = kernel.dispatch_history()
    initial_correct = initial["claim"] == correct if initial else None
    for arm, result in arms.items():
        final = result.get("final")
        result["correct"] = final["claim"] == correct if final else None
        result["corrected_initial"] = initial_correct is False and result["correct"] is True
        result["regressed_initial"] = initial_correct is True and result["correct"] is False
        result["cited_probe_supports_prediction"] = (
            any(row["probe"] == final["basis"] and row["matches"] == [final["claim"]]
                for row in result["comparisons"]) if final else None
        )
        result["resources"] = account([row for row in history if row["id"].startswith(arm + "-")], bool(profile))
    result = frozen | {"evidence": "fresh_live" if profile else "scripted_control",
                       "initial": initial, "initial_correct": initial_correct, "arms": arms,
                       "shared_proposal_resources": account([row for row in history if row["id"] == "initial"], bool(profile)),
                       "observations": [read(path) for path in sorted(state.glob("observation-*.private.json"))]}
    write_new(state / "report.json", result)
    return result


def scripted(name):
    wrong, correct, probe, predicted, actual = {
        "lendline": ("a", "b", "publication_error", "discard", "commit"),
        "quarry": ("b", "a", "after_receipt", "once", "twice"),
    }[name]
    initial = {"claim": wrong, "rival": correct, "probe": probe,
               "claim_prediction": predicted, "rival_prediction": actual}
    satisfied = initial | {"claim": correct, "rival": wrong, "probe": "none",
                           "claim_prediction": actual, "rival_prediction": predicted}
    replies = [initial, initial | {"probe": "none"}, {"claim": wrong, "basis": "source"},
               satisfied, {"claim": correct, "basis": probe}, satisfied, {"claim": correct, "basis": probe}]
    return Replay({"text": json.dumps(reply)} for reply in replies)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", required=True, choices=CASES)
    parser.add_argument("--state", required=True, type=Path)
    parser.add_argument("--profile", type=Path)
    parser.add_argument("--weights", type=Path)
    parser.add_argument("--tokens-per-call", type=int, default=1024)
    parser.add_argument("--seconds-per-call", type=int, default=420)
    parser.add_argument("--check-probes", action="store_true")
    args = parser.parse_args()
    if bool(args.profile) != bool(args.weights) or min(args.tokens_per_call, args.seconds_per_call) < 1:
        parser.error("Supply both live profile and weights, and use positive limits")
    if args.check_probes and args.profile:
        parser.error("Use --check-probes in a scripted control")
    profile = read(args.profile) if args.profile else None
    if profile:
        with args.weights.open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != profile["weight_sha256"]:
                parser.error("Weights differ from the declared digest")
        backend = LocalBackend(profile["endpoint"], profile["model"], profile["api"], profile["temperature"])
    else:
        backend = scripted(args.case)
    result = study(args.case, args.state, backend, profile, args.tokens_per_call, args.seconds_per_call,
                   profile["seed"] if profile else 29, args.check_probes)
    if not profile and (result["arms"]["source_only"]["correct"] or
                        not all(result["arms"][arm]["cited_probe_supports_prediction"] for arm in ARMS[1:])):
        raise SystemExit("Scripted control failed")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
