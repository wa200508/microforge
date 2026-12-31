"""Compare edit encodings of authored solutions with independent checks."""

from pathlib import Path
# Keep historical direct-file entry points working alongside python -m.
if not __package__:
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))


import argparse
import difflib
import json
from tempfile import TemporaryDirectory

from microforge.agent import Budget, run
from microforge.backend import LocalBackend, Replay
from microforge.bench import command_args, digest, read_support, runtime_fingerprint
from microforge.workspace import snapshot, verify

from research.expanded.stage_localized_faults import FAULTS, stage
from research.expanded.symbol_edit_probe import CASES, ROOT, count_tokens, sha, symbolic_response


def line_response(path, starting, authored):
    old, new = starting.splitlines(keepends=True), authored.splitlines(keepends=True)
    matcher = difflib.SequenceMatcher(None, old, new, autojunk=False)
    blocks = []
    for operation, first, stop, new_first, new_stop in matcher.get_opcodes():
        if operation == "equal":
            continue
        address = f"INSERT {path}:{first + 1}" if first == stop else f"REPLACE {path}:{first + 1}-{stop}"
        content = "".join(new[new_first:new_stop])
        blocks.append(f"<<<{address}>>>\n{content}<<<END>>>\n")
    return "".join(blocks)


def measure(manifest, case, path, authored, tokenizer, budget):
    raw = manifest.read_bytes()
    files = snapshot(manifest.parent / case["repo"])
    support = read_support(manifest.parent, json.loads(raw)["support_files"])
    starting = files[path][0].decode("utf-8")
    _, fragment, _ = symbolic_response(path, starting, authored.decode("utf-8"))
    ranges = line_response(path, starting, authored.decode("utf-8"))
    public, accept, regression = (command_args(case[name], manifest.parent, support)
                                  for name in ("verify", "accept", "regression"))
    for strategy, response in (("symbols", fragment), ("range-repair", ranges)):
        result = run(files, case["task"], Replay([{"text": response}]), public, strategy,
                     Budget(attempts=1, context_chars=budget, output_tokens=4096), artifacts=case["artifacts"])
        candidate = files | result.changed
        if result.status != "passed":
            raise AssertionError((case["id"], strategy, result.events))
        accepted = verify(candidate, accept, 30).status
        preserved = verify(candidate, regression, 30).status
        exact = candidate[path][0] == authored
        if accepted != "passed" or preserved != "passed" or (strategy == "range-repair" and not exact):
            raise AssertionError((case["id"], strategy, accepted, preserved, exact))
        yield {
            "case": case["id"], "strategy": strategy, "snapshot_sha256": digest(files),
            "manifest_sha256": sha(raw), "judge_sha256": {key: sha(data) for key, data in support.items()},
            "exact_authored_file": exact, "reply_bytes": len(response.encode()),
            "tokenized_reply_tokens": count_tokens(tokenizer, response),
            "prompt_chars": result.events[0]["prompt_chars"], "source_char_budget": budget,
            "edit_blocks": result.events[0].get("line_edit_blocks", 1),
            "acceptance": accepted, "regression": preserved, "new_inference_calls": 0,
        }


def compare(tokenizer):
    rows = []
    for filename, path in (*CASES, ("yard-simulation.json", "yard.py")):
        manifest = ROOT / filename
        case, = json.loads(manifest.read_bytes())["cases"]
        authored = (ROOT / "references" / case["id"] / path).read_bytes()
        rows.extend(measure(manifest, case, path, authored, tokenizer, 16000))
    with TemporaryDirectory() as directory:
        manifest = stage(Path(directory) / "faults")
        parents = {identity: json.loads((ROOT / filename).read_bytes())["cases"][0]["id"]
                   for filename, identity, _, _ in FAULTS}
        localized = []
        for case in json.loads(manifest.read_bytes())["cases"]:
            path, = case["artifacts"]
            authored = (ROOT / "references" / parents[case["id"]] / path).read_bytes()
            localized.extend(measure(manifest, case, path, authored, tokenizer, 7000))
    return {"evidence": "authored_candidate_replay", "runtime_sha256": runtime_fingerprint(),
            "probe_sha256": sha(Path(__file__).read_bytes()), "complete_tasks": rows, "localized_repairs": localized}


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
