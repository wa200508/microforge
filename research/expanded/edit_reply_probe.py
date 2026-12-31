"""Check alternate edit delimiters for a recorded reply without new inference."""

from pathlib import Path
# Keep historical direct-file entry points working alongside python -m.
if not __package__:
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))


import argparse
import json
import re

from microforge.agent import Budget, run
from microforge.backend import Replay
from microforge.bench import command_args, digest, read_support, runtime_fingerprint
from microforge.workspace import snapshot, verify

from research.expanded.symbol_edit_probe import sha


HEADER = re.compile(r"<<<REPLACE ([^:]+):([1-9][0-9]*)-([1-9][0-9]*)>>>")
ROW = re.compile(r"([1-9][0-9]*)\|(.*)")
FOOTER = re.compile(r"([1-9][0-9]*)<<<END>>>")


def interpretations(reply, strategy):
    lines = reply.strip().splitlines()
    if strategy == "symbols":
        if len(lines) < 3 or not lines[0].startswith("<<<PYTHON ") or lines[-1] != ">>>":
            raise ValueError("Expected a Python declaration reply with an abbreviated footer")
        return {"recorded_reply": reply, "explicit_footer": "\n".join([*lines[:-1], "<<<END>>>"])}
    opening = HEADER.fullmatch(lines[0]) if len(lines) >= 3 else None
    closing = FOOTER.fullmatch(lines[-1]) if opening else None
    rows = [ROW.fullmatch(line) for line in lines[1:-1]] if closing else []
    if not rows or any(row is None for row in rows):
        raise ValueError("Expected one replace block with numbered rows and a numbered footer")
    path, first, last = opening.groups()
    numbers = [int(row[1]) for row in rows]
    if (closing[1] != last or numbers[0] != int(first) or numbers[-1] + 1 != int(last)
            or numbers != list(range(numbers[0], numbers[0] + len(numbers)))):
        raise ValueError("Numbered rows must be contiguous and end immediately before the numbered footer")
    content = "\n".join(row[2] for row in rows)
    return {
        "recorded_reply": reply,
        "inclusive_header": f"<<<REPLACE {path}:{first}-{last}>>>\n{content}\n<<<END>>>",
        "numbered_rows_only": f"<<<REPLACE {path}:{first}-{numbers[-1]}>>>\n{content}\n<<<END>>>",
    }


def compare(manifest, trace, case_id):
    raw_manifest = manifest.read_bytes()
    suite = json.loads(raw_manifest)
    report = json.loads(trace.read_bytes())
    case, = (case for case in suite["cases"] if case["id"] == case_id)
    recorded, = (case for case in report["cases"] if case["id"] == case_id)
    files = snapshot(manifest.parent / case["repo"])
    support = read_support(manifest.parent, suite["support_files"])
    judge_hashes = {path: sha(data) for path, data in support.items()}
    strategy = report["strategy"]
    if (strategy not in ("range-repair", "symbols") or report["manifest_sha256"] != sha(raw_manifest)
            or report["runtime_sha256"] != runtime_fingerprint() or report["support_sha256"] != judge_hashes
            or recorded["snapshot_sha256"] != digest(files) or recorded["attempts"][0]["status"] != "invalid_edit"):
        raise ValueError("Expected an invalid edit reply from this exact runtime and benchmark snapshot")
    reply = recorded["replay"][0]
    budget = Budget(**report["budget"])
    commands = {name: command_args(case[name], manifest.parent, support)
                for name in ("verify", "accept", "regression")}
    rows = []
    for name, response in interpretations(reply["text"], strategy).items():
        runner = Replay([reply | {"text": response}])
        result = run(files, case["task"], runner, commands["verify"], strategy, budget, report["seed"],
                     artifacts=case["artifacts"])
        candidate = files | result.changed
        rows.append({
            "interpretation": name, "public_status": result.events[0]["status"],
            "acceptance": verify(candidate, commands["accept"], budget.check_seconds).status if result.changed else None,
            "regression": verify(candidate, commands["regression"], budget.check_seconds).status if result.changed else None,
        })
    return {"evidence": "fixed_response_replay", "case": case_id, "strategy": strategy, "source_evidence": report["evidence"],
            "runtime_sha256": report["runtime_sha256"], "manifest_sha256": report["manifest_sha256"],
            "snapshot_sha256": recorded["snapshot_sha256"], "judge_sha256": judge_hashes,
            "probe_sha256": sha(Path(__file__).read_bytes()),
            "source_reply_sha256": sha(reply["text"].encode()), "source_output_tokens": reply["output_tokens"],
            "interpretations": rows, "new_inference_calls": 0}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("private_trace", type=Path)
    parser.add_argument("case")
    args = parser.parse_args()
    print(json.dumps(compare(args.manifest.resolve(), args.private_trace, args.case), indent=2))
