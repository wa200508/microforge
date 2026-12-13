"""Compare full-file and declaration encodings of authored candidate changes."""

import argparse
import ast
import hashlib
import json
import urllib.request
from pathlib import Path

from microforge.agent import Budget, run
from microforge.backend import LocalBackend, Replay
from microforge.bench import command_args, digest, read_support, runtime_fingerprint
from microforge.symbol_edits import DECLARATIONS
from microforge.workspace import snapshot, verify


ROOT = Path(__file__).resolve().parents[2] / "benchmarks" / "expanded"
CASES = (("relay-plugins.json", "relay.py"), ("quarry-recovery.json", "quarry.py"),
         ("rill-optimization.json", "rill.py"))


def sha(data):
    return hashlib.sha256(data).hexdigest()


def declarations(tree):
    items = [node for node in tree.body if isinstance(node, DECLARATIONS)]
    result = {node.name: node for node in items}
    if len(result) != len(items):
        raise ValueError("Ambiguous authored declaration names")
    return result


def symbolic_response(name, starting, authored):
    old, new = ast.parse(starting), ast.parse(authored)
    previous, desired = declarations(old), declarations(new)
    if previous.keys() - desired.keys():
        raise ValueError("The declaration encoding does not remove existing symbols")
    existing = {ast.dump(node) for node in old.body if isinstance(node, (ast.Import, ast.ImportFrom))}
    imports = [ast.unparse(node) for node in new.body if isinstance(node, (ast.Import, ast.ImportFrom))
               and ast.dump(node) not in existing]
    lines = authored.splitlines()
    blocks = []
    fragments = []
    for identity, declaration in desired.items():
        if identity in previous and ast.dump(previous[identity]) == ast.dump(declaration):
            continue
        beginning = min([declaration.lineno, *(node.lineno for node in declaration.decorator_list)])
        body = lines[beginning - 1:declaration.end_lineno]
        if not blocks:
            body = imports + body
        fragment = "\n".join(body)
        fragments.append(fragment)
        blocks.append(f"<<<PYTHON {name}:{identity}>>>\n{fragment}\n<<<END>>>\n")
    if not blocks:
        raise ValueError("No authored declaration changes")
    combined = "\n\n".join(fragments)
    return "".join(blocks), f"<<<PYTHON {name}>>>\n{combined}\n<<<END>>>\n", len(blocks)


def count_tokens(backend, text):
    if backend is None:
        return None
    request = urllib.request.Request(backend.endpoint + "/tokenize",
                                     json.dumps({"content": text, "add_special": False}).encode(),
                                     {"Content-Type": "application/json"})
    with backend.opener.open(request, timeout=10) as answer:
        return len(json.load(answer)["tokens"])


def compare(tokenizer):
    rows = []
    for filename, module in CASES:
        manifest = (ROOT / filename).read_bytes()
        suite = json.loads(manifest)
        case, = suite["cases"]
        files = snapshot(ROOT / case["repo"])
        support = read_support(ROOT, suite["support_files"])
        authored = (ROOT / "references" / case["id"] / module).read_text(encoding="utf-8")
        standalone = f"<<<FILE {module}>>>\n{authored.rstrip()}\n<<<END>>>\n"
        symbol_text, fragment, count = symbolic_response(module, files[module][0].decode("utf-8"), authored)
        public, accept, regression = (command_args(case[name], ROOT, support)
                                      for name in ("verify", "accept", "regression"))
        for encoding, strategy, reply in (("whole-file", "indexed-repair", standalone),
                                          ("named-declarations", "symbols", symbol_text),
                                          ("module-fragment", "symbols", fragment)):
            result = run(files, case["task"], Replay([{"text": reply}]), public, strategy,
                         Budget(attempts=1, context_chars=16000, output_tokens=4096))
            candidate = files | result.changed
            passed = verify(candidate, accept, 30).status if result.changed else None
            preserved = verify(candidate, regression, 30).status if result.changed else None
            if (result.status, passed, preserved) != ("passed", "passed", "passed"):
                raise ValueError(f"Authored encoding failed on {case['id']}: {strategy} {result.status} {passed} {preserved}")
            rows.append({
                "case": case["id"], "strategy": strategy, "encoding": encoding, "snapshot_sha256": digest(files),
                "manifest_sha256": sha(manifest), "judge_sha256": {key: sha(data) for key, data in support.items()},
                "reply_bytes": len(reply.encode()), "tokenized_reply_tokens": count_tokens(tokenizer, reply),
                "declaration_blocks": count if encoding == "named-declarations" else 1, "acceptance": passed,
                "regression": preserved, "new_inference_calls": 0,
            })
    return {"evidence": "authored_candidate_replay", "runtime_sha256": runtime_fingerprint(),
            "probe_sha256": sha(Path(__file__).read_bytes()), "tokenizer_used": tokenizer is not None, "cases": rows}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tokenizer", help="Optional loopback llama.cpp root URL for token counts")
    parser.add_argument("--tokenizer-profile", type=Path, help="Profile describing the model served by the tokenizer")
    args = parser.parse_args()
    if bool(args.tokenizer) != bool(args.tokenizer_profile):
        parser.error("The tokenizer and tokenizer profile must be supplied together")
    backend = LocalBackend(args.tokenizer, "tokenizer", "openai") if args.tokenizer else None
    report = compare(backend)
    if args.tokenizer_profile is not None:
        configuration = json.loads(args.tokenizer_profile.read_bytes())
        report["tokenizer"] = {key: configuration[key] for key in (
            "model", "checkpoint", "quantization", "backend_revision", "weight_sha256",
        )}
    print(json.dumps(report, indent=2))
