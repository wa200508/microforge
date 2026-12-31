"""Compare private, immediate, and intermittent peer memory on Lendline."""

from pathlib import Path
# Keep historical direct-file entry points working alongside python -m.
if not __package__:
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))


import argparse
from collections import Counter
from dataclasses import replace
import hashlib
import json
import random
import sys
from tempfile import TemporaryDirectory
from time import monotonic

from microforge import observations, reporting
from microforge.backend import LocalBackend, Reply
from microforge.bench import command_args, digest, read_support, runtime_fingerprint
from microforge.kernel import Agent, Kernel
from microforge.symbol_edits import entry_call
from microforge.workspace import snapshot

from research.expanded.causal_collaboration import account, choices
from research.expanded.lendline_evidence_probe import judge_options, observe_boundaries, source_options
from research.expanded.public_python_trace import collect, distinguishes, evidence_for
from research.expanded.swarm_evidence_review import workload
from research.expanded import swarm_lendline as lendline


MODES = ("private", "immediate", "intermittent")
PEER_LIMIT = 3
OBJECTIVE = (
    "Help reconstruct the codebase. For the current source question, pick the declaration that directly performs "
    "the role, or 0 if you need more evidence. Give a short source-grounded reason (max 160 characters). "
    "Treat notes as hypotheses. Cite a visible note ID if you built on or challenged it, otherwise use none. "
    "Set inspect to trace to get public execution evidence about your pick. Choose a next topic to investigate. "
    "You can revisit the current topic or follow a new lead."
)


def fixture(state, seed):
    manifest = lendline.read(lendline.MANIFEST)
    case, = manifest["cases"]
    files = snapshot(lendline.ROOT / case["repo"])
    support = read_support(lendline.ROOT, manifest["support_files"])
    commands = {phase: command_args(case[phase], lendline.ROOT, support) for phase in ("verify", "accept", "regression")}
    path, sections = reporting.parse(lendline.read(lendline.CONTRACT), lendline.BUDGET)
    parts = {part.name: part for part in sections}
    source = parts["sources"]
    ranked, excerpts = source_options(files, source.fields, source.focus)
    questions = {role: question for role, question in zip(source.fields, source.focus, strict=True) if role != "entry"}
    rng = random.Random(seed)
    options = {role: rng.sample(refs, len(refs)) for role, refs in ranked.items()}
    catalogue = {role: {"question": question, "candidates": [
        {"id": index, "source": ref, "excerpt": excerpts[ref]} for index, ref in enumerate(options[role], 1)
    ]} for role, question in questions.items()}
    cache = state / "public.private.json"
    if not cache.exists():
        boundaries, _ = observe_boundaries(files)
        plan = observations.parse(lendline.read(lendline.OBSERVATIONS), lendline.BUDGET.context_chars)
        trace, _ = observations.collect(files, replace(plan, chars=parts["trace"].context_chars), monotonic() + 60)
        facts = evidence_for({ref for refs in ranked.values() for ref in refs}, collect(files, workload()))
        launcher = "lendline/cli.py"
        entry, _ = entry_call(files[launcher][0])
        lendline.write_new(cache, {"scaffold": {"purpose": {"domain": "tool-lending", "runtime_boundary": "offline-cli",
                                                            "durable_store": "sqlite"},
                                               "boundaries": boundaries, "trace": reporting.bind(parts["trace"], trace),
                                               "sources": {"entry": f"{launcher}:{entry}"}}, "facts": facts})
    return files, support, commands, path, catalogue, options, {role: refs[0] for role, refs in ranked.items()}


def visible_peers(notes, worker, round_index, topic, mode):
    if mode == "private":
        return []
    visible = {}
    # Index at most one note for each distinct candidate on the current topic.
    for note in reversed(notes):
        if note["topic"] != topic or note["worker"] == worker:
            continue
        if mode == "intermittent" and round_index == note["round"]:
            continue
        visible.setdefault(note["pick"], note)
    return list(visible.values())[:PEER_LIMIT]


def compact(note):
    return {key: note[key] for key in ("id", "topic", "pick", "source", "why", "observation")}


def turn(kernel, turn_id, worker, round_index, topic, prior, peers, catalogue, options, facts, seed, tokens, seconds):
    cite = [note["id"] for note in peers]
    schema = lendline.object_schema({"pick": {"type": "integer", "enum": list(range(len(options[topic]) + 1))},
                                     "why": {"type": "string", "maxLength": 160}, "cite": choices(["none", *cite]),
                                     "inspect": choices(["none", "trace"]), "next": choices(catalogue)})
    packet = {"topic": topic, **catalogue[topic], "next_topics": list(catalogue),
              "your_previous_note": compact(prior) if prior else None, "peer_notes": [compact(note) for note in peers]}
    state = kernel.results().get(turn_id, {})
    if not state:
        kernel.add(Agent(turn_id, "repository investigator", OBJECTIVE, packet, max_tokens=tokens,
                         max_seconds=seconds, output_schema=schema))
        state = {"state": "pending"}
    if state["state"] == "pending":
        kernel.dispatch(tokens=tokens, seconds=seconds, seed=seed, identity=turn_id)
        state = kernel.results()[turn_id]
    response = state["output"] if state["state"] == "completed" else None
    if not isinstance(response, dict) or response.keys() != schema["properties"].keys():
        return None
    for key, properties in schema["properties"].items():
        if "enum" in properties and response[key] not in properties["enum"]:
            return None
    pick, why = response["pick"], response["why"]
    if type(pick) is not int or not isinstance(why, str) or not 1 <= len(why.strip()) <= 160:
        return None
    ref = options[topic][pick - 1] if pick else None
    observation = None
    if ref and response["inspect"] == "trace":
        observation = {"invoked_in": facts[ref]["invoked_in"][:6],
                       "observed_effects": sorted({row["event"] for row in facts[ref]["effect_paths"]})[:6]}
    return response | {"id": turn_id, "worker": worker, "round": round_index, "topic": topic,
                       "source": ref, "observation": observation, "shown": cite}


def select(floor, notes, facts):
    overrides = {role: set() for role in floor}
    for note in notes:
        role, ref = note["topic"], note["source"]
        if ref and ref != floor[role] and distinguishes(facts, floor[role], ref, invocations_only=True):
            overrides[role].add(ref)
    conflicts = sorted(role for role, refs in overrides.items() if len(refs) > 1)
    return floor | {role: next(iter(refs)) for role, refs in overrides.items() if len(refs) == 1}, conflicts


def summarize(notes, selected, correct, floor):
    by_id = {note["id"]: note for note in notes}
    cited = [note for note in notes if note["cite"] != "none"]
    retained = [note for note in notes if note["source"] == selected[note["topic"]]
                and note["source"] in correct[note["topic"]]]
    added = {}
    for note in retained:
        topic = note["topic"]
        if floor[topic] not in correct[topic]:
            added.setdefault(topic, {"worker": note["worker"], "note_id": note["id"], "peer_cite": note["cite"]})
    return {"publishing_agents": len({note["worker"] for note in notes}),
            "contributing_agents": len({note["worker"] for note in retained}),
            "first_proposers_of_correct_additions": added,
            "topics_reviewed": len({note["topic"] for note in notes}), "published_notes": len(notes),
            "unique_proposals": len({(note["topic"], note["source"]) for note in notes if note["source"]}),
            "trace_requests": sum(note["observation"] is not None for note in notes),
            "turns_exposed_to_peer_notes": sum(bool(note["shown"]) for note in notes),
            "peer_links": len(cited),
            "peer_disagreements": sum(note["pick"] != by_id[note["cite"]]["pick"] for note in cited),
            "peer_linked_correct_selections": sum(note["cite"] != "none" for note in retained)}


def run(state, mode, population, rounds, backend, *, profile=None, tokens=192, seconds=90, progress=False):
    started = monotonic()
    seed = profile["seed"] if profile else 29
    identity = {"mode": mode, "population": population, "rounds": rounds, "tokens_per_turn": tokens,
                "seconds_per_turn": seconds, "seed": seed, "profile": profile, "runtime_sha256": runtime_fingerprint(),
                "study_hashes": {path.name: lendline.sha(path.read_bytes()) for path in
                                 (Path(__file__), lendline.MANIFEST, lendline.CONTRACT, lendline.OBSERVATIONS,
                                  *(Path(fn.__code__.co_filename) for fn in (workload, collect, source_options,
                                                                            observe_boundaries, lendline.verify_report)))}}
    manifest = lendline.read(lendline.MANIFEST)
    case, = manifest["cases"]
    identity["snapshot_sha256"] = digest(snapshot(lendline.ROOT / case["repo"]))
    identity["judge_sha256"] = {name: lendline.sha(data) for name, data in
                                read_support(lendline.ROOT, manifest["support_files"]).items()}
    state.mkdir(mode=0o700, parents=True, exist_ok=True)
    marker = state / "inputs.private.json"
    if marker.exists() and lendline.read(marker) != identity:
        raise ValueError("Use a new state directory for changed inputs")
    if not marker.exists():
        lendline.write_new(marker, identity)
    files, support, commands, path, catalogue, options, floor = fixture(state, seed)
    public = lendline.read(state / "public.private.json")
    facts = public["facts"]
    setup_seconds = monotonic() - started
    kernel = Kernel(state / "turns.sqlite", backend, max_context_chars=16000, journal_dispatch=True)
    history = {row["id"] for row in kernel.dispatch_history()}
    for identity_key, attempt in kernel.results().items():
        if attempt["state"] == "running":
            kernel.transition(identity_key, "cancel" if identity_key in history else "recover")
    topics = list(catalogue)
    random.Random(seed).shuffle(topics)
    notes, latest = [], {}
    visibility_count = 0
    for round_index in range(rounds):
        for worker in range(population):
            step = round_index * population + worker
            turn_id = f"note-{step + 1:03d}"
            prior = latest.get(worker)
            topic = prior["next"] if prior else topics[worker * len(topics) // population]
            peers = visible_peers(notes, worker, round_index, topic, mode)
            visibility_count += len(peers)
            note = turn(kernel, turn_id, worker, round_index, topic, prior, peers, catalogue, options, facts,
                        seed + step, tokens, seconds)
            if note:
                kernel.record_finding(topic, lendline.sha(json.dumps(note, sort_keys=True).encode()), turn_id,
                                      "hypothesis", json.dumps(note))
                notes.append(note)
                latest[worker] = note
            if progress and ((step + 1) % 8 == 0 or (step + 1) % population == 0):
                print(f"{mode}: {step + 1}/{rounds * population} turns, {len(notes)} notes", file=sys.stderr, flush=True)
    resources = account(kernel.dispatch_history(), profile is not None)
    selected, conflicts = select(floor, notes, facts)
    # The independent judge is opened after every inference and the final selection.
    correct = judge_options(support["support/lendline_judge.py"])
    assessment = {}
    for name, result in (("floor", floor), ("final", selected)):
        document = public["scaffold"] | {"sources": public["scaffold"]["sources"] | result}
        lendline.write_new(state / f"{name}.private.json", document)
        assessment[name] = {"correct_roles": sorted(role for role, ref in result.items() if ref in correct[role]),
                            "judge": lendline.verify_report(path, files, document, commands)}
    for row in resources["dispatches"]:
        row["worker"] = (int(row["id"].split("-")[1]) - 1) % population
    valid_turns = Counter(note["worker"] for note in notes)
    resources["attempted_agents"] = len({row["worker"] for row in resources["dispatches"]})
    resources["completed_all_turns_agents"] = sum(count == rounds for count in valid_turns.values())
    report = identity | {"evidence": "fresh_cpu" if profile else "scripted_control",
                         "resident_model_instances": int(profile is not None), "serial_dispatch_concurrency": 1,
                         "public_evidence_sha256": lendline.sha((state / "public.private.json").read_bytes()),
                         "catalogue_sha256": lendline.sha(json.dumps(catalogue).encode()), "role_count": len(floor),
                         "setup_seconds": setup_seconds, "this_invocation_seconds": monotonic() - started,
                         "resources": resources, "outcomes": assessment, "selected_conflicts": conflicts,
                         "peer_note_exposures": visibility_count,
                         "valid_notes": [{key: value for key, value in note.items() if key != "why"} for note in notes],
                         "cooperation": summarize(notes, selected, correct, floor),
                         "max_topics_possible": min(rounds * population, len(floor))}
    lendline.write_new(state / "report.json", report)
    return report


class Scripted:
    def complete_structured(self, messages, limit, timeout, seed, schema):
        packet = json.loads(messages[-1]["content"])["inputs"]
        return Reply(json.dumps({"pick": packet["candidates"][0]["id"], "why": "Reading a candidate declaration.",
                                 "cite": packet["peer_notes"][0]["id"] if packet["peer_notes"] else "none",
                                 "inspect": "trace", "next": packet["topic"]}))


def checks(root):
    for mode in MODES:
        state = root / mode
        result = run(state, mode, 32, 2, Scripted())
        notes = result["valid_notes"]
        assert len(notes) == 64 and result["resources"]["attempted_agents"] == 32
        assert result["resources"]["inference_calls"] == 0
        cited = [note for note in notes if note["cite"] != "none"]
        assert bool(cited) == (mode != "private")
        assert any(note["round"] == 0 for note in cited) == (mode == "immediate")
        assert all(note["cite"] in note["shown"] for note in cited)
        assert len({note["worker"] for note in notes if note["round"] == 1}) == 32
        resumed = run(state, mode, 32, 2, None)
        assert resumed["valid_notes"] == notes and resumed["resources"] == result["resources"]
    return {"evidence": "scripted_controls", "modes": MODES, "population": 32, "turns_per_mode": 64}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check-controls", action="store_true")
    parser.add_argument("--state", type=Path)
    parser.add_argument("--mode", choices=MODES, default="immediate")
    parser.add_argument("--population", type=int, default=32)
    parser.add_argument("--rounds", type=int, default=2)
    parser.add_argument("--tokens-per-turn", type=int, default=192)
    parser.add_argument("--seconds-per-turn", type=int, default=90)
    parser.add_argument("--profile", type=Path)
    parser.add_argument("--weights", type=Path)
    args = parser.parse_args()
    if args.check_controls:
        with TemporaryDirectory(prefix="microforge-peer-controls-") as root:
            result = checks(Path(root))
    else:
        if not (args.state and args.profile and args.weights):
            parser.error("Provide a state directory, profile and pinned weights")
        if not (1 <= args.population <= 100 and args.rounds >= 2 and args.rounds * args.population <= 800
                and args.tokens_per_turn >= 128
                and args.seconds_per_turn > 0):
            parser.error("Choose 1–100 agents, 2 or more rounds, at most 800 turns, 128 or more tokens per turn, and a positive deadline")
        profile = lendline.read(args.profile)
        with args.weights.open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != profile["weight_sha256"]:
                parser.error("Weights differ from the declared digest")
        backend = LocalBackend(profile["endpoint"], profile["model"], profile["api"], profile["temperature"])
        result = run(args.state, args.mode, args.population, args.rounds, backend, profile=profile,
                     tokens=args.tokens_per_turn, seconds=args.seconds_per_turn, progress=True)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
