"""Verify authored body edits and public Lendline boundary observations."""

from pathlib import Path
# Keep historical direct-file entry points working alongside python -m.
if not __package__:
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))


import argparse
import ast
import json
import sys
import textwrap

from microforge.backend import LocalBackend
from microforge.bench import command_args, digest, read_support, runtime_fingerprint
from microforge.observations import Step
from microforge.symbol_edits import entry_call, function_body_span
from microforge.workspace import snapshot, verify

from research.expanded.declaration_edit_probe import apply
from research.expanded.lendline_evidence_probe import observe_boundaries
from research.expanded.public_python_trace import collect, distinguishes, evidence_for
from research.expanded.swarm_lendline import MANIFEST, ROOT
from research.expanded.symbol_edit_probe import count_tokens


def check_declaration(manifest, module, target, *, dependencies=(), tokenizer=None):
    suite = json.loads((ROOT / manifest).read_bytes())
    case, = suite["cases"]
    files = snapshot(ROOT / case["repo"])
    support = read_support(ROOT, suite["support_files"])
    reference = (ROOT / "references" / case["id"] / module).read_bytes()
    first, last, _ = function_body_span(reference, target)
    body = textwrap.dedent(b"".join(reference.splitlines(keepends=True)[first:last]).decode())
    declarations = [node for node in ast.parse(reference).body if getattr(node, "name", None) in dependencies]
    if dependencies:
        imports = [node for node in ast.parse(reference).body if isinstance(node, (ast.Import, ast.ImportFrom))]
        body = "\n".join(ast.unparse(node) for node in [*imports, *declarations]) + "\n\n" + body
    wire = json.dumps({"body": body})
    candidate = apply(files, digest(files), module, target, wire)
    results = {stage: verify(candidate, command_args(case[stage], ROOT, support), 30).status
               for stage in ("verify", "accept", "regression")}
    assert set(results.values()) == {"passed"}, (case["id"], results)
    return {"case": case["id"], "snapshot_sha256": digest(files), "target": f"{module}:{target}", "checks": results,
            "authored_reply_tokens": count_tokens(tokenizer, wire)}


def check_boundaries():
    suite = json.loads(MANIFEST.read_bytes())
    case, = suite["cases"]
    files = snapshot(ROOT / case["repo"])
    support = read_support(ROOT, suite["support_files"])
    report = json.loads((ROOT / "references" / case["id"] / "architecture.json").read_bytes())
    actual, evidence = observe_boundaries(files)
    launcher = "lendline/cli.py"
    entry, guard_line = entry_call(files[launcher][0])
    report["sources"]["entry"] = f"{launcher}:{entry}"
    report["boundaries"] = actual
    candidate = files | {"architecture.json": (json.dumps(report).encode(), 0o644)}
    results = {stage: verify(candidate, command_args(case[stage], ROOT, support), 30).status
               for stage in ("verify", "accept", "regression")}
    assert set(results.values()) == {"passed"}, (case["id"], results)
    return {"case": case["id"], "snapshot_sha256": digest(files), "checks": results,
            "independently_checked_observation_fields": sorted(actual), "main_guard_line": guard_line, "evidence": evidence}


def check_trace():
    source = b'''import os
import sys
from pathlib import Path

class Blueprint:
    marker = "definition"

def prepare():
    Path("stage.dat").write_text("sample")

def commit():
    os.replace("stage.dat", "result.dat")

def publish():
    prepare()
    commit()

if sys.argv[1] == "publish":
    publish()
'''
    command = (sys.executable, "-m", "probe_service")
    steps = [Step(name, (*command, name), 0, ()) for name in ("inspect", "publish")]
    refs = [f"probe_service.py:{name}" for name in ("prepare", "commit", "publish", "Blueprint")]
    facts = evidence_for(refs, collect({"probe_service.py": (source, 0o644)}, steps))
    prepare, commit, publish, blueprint = refs
    assert facts[prepare]["executed_in"] == facts[commit]["executed_in"] == ["publish"]
    assert facts[commit]["effect_paths"][0]["from_effect_to_caller"][:2] == (commit, publish)
    assert distinguishes(facts, prepare, commit) and not distinguishes(facts, commit, prepare)
    assert distinguishes(facts, prepare, blueprint) and not distinguishes(facts, prepare, blueprint, invocations_only=True)
    return {"effect": facts[commit]["effect_paths"][0]["event"], "shared_execution": True,
            "effect_distinguished": True, "definition_excluded_by_invocation_gate": True}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tokenizer", help="Loopback root URL of the llama.cpp tokenizer")
    parser.add_argument("--profile", type=Path)
    args = parser.parse_args()
    if bool(args.tokenizer) != bool(args.profile):
        parser.error("A tokenizer URL and profile must be supplied together")
    tokenizer = LocalBackend(args.tokenizer, "tokenizer", "openai") if args.tokenizer else None
    result = {"evidence": "authored_controls", "inference_calls": 0, "runtime_sha256": runtime_fingerprint(), "cases": [
        check_declaration("yard-simulation.json", "yard.py", "simulate", dependencies=("Machine",), tokenizer=tokenizer),
        check_declaration("rill-optimization.json", "rill.py", "connections", tokenizer=tokenizer),
        check_boundaries(),
    ]}
    result["public_trace"] = check_trace()
    if tokenizer:
        profile = json.loads(args.profile.read_bytes())
        result["tokenizer"] = {key: profile[key] for key in ("checkpoint", "quantization", "weight_sha256", "backend_revision")}
    print(json.dumps(result, indent=2))
