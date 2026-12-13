"""Evaluate persistent typed comprehension on the Lendline development task."""

import argparse
import hashlib
import json
import os
import sqlite3
from contextlib import closing
from dataclasses import replace
from pathlib import Path
from tempfile import NamedTemporaryFile, TemporaryDirectory
from time import monotonic

from microforge import observations, reporting, retrieval
from microforge.agent import Budget, run
from microforge.backend import LocalBackend, Replay
from microforge.bench import command_args, digest, read_support, runtime_fingerprint, total_known
from microforge.kernel import Agent, Kernel
from microforge.workspace import snapshot, verify


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1] / "benchmarks" / "expanded"
MANIFEST = ROOT / "lendline-architecture.json"
CONTRACT = HERE / "report_contracts" / "lendline-bound.json"
OBSERVATIONS = HERE / "observations" / "lendline-trace.json"
SOURCE_GROUPS = (
    ("intake", (0, 1, 2, 3), 2200, 275),
    ("transactions", (4, 5, 6, 7), 2200, 275),
    ("state", (6, 8, 9, 10, 11, 12, 13), 3350, 450),
)
SYNTHESIS_TOKENS = 700
BUDGET = Budget(attempts=6, context_chars=11500, output_tokens=2200, seconds=1200, check_seconds=30)
BOUNDARY_OPTIONS = {
    "same_event": ("skipped", "rejected"), "changed_event": ("skipped", "rejected"),
    "failed_batch": ("partial-write", "rolled-back", "committed"),
    "failed_projection": ("partial-write", "rolled-back", "committed"),
    "lease_expiry": ("before-action", "after-action"),
}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def write_new(path, data):
    with NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        temporary = Path(stream.name)
        try:
            stream.write((json.dumps(data, indent=2) + "\n").encode())
            stream.flush()
            os.fsync(stream.fileno())
            stream.close()
            os.replace(temporary, path)
        finally:
            temporary.unlink(missing_ok=True)


def object_schema(fields):
    return {"type": "object", "properties": fields, "required": list(fields), "additionalProperties": False}


def part_schema(part):
    return object_schema({name: {"type": "string"} for name in part.fields})


class ConstrainedReport:
    """Request the same typed string fields for the single-agent control."""

    def __init__(self, backend, parts):
        self.backend = backend
        self.schemas = {name: part_schema(part) for name, part in parts.items() if part.bindings is None}

    def complete(self, messages, limit, timeout, seed):
        section = messages[-1]["content"].partition("\n\nSection: ")[2].partition("\n")[0]
        return self.backend.complete_structured(messages, limit, timeout, seed, self.schemas[section])


def specialist_contracts(parts, *, continue_boundaries=False):
    sources = parts["sources"]
    names = list(sources.fields)
    specialists = [("purpose", replace(parts["purpose"], context_chars=750, output_tokens=150))]
    for role, positions, chars, tokens in SOURCE_GROUPS:
        specialists.append(("sources", replace(sources, name=role, context_chars=chars, output_tokens=tokens,
                                                fields={names[i]: sources.fields[names[i]] for i in positions},
                                                focus=tuple(sources.focus[i] for i in positions))))
    boundary = replace(parts["boundaries"], context_chars=1900, output_tokens=350)
    if continue_boundaries:
        boundary = replace(boundary, name="boundaries-enum", output_tokens=128)
    specialists.append(("boundaries", boundary))
    if (sum(specialist.context_chars for _, specialist in specialists) + parts["trace"].context_chars > BUDGET.context_chars
            or sum(specialist.output_tokens for _, specialist in specialists) + SYNTHESIS_TOKENS > BUDGET.output_tokens):
        raise ValueError("The study exceeds its shared source or generation allowance")
    return specialists


def qualified_symbols(files):
    references = {}
    for path, (data, _) in files.items():
        if path.endswith(".py"):
            references.update((f"{path}:{name}", (path, line))
                              for name, line, _ in retrieval.python_symbols(data.decode("utf-8")))
    return references


def verify_report(path, files, document, commands):
    started = monotonic()
    candidate = files | {path: ((json.dumps(document, indent=2) + "\n").encode(), 0o644)}
    checked = verify(candidate, commands["verify"], BUDGET.check_seconds).status
    accepted = verify(candidate, commands["accept"], BUDGET.check_seconds).status if checked == "passed" else None
    preserved = verify(candidate, commands["regression"], BUDGET.check_seconds).status if accepted else None
    return {"public": checked, "acceptance": accepted, "regression": preserved,
            "success": accepted == preserved == "passed", "seconds": monotonic() - started}


def dispatch(kernel, seconds, seed):
    history = kernel.dispatch_history()
    committed = sum(event["reserved_tokens"] for event in history)
    if committed < BUDGET.output_tokens and seconds > 0:
        kernel.dispatch(tokens=BUDGET.output_tokens - committed, seconds=seconds, seed=seed + len(history))


def swarm(state, backend, profile, files, path, parts, task, commands, source_identity, *, continue_boundaries=False):
    started = monotonic()
    deadline = started + BUDGET.seconds
    kernel = Kernel(state / "agents.sqlite", backend, max_context_chars=8000, journal_dispatch=True)
    for identity, result in kernel.results().items():
        if result["state"] == "running":
            kernel.transition(identity, "recover")
    plan_path = state / "trace.private.json"
    if not plan_path.exists():
        plan = observations.parse(read(OBSERVATIONS), BUDGET.context_chars)
        text, metrics = observations.collect(files, replace(plan, chars=parts["trace"].context_chars), deadline)
        write_new(plan_path, {"record": reporting.bind(parts["trace"], text), "metrics": metrics})
    trace = read(plan_path)
    specialists = specialist_contracts(parts, continue_boundaries=continue_boundaries)
    selected = {}
    index = retrieval.SectionIndex(files)
    seen = kernel.results()
    for order, (_, part) in enumerate(specialists):
        selected[part.name] = retrieval.focused_sections(index, part.objective, part.focus, part.context_chars)
        if part.name not in seen:
            schema = part_schema(part)
            if part.name == "boundaries-enum":
                schema = object_schema({key: {"type": "string", "enum": values} for key, values in BOUNDARY_OPTIONS.items()})
            kernel.add(Agent(part.name, "architecture specialist", part.objective,
                             {"assignment": task, "fields": list(part.fields),
                              "evidence": "".join(section.render() for section in selected[part.name])},
                             priority=-order, max_tokens=part.output_tokens, max_seconds=BUDGET.seconds,
                             output_schema=schema))
    if "synthesis" not in seen:
        dispatch(kernel, deadline - monotonic(), profile["seed"])
    states = kernel.results()
    facts = {}
    rejected = {}
    references = qualified_symbols(files)
    ready = []
    for group, part in specialists:
        if states[part.name]["state"] != "completed":
            rejected[part.name] = states[part.name]["state"]
            continue
        try:
            output = reporting.validate_fields(part, states[part.name]["output"])
        except ValueError:
            rejected[part.name] = "invalid_fields"
            continue
        ready.append(part.name)
        for field, value in output.items():
            reference = references.get(value) if group == "sources" else None
            visible = bool(reference and any(section.path == reference[0] and section.first <= reference[1] <= section.last
                                             for section in selected[part.name]))
            key = f"{group}.{field}"
            evidence = {"value": value, "snapshot": source_identity, "location_exists": bool(reference),
                        "location_in_excerpts": visible}
            # Syntactic reference checks verify the location only. The role remains a hypothesis.
            kernel.record_finding(key, sha(value.encode()), part.name, "hypothesis", json.dumps(evidence))
            facts.setdefault(group, {}).setdefault(field, []).append(value)

    def evaluate(document, name):
        try:
            for group in ("purpose", "sources", "boundaries"):
                reporting.validate_fields(parts[group], document[group])
        except (KeyError, ValueError):
            return {"failure": "incomplete_report", "success": False}
        if any(value not in references for value in document["sources"].values()):
            return {"failure": "unknown_source_reference", "success": False}
        artifact = state / f"{name}.private.json"
        if not artifact.exists():
            write_new(artifact, document | {"trace": trace["record"]})
        return verify_report(path, files, document | {"trace": trace["record"]}, commands)

    direct = {group: {field: values[0] for field, values in entries.items()} for group, entries in facts.items()}
    direct_result = evaluate(direct, "aggregate")
    if "synthesis" not in states and len(ready) == len(specialists):
        kinds = {role.name: group for group, role in specialists}
        kernel.add(Agent("synthesis", "architecture synthesizer",
                         "Assemble purpose, sources, and boundaries from dependency findings. Compare disagreements. "
                         "Use the supplied field values and retain every requested field. The trace is bound separately.",
                         {"finding_sections": kinds}, tuple(ready), max_tokens=SYNTHESIS_TOKENS, max_seconds=BUDGET.seconds,
                         output_schema=object_schema({key: part_schema(parts[key]) for key in direct})))
    dispatch(kernel, deadline - monotonic(), profile["seed"])
    states = kernel.results()
    synthesis = states.get("synthesis", {})
    merged = {"success": False, "failure": synthesis.get("state", "missing_specialists")}
    if synthesis.get("state") == "completed":
        merged = evaluate(synthesis["output"], "synthesis")
    accepted = synthesis["output"] if merged["success"] else direct if direct_result["success"] else {}
    for group, fields in accepted.items():
        for field, value in fields.items():
            key = f"{group}.{field}"
            signature = sha(value.encode())
            for finding in kernel.findings(key)["records"]:
                if finding["digest"] == signature:
                    kernel.record_finding(key, signature, finding["agent"], "verified", finding["evidence"])
    events = kernel.dispatch_history()
    finding_statuses = [finding["status"] for group, values in facts.items() for field in values
                        for finding in kernel.findings(f"{group}.{field}")["records"]]
    return {"registered_agents": len(states), "activated_agents": len({event["id"] for event in events}),
            "backend_instances": 1, "simultaneous_inference_limit": 1, "dispatch": events,
            "input_tokens": total_known(event["input_tokens"] for event in events),
            "output_tokens": total_known(event["output_tokens"] for event in events),
            "processed_input_tokens": total_known(event.get("processed_input_tokens") for event in events),
            "observations": trace["metrics"], "specialist_failures": rejected,
            "verified_findings": finding_statuses.count("verified"), "hypotheses": finding_statuses.count("hypothesis"),
            "conflicting_fields": [f"{group}.{field}" for group, values in facts.items()
                                   for field, candidates in values.items() if len(set(candidates)) > 1],
            "aggregation": direct_result, "synthesis": merged, "invocation_seconds": monotonic() - started}


def carry_forward(state, previous, identity):
    original = read(previous / "inputs.private.json")
    invariants = ("profile", "budget", "snapshot_sha256", "manifest_sha256", "judge_sha256", "contract_sha256",
                  "observations_sha256")
    if any(original.get(key) != identity[key] for key in invariants):
        raise ValueError("The source study must share the profile, contract, snapshot, and judges")
    if state.resolve() == previous.resolve():
        raise ValueError("The diagnostic continuation needs a separate output directory")
    path = previous / "agents.sqlite"
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as before:
        records = [json.loads(finished or started) for started, finished in before.execute(
            "SELECT started, finished FROM dispatch_log ORDER BY sequence")]
        counts = dict(before.execute("SELECT id,state FROM agents"))
        if (len(records) != 5 or counts != {"purpose": "completed", "intake": "completed", "transactions": "completed",
                                            "state": "completed", "boundaries": "failed"}
                or records[-1].get("finish_reason") != "length"):
            raise ValueError("Expected four completed findings and the original boundary length stop")
    return {"source_inputs_sha256": sha((previous / "inputs.private.json").read_bytes()),
            "source_dispatch_sha256": sha(json.dumps(records, sort_keys=True).encode()),
            "source_runtime_sha256": original["runtime_sha256"], "source_runner_sha256": original["runner_sha256"],
            "retained_specialists": 4, "source_inference_calls": len(records),
            "source_output_tokens": total_known(record["output_tokens"] for record in records)}


def experiment(state, profile, previous=None):
    raw = MANIFEST.read_bytes()
    manifest = json.loads(raw)
    case, = manifest["cases"]
    files = snapshot(ROOT / case["repo"])
    support = read_support(ROOT, manifest["support_files"])
    commands = {name: command_args(case[name], ROOT, support) for name in ("verify", "accept", "regression")}
    contract = read(CONTRACT)
    path, definitions = reporting.parse(contract, BUDGET)
    parts = {part.name: part for part in definitions}
    profile = profile or {"evidence": "mock", "seed": 29}
    identity = {"profile": profile, "budget": vars(BUDGET), "snapshot_sha256": digest(files), "manifest_sha256": sha(raw),
                "judge_sha256": {path: sha(data) for path, data in support.items()}, "contract_sha256": sha(CONTRACT.read_bytes()),
                "observations_sha256": sha(OBSERVATIONS.read_bytes()), "runtime_sha256": runtime_fingerprint(),
                "runner_sha256": sha(Path(__file__).read_bytes())}
    if previous is not None:
        identity["continuation"] = carry_forward(state, previous, identity)
    state.mkdir(parents=True, exist_ok=True, mode=0o700)
    marker = state / "inputs.private.json"
    if marker.exists() and read(marker) != identity:
        raise ValueError("The swarm's snapshot, configuration, or runtime changed")
    if not marker.exists():
        write_new(marker, identity)
    if previous is not None:
        if not (state / "agents.sqlite").exists():
            with closing(sqlite3.connect((previous / "agents.sqlite").resolve().as_uri() + "?mode=ro", uri=True)) as source:
                with NamedTemporaryFile(dir=state, delete=False) as stream:
                    database = Path(stream.name)
                try:
                    with closing(sqlite3.connect(database)) as target:
                        source.backup(target)
                    os.replace(database, state / "agents.sqlite")
                finally:
                    database.unlink(missing_ok=True)
        if not (state / "trace.private.json").exists():
            write_new(state / "trace.private.json", read(previous / "trace.private.json"))
    if profile["evidence"] == "mock":
        reference = read(ROOT / "references" / case["id"] / path)
        replies = [{name: reference[group][name] for name in part.fields} for group, part in specialist_contracts(parts)]
        replies.append({name: reference[name] for name in ("purpose", "sources", "boundaries")})
        backend = Replay({"text": json.dumps(reply)} for reply in replies)
    else:
        backend = LocalBackend(profile["endpoint"], profile["model"], profile["api"], profile["temperature"])
        baseline_path = (previous or state) / "iterative.private.json"
        if not baseline_path.exists():
            # Compare the same global source and token allowances with coarser single-agent retrieval.
            limits = {"purpose": (750, 150), "sources": (7750, 1700), "boundaries": (1900, 350)}
            for section in contract["sections"]:
                if section["name"] in limits:
                    section["context_chars"], section["output_tokens"] = limits[section["name"]]
            result = run(files, case["task"], ConstrainedReport(backend, parts), commands["verify"],
                         "structured-report", BUDGET, profile["seed"], artifacts=[path],
                         report_contract=contract, observation_plan=read(OBSERVATIONS))
            baseline = {"status": result.status, "events": result.events, "seconds": result.elapsed_seconds}
            if path in result.changed:
                baseline["result"] = verify_report(path, files, json.loads(result.changed[path][0]), commands)
            write_new(baseline_path, baseline)
        identity["iterative_control"] = read(baseline_path)
    result = swarm(state, backend, profile, files, path, parts, case["task"], commands, identity["snapshot_sha256"],
                   continue_boundaries=previous is not None)
    return identity | result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", type=Path)
    parser.add_argument("--state", type=Path)
    parser.add_argument("--weights", type=Path)
    parser.add_argument("--continue-boundaries", type=Path, help="Recheck the boundary role from a saved live swarm study")
    args = parser.parse_args()
    profile = read(args.profile) if args.profile else None
    if args.continue_boundaries and not profile:
        parser.error("A diagnostic continuation requires a live profile")
    if profile:
        if not args.state or not args.weights or profile.get("evidence") not in ("cpu", "deployment"):
            parser.error("Live profiles require a persistent state directory and pinned weights")
        with args.weights.open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != profile["weight_sha256"]:
                parser.error("Model weights differ from the declared digest")
    if args.state:
        result = experiment(args.state, profile, args.continue_boundaries)
    else:
        with TemporaryDirectory() as tmp:
            result = experiment(Path(tmp), None)
        if not (result["aggregation"]["success"] and result["synthesis"]["success"]):
            raise SystemExit("The authored mock failed full integration checks")
    print(json.dumps(result, indent=2))
