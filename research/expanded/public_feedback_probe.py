"""Compare public verifiers on the same fixture and authored fault controls."""

from pathlib import Path
# Keep historical direct-file entry points working alongside python -m.
if not __package__:
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))


import argparse
import json

from microforge.bench import command_args, digest, read_support, runtime_fingerprint
from microforge.workspace import snapshot, verify

from research.expanded.symbol_edit_probe import ROOT, sha


def load(manifest):
    raw = manifest.read_bytes()
    suite = json.loads(raw)
    case, = suite["cases"]
    root = manifest.parent
    files = snapshot(root / case["repo"])
    support = read_support(root, suite["support_files"])
    return case, files, support, sha(raw)


def compare(original, expanded):
    first, files, base_support, base_sha = load(original)
    updated, unchanged, added_support, updated_sha = load(expanded)
    if first["id"] != updated["id"] or files != unchanged:
        raise ValueError("Expected identical case IDs and starting snapshots")
    if any(first[name] != updated[name] for name in ("accept", "regression")) or any(
        added_support.get(name) != data for name, data in base_support.items()
    ):
        raise ValueError("The independent verification inputs changed")
    ref = snapshot(ROOT / "references" / first["id"])
    quality = (ROOT / "quality" / f"{first['id']}.json").read_bytes()
    baseline = command_args(first["verify"], original.parent, base_support)
    augmented = command_args(updated["verify"], expanded.parent, added_support)
    authored = files | ref
    if any(verify(authored, command, 25).status != "passed" for command in (baseline, augmented)):
        raise ValueError("The authored candidate must pass both public checks")
    rows = []
    for control in json.loads(quality):
        path = control["path"]
        data, mode = ref[path]
        anchor = control["old"].encode()
        if data.count(anchor) != 1:
            raise ValueError(f"Expected one fault anchor for {control['id']}")
        mutated = authored | {path: (data.replace(anchor, control["new"].encode(), 1), mode)}
        rows.append({"fault": control["id"], "original_public": verify(mutated, baseline, 25).status,
                     "augmented_public": verify(mutated, augmented, 25).status})
    return {"evidence": "authored_fault_control", "case": first["id"], "snapshot_sha256": digest(files),
            "runtime_sha256": runtime_fingerprint(), "base_manifest_sha256": base_sha,
            "augmented_manifest_sha256": updated_sha, "quality_sha256": sha(quality),
            "probe_sha256": sha(Path(__file__).read_bytes()),
            "unchanged_support_sha256": {key: sha(data) for key, data in base_support.items()},
            "added_support_sha256": {key: sha(data) for key, data in added_support.items() if key not in base_support},
            "faults": rows}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("original", type=Path)
    parser.add_argument("augmented", type=Path)
    args = parser.parse_args()
    print(json.dumps(compare(args.original, args.augmented), indent=2))
