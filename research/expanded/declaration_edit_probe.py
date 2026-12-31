"""Evaluate a supplied Python function target with an optional public algorithm outline."""

from pathlib import Path
# Keep historical direct-file entry points working alongside python -m.
if not __package__:
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))


import argparse
import hashlib
import json
from time import monotonic

from microforge import retrieval, scaffold
from microforge.agent import Run, infer
from microforge.backend import LocalBackend
from microforge.bench import command_args, digest, read_support, runtime_fingerprint
from microforge.structured_edits import unique_fields
from microforge.symbol_edits import function_body_span, replace_function_body
from microforge.workspace import safe_path, snapshot, verify

from research.expanded.swarm_lendline import write_new


SYSTEM = r"""Implement the requested Python function body. The runtime supplies its signature.
Return one JSON object with a single string field named body. Escape line breaks.
The body may use local imports and local helpers. It contains executable statements
for the supplied signature. Preserve the interfaces and return values in the task.
Use the public requirements as authority. Keep the implementation concise.
For example, {"body":"total = sum(values)\nreturn total"}.
"""
SCHEMA = {"type": "object", "properties": {"body": {"type": "string"}},
          "required": ["body"], "additionalProperties": False}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def apply(files, revision, path, name, response):
    if revision != digest(files):
        raise ValueError("Function target belongs to a different snapshot")
    decoded = json.loads(response, object_pairs_hook=unique_fields)
    if not isinstance(decoded, dict) or decoded.keys() != {"body"} or not isinstance(decoded["body"], str):
        raise ValueError("Expected a JSON object with a body string")
    original, mode = files[path]
    changed = replace_function_body(original, name, decoded["body"])
    if original == changed:
        raise ValueError("The body edit made no changes")
    return files | {path: (changed, mode)}


def study(manifest, path, name, profile, notes, cases, output):
    suite = json.loads(manifest.read_bytes())
    case, = suite["cases"]
    root = manifest.parent
    files = snapshot(root / case["repo"])
    support = read_support(root, suite["support_files"])
    target, symbol = safe_path(path), name
    function_body_span(files[target][0], symbol)
    checks = {phase: command_args(case[phase], root, support) for phase in ("verify", "accept", "regression")}
    identity = {"case": case["id"], "target": f"{target}:{symbol}", "snapshot_sha256": digest(files),
                "runtime_sha256": runtime_fingerprint(), "runner_sha256": sha(Path(__file__).read_bytes()),
                "manifest_sha256": sha(manifest.read_bytes()), "profile": profile, "arms": cases,
                "support_sha256": {key: sha(data) for key, data in support.items()},
                "note_sha256": sha(notes.encode()) if notes else None}
    output.mkdir(parents=True, exist_ok=True, mode=0o700)
    marker = output / "inputs.private.json"
    if marker.exists():
        if json.loads(marker.read_bytes()) != identity:
            raise ValueError("The experiment no longer matches the frozen inputs")
    else:
        write_new(marker, identity)
    budget = profile["budget"]
    module = files[target][0].decode()
    if len(module) > budget["context_chars"]:
        raise ValueError("The pilot requires the target module to fit inside its context budget")
    context = retrieval.section_context({key: value for key, value in files.items() if key != target},
                                        case["task"], budget["context_chars"] - len(module))
    preflight = verify(files, checks["verify"], budget["check_seconds"])
    prompt = (f"Task: {case['task']}\nTarget: {target}:{symbol}\n"
              f"The full existing module follows:\n{module}\nRelevant excerpts:{context}\n"
              f"Public verification before the edit ({preflight.status}):\n{scaffold.diagnostic(preflight.output)}")
    backend = LocalBackend(profile["endpoint"], profile["model"], profile["api"], profile["temperature"])
    for arm in cases:
        result_path = output / f"{arm}.private.json"
        if result_path.exists():
            print(json.dumps({"arm": arm, "resumed": True}), flush=True)
            continue
        started = monotonic()
        ledger = output / f"{arm}.started.private.json"
        if not ledger.exists():
            write_new(ledger, {"arm": arm, "reserved_tokens": budget["output_tokens"]})
        reply_path = output / f"{arm}.reply.private.json"
        if reply_path.exists():
            saved = json.loads(reply_path.read_bytes())
            event, text = saved["attempt"], saved["text"]
        else:
            request = prompt + ("\nAlgorithm outline:\n" + notes if arm == "outline" else "")
            run = Run()
            reply, event = infer(backend, run, SYSTEM, request, budget["output_tokens"], budget["seconds"],
                                 profile["seed"], "function_body", schema=SCHEMA)
            text = reply.text if reply else None
            write_new(reply_path, {"attempt": event, "text": text})
        row = {"arm": arm, "attempt": event, "success": False}
        if text is not None:
            try:
                candidate = apply(files, identity["snapshot_sha256"], target, symbol, text)
            except json.JSONDecodeError:
                row["failure"] = ("incomplete_generation" if event.get("finish_reason") == "length"
                                  else "invalid_response_syntax")
            except (SyntaxError, ValueError) as exc:
                row.update(failure="invalid_body", detail=str(exc))
            else:
                for phase, command in checks.items():
                    result = verify(candidate, command, budget["check_seconds"])
                    row[phase] = result.status
                    if result.status != "passed":
                        row[f"{phase}_detail"] = result.output
                row["success"] = all(row[phase] == "passed" for phase in checks)
        else:
            row["failure"] = event.get("failure_stage", event.get("status"))
        row["active_seconds"] = monotonic() - started
        write_new(result_path, row)
        print(json.dumps({"arm": arm, "tokens": event["output_tokens"], "success": row["success"]}), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("target", help="Existing path.py:function")
    parser.add_argument("--profile", type=Path, required=True)
    parser.add_argument("--weights", type=Path, required=True)
    parser.add_argument("--outline", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    profile = json.loads(args.profile.read_bytes())
    with args.weights.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != profile["weight_sha256"]:
            parser.error("Model weights differ from the declared digest")
    path, _, name = args.target.rpartition(":")
    study(args.manifest.resolve(), path, name, profile, args.outline.read_text(), ["target", "outline"], args.output)
