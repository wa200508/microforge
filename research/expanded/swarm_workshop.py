"""Run a supplied-decomposition Workshop arm on one virtual-agent backend."""

import argparse
import ast
import json
import sys
import tempfile
from dataclasses import replace
from hashlib import sha256
from pathlib import Path
from time import monotonic

from microforge import scaffold
from microforge.backend import LocalBackend, Replay
from microforge.bench import command_args, digest, read_support, runtime_fingerprint, total_known
from microforge.kernel import Agent, Kernel
from microforge.workspace import parse_edits, parse_json, safe_path, snapshot, verify

ROOT = Path(__file__).resolve().parents[2]
BENCH = ROOT / "benchmarks/expanded"
PLAN = BENCH / "decomposition/workshop-supplied.json"
CASE = BENCH / "workshop-mrp.json"
COMPONENTS = {
    "storage": """from workshop import store
from contextlib import closing
with closing(store.connect(':memory:')) as db:
    assert db.execute('PRAGMA foreign_keys').fetchone()[0] == 1
    db.execute('CREATE TABLE example(n)')
    try:
        with store.transaction(db):
            assert db.in_transaction
            db.execute('INSERT INTO example VALUES (42)')
            raise ValueError('rollback')
    except ValueError:
        pass
    assert db.execute('SELECT COUNT(*) FROM example').fetchone()[0] == 0
    with store.transaction(db):
        db.execute('INSERT INTO example VALUES (7)')
    assert db.execute('SELECT n FROM example').fetchone()[0] == 7
""",
    "planning": """from workshop import service, store
from contextlib import closing
with closing(store.connect(':memory:')) as db, store.transaction(db):
    service.item(db, id='a', kind='raw')
    service.item(db, id='b', kind='assembly')
    service.bom(db, item='b', parts={'a': 2})
    assert service.explode(db, item='b', qty=3) == {'raw': {'a': 6}}
    service.work(db, id='w', item='b', qty=2)
    try:
        service.reserve(db, id='w')
    except ValueError:
        pass
    else:
        raise AssertionError('reserved unavailable stock')
    assert service.order(db, id='w')['status'] == 'planned'
    assert service.stock(db, item='a')['reserved'] == 0
""",
}


class Artifacts:
    """Keep generated source out of subsequent dependency messages."""

    def __init__(self, backend, starting, wire_format):
        self.backend = backend
        self.starting = starting
        self.artifacts = {}
        self.stages = {}
        self.wire_format = wire_format

    def complete(self, messages, limit, timeout, seed):
        assignment = json.loads(messages[-1]["content"])["inputs"]["assignment"]
        started = monotonic()
        event = self.stages[assignment] = {"phase": "inference"}
        if self.wire_format == "blocks":
            messages = [{"role": "system", "content": scaffold.SYSTEM}, *messages[1:]]
        reply = self.backend.complete(messages, limit, timeout, seed)
        event.update(phase="artifact_validation", inference_seconds=monotonic() - started,
                     input_tokens=reply.input_tokens, output_tokens=reply.output_tokens,
                     processed_input_tokens=reply.processed_input_tokens, prompt_seconds=reply.prompt_seconds)
        if reply.output_tokens is not None and reply.output_tokens > limit:
            raise ValueError("Artifact generation exceeded token limit")
        if self.wire_format == "blocks":
            edits = parse_edits(scaffold.file_edits(reply.text, {}, set()), {})
            outputs = {path: data.decode() for path, (data, _) in edits.items()}
        else:
            output = parse_json(reply.text)
            if not isinstance(output, dict) or output.keys() != {"files"} or not isinstance(output["files"], dict):
                raise ValueError("Expected one files mapping")
            outputs = output["files"]
        expected = json.loads(messages[-1]["content"])["inputs"]["paths"]
        if outputs.keys() != set(expected):
            raise ValueError("Artifact paths differ from the assigned files")
        candidate = {}
        for name, text in outputs.items():
            safe_path(name)
            if not isinstance(text, str) or not text or len(text.encode()) > 64_000 or "\x00" in text:
                raise ValueError("Invalid source artifact")
            try:
                ast.parse(text, filename=name)
            except SyntaxError as exc:
                raise ValueError(f"Invalid Python: {name}") from exc
            if name in self.artifacts or name in self.starting:
                raise ValueError("Artifact conflicts with an existing file")
            candidate[name] = (text.encode(), 0o644)
        argv = ([sys.executable, "-c", COMPONENTS[assignment]] if assignment in COMPONENTS
                else [sys.executable, "smoke.py"])
        remaining = timeout - (monotonic() - started)
        if remaining <= 0:
            raise ValueError("No time remains for component verification")
        verified_at = monotonic()
        event["phase"] = "component_verification"
        result = verify(self.starting | self.artifacts | candidate, argv, min(remaining, 25))
        event.update(component=result.status, verification_seconds=monotonic() - verified_at)
        if result.status != "passed":
            raise ValueError(f"Component verification {result.status}: {result.output[-380:]}")
        event["phase"] = "completed"
        self.artifacts.update(candidate)
        receipt = {name: sha256(data).hexdigest() for name, (data, _) in candidate.items()}
        return replace(reply, text=json.dumps({"paths": receipt, "component_verification": result.status}))


def experiment(args):
    raw = CASE.read_bytes()
    suite = json.loads(raw)
    case = suite["cases"][0]
    initial = snapshot(BENCH / case["repo"])
    plan_raw = PLAN.read_bytes()
    plan = json.loads(plan_raw)
    support = read_support(BENCH, suite["support_files"])
    tokens = sum(component["max_tokens"] for component in plan)
    if args.evidence == "mock":
        source = BENCH / "references/workshop-mrp"
        replies = []
        for item in plan:
            files = {name: (source / name).read_text(encoding="utf-8") for name in item["files"]}
            text = ("".join(f"<<<FILE {name}>>>\n{body}<<<END>>>\n" for name, body in files.items())
                    if args.artifact_format == "blocks" else json.dumps({"files": files}))
            replies.append({"text": text})
        backend = Replay(replies)
    else:
        backend = LocalBackend(args.endpoint, args.model, "openai", args.temperature)
    wrapped = Artifacts(backend, initial, args.artifact_format)
    instruction = ("Return each assigned file as a complete FILE block." if args.artifact_format == "blocks"
                   else 'Return {"files":{"relative.py":"full source"}}.')
    start = monotonic()
    with tempfile.TemporaryDirectory(prefix="workshop-swarm-") as tmp:
        kernel = Kernel(Path(tmp) / "kernel.sqlite", wrapped, max_context_chars=12000)
        for component in plan:
            kernel.add(Agent(
                component["id"], "implementation",
                "Implement only the assigned files. " + instruction,
                {"assignment": component["id"], "paths": component["files"],
                 "contract": component["contract"],
                 "requirements": initial["REQUIREMENTS.md"][0].decode()},
                tuple(component["depends"]), max_tokens=component["max_tokens"], max_seconds=args.seconds,
            ))
        for index in range(args.population - len(plan)):
            identity = f"standby-{index:03d}"
            kernel.add(Agent(identity, "standby", "Await an assignment.", max_tokens=8))
            kernel.transition(identity, "suspend")
        dispatch = kernel.dispatch(tokens=tokens, seconds=args.seconds, seed=args.seed)
        states = kernel.results()
    assembled = len(wrapped.stages) == len(plan) and all(states[item["id"]]["state"] == "completed" for item in plan)
    integration = {}
    for phase in ("accept", "regression"):
        checked_at = monotonic()
        verdict = (verify(initial | wrapped.artifacts, command_args(case[phase], BENCH, support), 35)
                   if assembled else None)
        integration[phase] = {"status": verdict.status, "seconds": monotonic() - checked_at} if verdict else None
    events = [{key: value for key, value in event.items() if key != "error"} for event in dispatch]
    provenance = {}
    if args.provenance:
        profile = json.loads(args.provenance.read_bytes())
        provenance = {key: profile[key] for key in ("checkpoint", "weight_sha256", "backend_revision", "quantization")}
    return {
        "evidence": "mock_authored_reference" if args.evidence == "mock" else args.evidence,
        "architecture": "supplied-decomposition", "artifact_format": args.artifact_format,
        "registered_agents": len(states),
        "activated_agents": len(dispatch), "backend_instances": 1, "max_inference_concurrency": 1,
        "model": args.model, "seed": args.seed, "temperature": args.temperature,
        **provenance,
        "token_budget": tokens, "elapsed_seconds": monotonic() - start,
        "model_input_tokens": total_known(row.get("input_tokens") for row in wrapped.stages.values()),
        "model_output_tokens": total_known(row.get("output_tokens") for row in wrapped.stages.values()),
        "runtime_sha256": runtime_fingerprint(), "plan_sha256": sha256(plan_raw).hexdigest(),
        "manifest_sha256": sha256(raw).hexdigest(), "snapshot_sha256": digest(initial),
        "judge_sha256": {name: sha256(body).hexdigest() for name, body in support.items()},
        "components": wrapped.stages, "dispatch": events, "integration": integration,
        "success": assembled and all(value["status"] == "passed" for value in integration.values()),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence", choices=("mock", "cpu", "deployment"), required=True)
    parser.add_argument("--population", type=int, default=3)
    parser.add_argument("--seed", type=int, default=29)
    parser.add_argument("--seconds", type=float, default=720)
    parser.add_argument("--temperature", type=float, default=0.35)
    parser.add_argument("--endpoint")
    parser.add_argument("--model")
    parser.add_argument("--provenance", type=Path, help="Model and backend metadata in a run-matrix profile")
    parser.add_argument("--artifact-format", choices=("json", "blocks"), default="json")
    args = parser.parse_args()
    if not 3 <= args.population <= 100:
        parser.error("Expected 3 to 100 registered agents")
    if args.evidence != "mock" and (not args.endpoint or not args.model or not args.provenance):
        parser.error("Live experiments require an endpoint, model and provenance")
    if not 0 < args.seconds:
        parser.error("Expected a positive time budget")
    result = experiment(args)
    print(json.dumps(result, indent=2))
    if args.evidence == "mock" and not result["success"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
