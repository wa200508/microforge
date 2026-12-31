"""Review archived citation overrides with and without executable evidence."""

from pathlib import Path
# Keep historical direct-file entry points working alongside python -m.
if not __package__:
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))


import argparse
import hashlib
import json

from microforge import observations, retrieval
from microforge.backend import LocalBackend
from microforge.bench import command_args, digest, read_support, total_known
from microforge.kernel import Agent, Kernel
from microforge.workspace import snapshot

from research.expanded import lendline_evidence_probe as evaluate
from research.expanded import public_python_trace as trace
from research.expanded import swarm_lendline as study


TOKENS = 384
SECONDS = 360
OBJECTIVE = ("Review each proposed change to a source citation. Choose the declaration that directly performs "
             "the requested role. Use the source and any recorded observations. Execution alone does not establish "
             "the role. Keep the current citation if the evidence is inconclusive. Reply with 0 to retain or 1 to replace for each role.")


def workload():
    plan = observations.parse(study.read(study.OBSERVATIONS), study.BUDGET.context_chars)
    # Public CLI contrasts exercise display, delivery, and successful publication.
    module = plan.steps[0].argv[:3]
    extra = (observations.Step("queue-dashboard", (*module, "--db", "observation.sqlite", "dashboard"), 0, ()),
             observations.Step("notice-handoff", (*module, "--db", "observation.sqlite", "handoff"), 0, ()),
             observations.Step("publish-projection", (*module, "--db", "projection.sqlite", "apply", "example.jsonl",
                                                      "--projection", "projection.json"), 0, ()))
    return (*plan.steps, *extra)


def declarations(files, refs):
    snippets = {}
    for ref in refs:
        path, name = ref.split(":", 1)
        source = files[path][0].decode()
        for label, first, last in retrieval.python_symbols(source):
            if label == name:
                snippets[ref] = "\n".join(source.splitlines()[first - 1:last])[:850]
                break
        else:
            raise ValueError("Archived report cites an unknown declaration")
    return snippets


def review(state, label, backend, seed, inputs, roles):
    kernel = Kernel(state / f"{label}.sqlite", backend, max_context_chars=25000, journal_dispatch=True)
    if not kernel.results():
        schema = study.object_schema({role: {"type": "integer", "enum": [0, 1]} for role in roles})
        kernel.add(Agent("review", "citation reviewer", OBJECTIVE, inputs, max_tokens=TOKENS,
                         max_seconds=SECONDS, output_schema=schema))
    if not kernel.dispatch_history():
        kernel.dispatch(tokens=TOKENS, seconds=SECONDS, seed=seed)
    result = kernel.results()["review"]
    output = result["output"] if result["state"] == "completed" else None
    valid = (isinstance(output, dict) and output.keys() == roles.keys()
             and all(type(choice) is int and choice in (0, 1) for choice in output.values()))
    events = [{key: value for key, value in event.items() if key != "error"} for event in kernel.dispatch_history()]
    return ({role for role in roles if valid and output[role] == 1},
            {"valid": bool(valid), "inference_calls": len(events), "dispatch": events,
             "input_tokens": total_known(event["input_tokens"] for event in events),
             "processed_input_tokens": total_known(event.get("processed_input_tokens") for event in events),
             "output_tokens": total_known(event["output_tokens"] for event in events)})


def apply_choices(floor, proposal, selected, observed=None):
    allowed = selected if observed is None else selected & observed
    return floor | {role: proposal[role] for role in allowed}


def experiment(previous, state, profile):
    manifest = study.MANIFEST.read_bytes()
    suite = json.loads(manifest)
    case, = suite["cases"]
    files = snapshot(study.ROOT / case["repo"])
    support = read_support(study.ROOT, suite["support_files"])
    identity = {"snapshot_sha256": digest(files), "judge_sha256": {name: study.sha(data) for name, data in support.items()}}
    archive = study.read(previous / "inputs.private.json")
    if archive.get("evidence") != "live" or any(archive.get(key) != value for key, value in identity.items()):
        raise ValueError("Saved proposals require the same snapshot and independent judge")
    floor_doc = study.read(previous / "floor.private.json")
    proposal_doc = study.read(previous / "swarm.private.json")
    floor, proposal = floor_doc["sources"], proposal_doc["sources"]
    contract = study.read(study.CONTRACT)
    source = next(part for part in contract["sections"] if part["name"] == "sources")
    questions = dict(zip(source["fields"], source["focus"], strict=True))
    if (floor.keys() != proposal.keys() or floor.keys() != questions.keys() or floor["entry"] != proposal["entry"]
            or any(floor_doc[key] != proposal_doc[key] for key in ("trace", "purpose", "boundaries"))):
        raise ValueError("Saved proposals changed the shared report scaffold")
    challenged = {role: {"question": questions[role], "current": ref, "proposal": proposal[role]}
                  for role, ref in floor.items() if ref != proposal[role]}
    if not challenged:
        raise ValueError("Saved swarm proposed no changes to review")
    refs = {ref for change in challenged.values() for ref in (change["current"], change["proposal"])}
    steps = workload()
    identity.update(evidence="live_review_on_archived_proposals" if profile else "zero_inference_observation_control",
                    prior_profile=archive["profile"], reviewer_profile=profile, review_output_cap=TOKENS,
                    manifest_sha256=study.sha(manifest), workload_sha256=study.sha(repr(steps).encode()),
                    source_sha256={p.name: study.sha(p.read_bytes()) for p in
                                   (Path(__file__), Path(trace.__file__), study.CONTRACT, study.OBSERVATIONS)},
                    archived_reports_sha256={name: study.sha((previous / name).read_bytes()) for name in
                                             ("inputs.private.json", "floor.private.json", "swarm.private.json")})
    state.mkdir(mode=0o700, parents=True, exist_ok=True)
    marker = state / "inputs.private.json"
    if marker.exists() and study.read(marker) != identity:
        raise ValueError("Review inputs changed since the experiment started")
    if not marker.exists():
        study.write_new(marker, identity)
    trace_path = state / "trace.private.json"
    if not trace_path.exists():
        study.write_new(trace_path, trace.collect(files, steps))
    facts = trace.evidence_for(refs, study.read(trace_path))
    observed = {role for role, change in challenged.items() if facts[change["proposal"]]["executed_in"]}
    distinguished = {role for role, change in challenged.items() if trace.distinguishes(facts, change["current"], change["proposal"])}
    invoked = {role for role, change in challenged.items()
               if trace.distinguishes(facts, change["current"], change["proposal"], invocations_only=True)}
    original = set(challenged)
    selections = {"floor": (floor, {}), "archived_swarm": (proposal, {}),
                  "observed_proposals_only": (apply_choices(floor, proposal, original, observed), {}),
                  "distinguished_proposals_only": (apply_choices(floor, proposal, original, distinguished), {}),
                  "invocation_distinguished_proposals_only": (apply_choices(floor, proposal, original, invoked), {})}
    if profile:
        backend = LocalBackend(profile["endpoint"], profile["model"], profile["api"], profile["temperature"])
        bundle = {"decisions": challenged, "source": declarations(files, refs)}
        text_choices, text_cost = review(state, "source-review", backend, profile["seed"], bundle, challenged)
        review_facts = {ref: {key: value for key, value in row.items() if key != "invoked_in"} for ref, row in facts.items()}
        trace_choices, trace_cost = review(state, "trace-review", backend, profile["seed"], bundle | {"execution": review_facts}, challenged)
        selections.update(source_review=(apply_choices(floor, proposal, text_choices), text_cost),
                          trace_review=(apply_choices(floor, proposal, trace_choices), trace_cost),
                          trace_guarded_review=(apply_choices(floor, proposal, trace_choices, distinguished),
                                                {"reuses": "trace_review", "inference_calls": 0}))

    # Consult the independent role answers after all review decisions are fixed.
    accepted = evaluate.judge_options(support["support/lendline_judge.py"])
    commands = {key: command_args(case[key], study.ROOT, support) for key in ("verify", "accept", "regression")}
    correct_floor = {role for role in challenged if floor[role] in accepted[role]}
    outcomes = {}
    for name, (citations, accounting) in selections.items():
        doc = floor_doc | {"sources": citations}
        study.write_new(state / f"{name}.private.json", doc)
        correct = {role for role in challenged if citations[role] in accepted[role]}
        outcomes[name] = {**accounting, "accepted_roles": sum(citations[role] in accepted[role] for role in questions if role != "entry"),
                          "overrides": sorted(role for role in challenged if citations[role] != floor[role]),
                          "corrected_floor_roles": sorted(correct - correct_floor), "lost_floor_roles": sorted(correct_floor - correct),
                          "judge": study.verify_report(contract["path"], files, doc, commands)}
    return identity | {"trace_sha256": study.sha(trace_path.read_bytes()), "trace_steps": [step.name for step in steps],
                       "challenged_roles": sorted(challenged), "executed_proposal_roles": sorted(observed),
                       "distinguished_proposal_roles": sorted(distinguished),
                       "invocation_distinguished_proposal_roles": sorted(invoked),
                       "observed_effect_paths": {ref: row["effect_paths"] for ref, row in facts.items() if row["effect_paths"]},
                       "arms": outcomes}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--previous", required=True, type=Path)
    parser.add_argument("--state", required=True, type=Path)
    parser.add_argument("--profile", type=Path)
    parser.add_argument("--weights", type=Path)
    args = parser.parse_args()
    if bool(args.profile) != bool(args.weights):
        parser.error("A live profile and its weights must be supplied together")
    if args.previous.resolve() == args.state.resolve():
        parser.error("The review needs a separate output directory")
    profile = study.read(args.profile) if args.profile else None
    if profile:
        with args.weights.open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != profile["weight_sha256"]:
                parser.error("Model weights differ from the declared digest")
    print(json.dumps(experiment(args.previous, args.state, profile), indent=2))


if __name__ == "__main__":
    main()
