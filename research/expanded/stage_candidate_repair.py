"""Materialize a private first proposal as the input to a separate repair run."""

from pathlib import Path
# Keep historical direct-file entry points working alongside python -m.
if not __package__:
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))


import argparse
import json

from microforge import retrieval, scaffold
from microforge.bench import command_args, digest, read_support, runtime_fingerprint
from microforge.workspace import parse_edits, snapshot, verify

from research.expanded.symbol_edit_probe import sha


def load(manifest):
    raw = manifest.read_bytes()
    suite = json.loads(raw)
    case, = suite["cases"]
    root = manifest.parent
    return sha(raw), suite, case, snapshot(root / case["repo"]), read_support(root, suite["support_files"])


def stage(original, verifier_profile, source_trace, destination):
    original_sha, _, original_case, files, support = load(original)
    verifier_sha, suite, case, checked_files, checked_support = load(verifier_profile)
    trace = json.loads(source_trace.read_bytes())
    recorded, = trace["cases"]
    if (trace["strategy"] not in ("symbols", "adaptive-symbols")
            or trace["manifest_sha256"] != original_sha
            or trace["runtime_sha256"] != runtime_fingerprint()
            or recorded["snapshot_sha256"] != digest(files) or recorded["id"] != original_case["id"]
            or trace["support_sha256"] != {key: sha(data) for key, data in support.items()}
            or recorded["attempts"][0]["status"] != "failed"):
        raise ValueError("Expected a recorded first symbol proposal that failed public verification")
    if (case["id"] != original_case["id"] or checked_files != files
            or any(case[key] != original_case[key] for key in ("accept", "regression"))
            or any(checked_support.get(key) != body for key, body in support.items())):
        raise ValueError("The verifier profile must preserve the original snapshot and independent judge")

    complete = set()
    retrieval.section_context(files, original_case["task"], trace["budget"]["context_chars"], complete=complete)
    reply = recorded["replay"][0]["text"]
    encoded = scaffold.file_edits(scaffold.complete_module_header(reply, files), files, complete, symbol_only=True)
    changes = parse_edits(encoded, files)
    scaffold.check_syntax(changes)
    candidate = files | changes
    public = command_args(case["verify"], verifier_profile.parent, checked_support)
    if verify(candidate, public, trace["budget"]["check_seconds"]).status != "failed":
        raise ValueError("The staged candidate must still fail public verification")

    destination.mkdir(parents=True, mode=0o700)
    fixture = destination / "candidate"
    for name, (body, mode) in candidate.items():
        target = fixture / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(body)
        target.chmod(mode)
    for name, body in checked_support.items():
        target = destination / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(body)
    case["repo"] = fixture.name
    case["task"] = (
        "Repair the implementation already in this snapshot. Use the public failure and preserve unrelated behavior. "
        + original_case["task"]
    )
    manifest = destination / original.name
    manifest.write_text(json.dumps(suite, indent=2) + "\n", encoding="utf-8")
    provenance = {
        "source_manifest_sha256": original_sha, "source_snapshot_sha256": digest(files),
        "source_runtime_sha256": trace["runtime_sha256"], "source_reply_sha256": sha(reply.encode()),
        "source_attempt": 1, "source_output_tokens": recorded["attempts"][0]["output_tokens"],
        "verifier_profile_sha256": verifier_sha, "candidate_snapshot_sha256": digest(candidate),
    }
    (destination / "candidate-inputs.private.json").write_text(json.dumps(provenance, indent=2) + "\n",
                                                               encoding="utf-8")
    return manifest


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("original", type=Path)
    parser.add_argument("verifier_profile", type=Path)
    parser.add_argument("private_trace", type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    print(stage(args.original, args.verifier_profile, args.private_trace, args.destination))
