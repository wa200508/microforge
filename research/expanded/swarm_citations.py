"""Separate Lendline's deterministic apparatus from live source-role judgment."""

from pathlib import Path
# Keep historical direct-file entry points working alongside python -m.
if not __package__:
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))


import argparse
import hashlib
import json
import random
from dataclasses import replace
from time import monotonic

from microforge import observations, reporting
from microforge.backend import LocalBackend, Replay
from microforge.bench import command_args, digest, read_support, runtime_fingerprint, total_known
from microforge.kernel import Agent, Kernel
from microforge.symbol_edits import entry_call
from microforge.workspace import snapshot

from research.expanded import lendline_evidence_probe as evidence
from research.expanded import swarm_lendline as study


TOKEN_CAP = 512
SECONDS = 420
SPECIALIST_CAPS = (112, 128, 176)
OBJECTIVE = ("Match each source role to the declaration that directly performs it. Use the public excerpts. "
             "Return one integer choice ID per role.")


def candidates_packet(roles, questions, options, excerpts):
    return {
        "roles": {role: {"question": questions[role], "choices": options[role]} for role in roles},
        "declarations": {ref: excerpts.get(ref, []) for role in roles for ref in options[role].values()},
    }


def register(kernel, name, roles, questions, options, excerpts, tokens, *, priority=0, seconds=SECONDS):
    if name not in kernel.results():
        schema = study.object_schema({role: {"type": "integer", "enum": list(options[role])} for role in roles})
        kernel.add(Agent(name, "source reviewer", OBJECTIVE, candidates_packet(roles, questions, options, excerpts),
                         priority=priority, max_tokens=tokens, max_seconds=seconds, output_schema=schema))


def dispatch(kernel, deadline, seed, token_cap=TOKEN_CAP):
    history = kernel.dispatch_history()
    remaining = token_cap - sum(event["reserved_tokens"] for event in history)
    seconds = deadline - monotonic()
    if remaining > 0 and seconds > 0:
        kernel.dispatch(tokens=remaining, seconds=seconds, seed=seed + len(history))


def read_choices(kernel, name, roles, options):
    result = kernel.results().get(name, {})
    values = result.get("output") if result.get("state") == "completed" else None
    if (not isinstance(values, dict) or values.keys() != set(roles)
            or any(type(value) is not int or value not in options[role] for role, value in values.items())):
        return {}
    return values


def choose(state, backend, seed, questions, options, excerpts, groups, floor, *, swarm, live, revision,
           token_cap=TOKEN_CAP, seconds=SECONDS):
    started = monotonic()
    kernel = Kernel(state, backend, max_context_chars=28000, journal_dispatch=True)
    for name, result in kernel.results().items():
        if result["state"] == "running":
            kernel.transition(name, "recover")
    assignments = groups if swarm else [("single", tuple(questions), token_cap)]
    for order, (name, roles, cap) in enumerate(assignments):
        register(kernel, name, roles, questions, options, excerpts, cap, priority=-order, seconds=seconds)
    dispatch(kernel, started + seconds, seed, token_cap)

    selected = {role: set() for role in questions}
    rejected = []
    for name, roles, _ in assignments:
        values = read_choices(kernel, name, roles, options)
        if not values:
            rejected.append(name)
        for role, option in values.items():
            ref = options[role][option]
            selected[role].add(option)
            kernel.record_finding(role, study.sha(ref.encode()), name, "hypothesis",
                                  json.dumps({"snapshot": revision, "source": ref}))

    disputes = {role: sorted(values) for role, values in selected.items() if len(values) > 1}
    resolved = {}
    if disputes:
        disputants = {role: {option: options[role][option] for option in values} for role, values in disputes.items()}
        review_cap = token_cap - sum(cap for _, _, cap in groups)
        register(kernel, "adjudicator", disputes, questions, disputants, excerpts, review_cap, seconds=seconds)
        dispatch(kernel, started + seconds, seed, token_cap)
        resolved = read_choices(kernel, "adjudicator", disputes, disputants)
        if not resolved:
            rejected.append("adjudicator")
    agreement = {role: options[role][min(values)] for role, values in selected.items() if len(values) == 1}
    chosen = agreement | {role: options[role][option] for role, option in resolved.items()}
    history = [{key: value for key, value in event.items() if key != "error"} for event in kernel.dispatch_history()]
    return floor | chosen, floor | agreement, {
        "registered_agents": len(kernel.results()), "inference_concurrency": 1 if live else 0,
        "dispatches": len(history), "inference_calls": len(history) if live else 0,
        "allocated_output_tokens": sum(event["reserved_tokens"] for event in history),
        "input_tokens": total_known(event["input_tokens"] for event in history) if live else 0,
        "processed_input_tokens": total_known(event.get("processed_input_tokens") for event in history) if live else 0,
        "output_tokens": total_known(event["output_tokens"] for event in history) if live else 0,
        "rejected_jobs": rejected, "disputed_roles": sorted(disputes), "resolved_roles": sorted(resolved),
        "fallback_roles": sorted(questions.keys() - chosen.keys()), "dispatch": history,
        "seconds": monotonic() - started,
    }


def run_study(state, mode, profile, *, token_cap=TOKEN_CAP, seconds=SECONDS, invocation_gate=False):
    started = monotonic()
    filespec = study.read(study.MANIFEST)
    case, = filespec["cases"]
    files = snapshot(study.ROOT / case["repo"])
    support = read_support(study.ROOT, filespec["support_files"])
    commands = {key: command_args(case[key], study.ROOT, support) for key in ("verify", "accept", "regression")}
    path, sections = reporting.parse(study.read(study.CONTRACT), study.BUDGET)
    parts = {section.name: section for section in sections}
    source = parts["sources"]
    ranked, excerpts = evidence.source_options(files, source.fields, source.focus)
    seed = profile["seed"] if profile else 29
    questions = {role: question for role, question in zip(source.fields, source.focus, strict=True) if role != "entry"}
    floor = {role: choices[0] for role, choices in ranked.items()}
    randomizer = random.Random(seed)
    options = {role: dict(enumerate(randomizer.sample(choices, len(choices)), 1)) for role, choices in ranked.items()}
    fields = list(source.fields)
    groups = [(name, tuple(fields[index] for index in positions if fields[index] != "entry"), cap * token_cap // TOKEN_CAP)
              for (name, positions, _, _), cap in zip(study.SOURCE_GROUPS, SPECIALIST_CAPS, strict=True)]
    if set(questions) != {field for _, group, _ in groups for field in group}:
        raise ValueError("Specialist assignments must cover the agreed source roles")
    revision = digest(files)
    identity = {"evidence": mode, "profile": profile, "seed": seed, "snapshot_sha256": revision,
                "runtime_sha256": runtime_fingerprint(), "token_cap": token_cap, "seconds_per_arm": seconds,
                "inputs_sha256": {p.name: study.sha(p.read_bytes()) for p in
                                  (study.MANIFEST, study.CONTRACT, study.OBSERVATIONS, Path(__file__),
                                   Path(evidence.__file__), Path(study.__file__))},
                "judge_sha256": {name: study.sha(value) for name, value in support.items()},
                "catalogue_sha256": study.sha(json.dumps([questions, options, excerpts], sort_keys=True).encode())}
    if invocation_gate:
        from research.expanded.public_python_trace import __file__ as trace_source
        from research.expanded.swarm_evidence_review import __file__ as workload_source

        identity["invocation_gate"] = {Path(file).name: study.sha(Path(file).read_bytes())
                                       for file in (trace_source, workload_source)}
    state.mkdir(mode=0o700, parents=True, exist_ok=True)
    marker = state / "inputs.private.json"
    if marker.exists() and study.read(marker) != identity:
        raise ValueError("The frozen study inputs changed")
    if not marker.exists():
        study.write_new(marker, identity)

    # These report fields describe the public brief and reproducible CLI runs.
    facts = state / "scaffold.private.json"
    if not facts.exists():
        boundaries, _ = evidence.observe_boundaries(files)
        plan = observations.parse(study.read(study.OBSERVATIONS), study.BUDGET.context_chars)
        trace, _ = observations.collect(files, replace(plan, chars=parts["trace"].context_chars), monotonic() + SECONDS)
        launcher = "lendline/cli.py"
        name, _ = entry_call(files[launcher][0])
        study.write_new(facts, {"purpose": {"domain": "tool-lending", "runtime_boundary": "offline-cli", "durable_store": "sqlite"},
                                "boundaries": boundaries, "trace": reporting.bind(parts["trace"], trace),
                                "entry": f"{launcher}:{name}"})
    scaffold = study.read(facts)
    entry = scaffold.pop("entry")
    selections = {"floor": (floor, {"inference_calls": 0, "input_tokens": 0, "output_tokens": 0})}
    setup_seconds = monotonic() - started
    pre_review = None
    if mode == "live":
        backend = LocalBackend(profile["endpoint"], profile["model"], profile["api"], profile["temperature"])
        backends = [backend, backend]
    elif mode == "scripted":
        accepted = evidence.judge_options(support["support/lendline_judge.py"])
        correct = {role: next(key for key, value in choices.items() if value in accepted[role]) for role, choices in options.items()}
        replies = [{role: correct[role] for role in group} for _, group, _ in groups]
        replies[-1]["dispatch"] = next(option for option in options["dispatch"] if option != correct["dispatch"])
        replies.append({"dispatch": correct["dispatch"]})
        backends = [Replay([{"text": json.dumps(correct)}]), Replay({"text": json.dumps(row)} for row in replies)]
    else:
        backends = []
    for label, backend in zip(("single", "swarm"), backends):
        result, before, usage = choose(state / f"{label}.sqlite", backend, seed, questions, options, excerpts, groups, floor,
                                       swarm=label == "swarm", live=mode == "live", revision=revision, token_cap=token_cap, seconds=seconds)
        selections[label] = result, usage
        if label == "swarm":
            pre_review = before

    gating = {}
    if invocation_gate:
        from research.expanded.public_python_trace import collect, distinguishes, evidence_for
        from research.expanded.swarm_evidence_review import workload

        gate_started = monotonic()
        trace_path = state / "invocation.private.json"
        reused = trace_path.exists()
        if not reused:
            study.write_new(trace_path, collect(files, workload()))
        traces = study.read(trace_path)
        refs = {ref for chosen, _ in selections.values() for ref in chosen.values()}
        observations_by_ref = evidence_for(refs, traces)
        for label in ("single", "swarm"):
            if label not in selections:
                continue
            chosen, _ = selections[label]
            approved = {role: ref for role, ref in chosen.items() if ref != floor[role]
                        and distinguishes(observations_by_ref, floor[role], ref, invocations_only=True)}
            selections[label + "_gated"] = floor | approved, {"reuses": label, "new_inference_calls": 0,
                                                              "approved_overrides": sorted(approved)}
        gating = {"trace_sha256": study.sha(trace_path.read_bytes()), "trace_reused": reused,
                  "gate_seconds": monotonic() - gate_started}

    # Keep independent role answers outside all live prompts and all adjudication.
    accepted = evidence.judge_options(support["support/lendline_judge.py"])
    results = {}
    for label, (chosen, usage) in selections.items():
        doc = scaffold | {"sources": {"entry": entry, **chosen}}
        study.write_new(state / f"{label}.private.json", doc)
        good = {role for role, ref in chosen.items() if ref in accepted[role]}
        floor_good = {role for role, ref in floor.items() if ref in accepted[role]}
        results[label] = usage | {"accepted_roles": len(good), "corrected_floor_roles": sorted(good - floor_good),
                                   "lost_floor_roles": sorted(floor_good - good),
                                   "judge": study.verify_report(path, files, doc, commands)}
    return identity | {"role_count": len(floor),
                       "setup_seconds": setup_seconds, "wall_seconds": monotonic() - started,
                       **gating,
                       "missing_catalogue_roles": [role for role, choices in ranked.items()
                                                   if set(choices).isdisjoint(accepted[role])],
                       "swarm_before_adjudication": (sum(ref in accepted[role] for role, ref in pre_review.items())
                                                     if pre_review is not None else None),
                       "arms": results}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--state", required=True, type=Path)
    parser.add_argument("--mode", choices=("floor", "scripted", "live"), required=True)
    parser.add_argument("--profile", type=Path)
    parser.add_argument("--weights", type=Path)
    parser.add_argument("--output-tokens", type=int, default=TOKEN_CAP)
    parser.add_argument("--seconds", type=int, default=SECONDS)
    parser.add_argument("--invocation-gate", action="store_true", help="Judge separate reports using the frozen invocation test")
    args = parser.parse_args()
    if args.mode == "live" and not (args.profile and args.weights):
        parser.error("Live arms require a profile and pinned weights")
    if args.mode != "live" and (args.profile or args.weights):
        parser.error("Model settings are only used by live arms")
    if args.output_tokens < TOKEN_CAP or args.seconds < 1:
        parser.error("The study requires at least 512 output tokens and a positive deadline")
    profile = study.read(args.profile) if args.profile else None
    if profile:
        with args.weights.open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != profile["weight_sha256"]:
                parser.error("Model weights differ from the declared digest")
    result = run_study(args.state, args.mode, profile, token_cap=args.output_tokens, seconds=args.seconds,
                       invocation_gate=args.invocation_gate)
    print(json.dumps(result, indent=2))
    if args.mode == "scripted" and (not result["arms"]["swarm"]["judge"]["success"]
                                     or result["arms"]["swarm"]["resolved_roles"] != ["dispatch"]
                                     or not result["arms"]["single"]["judge"]["success"]):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
