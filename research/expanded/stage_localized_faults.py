"""Stage development repair tasks from existing authored fault controls."""

from pathlib import Path
# Keep historical direct-file entry points working alongside python -m.
if not __package__:
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))


import argparse
import json

from microforge.bench import command_args, digest, read_support
from microforge.workspace import snapshot, verify

from research.expanded.symbol_edit_probe import ROOT, sha


FAULTS = (
    ("yard-simulation.json", "counts-one-tick-of-outage-as-running",
     "Yard adds a tick of work when a suspended job resumes. Fix its completion time without changing the event order.",
     None),
    ("relay-plugins.json", "shallow-options-leak",
     "A Relay plugin can mutate nested options owned by its caller. Fix the isolation while preserving plugin behavior.",
     "relay_lifecycle_public.py"),
)


def write_files(root, files):
    for name, (data, mode) in files.items():
        target = root / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        target.chmod(mode)


def stage(destination):
    destination = destination.resolve()
    destination.mkdir(mode=0o700, parents=True)
    cases = []
    support = {}
    provenance = []
    for manifest_name, fault_id, task, public_check in FAULTS:
        manifest = (ROOT / manifest_name).read_bytes()
        suite = json.loads(manifest)
        case, = suite["cases"]
        name = case["id"]
        original = snapshot(ROOT / case["repo"])
        result = original | snapshot(ROOT / "references" / name)
        faults = (ROOT / "quality" / f"{name}.json").read_bytes()
        fault, = (entry for entry in json.loads(faults) if entry["id"] == fault_id)
        path = fault["path"]
        data, mode = result[path]
        old, new = fault["old"].encode(), fault["new"].encode()
        if data.count(old) != 1:
            raise ValueError(f"Expected one fault location for {fault_id}")
        broken = result | {path: (data.replace(old, new, 1), mode)}
        case_support = read_support(ROOT, suite["support_files"])
        if public_check:
            script = f"support/{public_check}"
            case_support[script] = (Path(__file__).with_name("public_checks") / public_check).read_bytes()
            case["verify"] = ["{python}", f"{{support}}/{public_check}"]
        for file, body in case_support.items():
            if support.setdefault(file, body) != body:
                raise ValueError(f"Different support files share a name: {file}")
        write_files(destination, {file: (body, 0o644) for file, body in case_support.items()})
        for phase in ("verify", "accept", "regression"):
            check = command_args(case[phase], destination, case_support)
            if verify(result, check, 30).status != "passed":
                raise ValueError(f"Authored repair failed {phase} on {name}")
            expected = "passed" if phase == "regression" else "failed"
            if verify(broken, check, 30).status != expected:
                raise ValueError(f"Expected {phase}={expected} on the faulty {name} snapshot")
        repository = f"cases/{name}"
        write_files(destination / repository, broken)
        cases.append({**case, "id": fault_id, "repo": repository, "task": task, "difficulty": "localized"})
        provenance.append({"case": fault_id, "parent_manifest_sha256": sha(manifest), "fault_controls_sha256": sha(faults),
                           "starting_snapshot_sha256": digest(broken), "authored_repair_sha256": digest(result)})
    manifest = destination / "localized-faults.json"
    manifest.write_text(json.dumps({"version": 1, "group": "development", "cases": cases,
                                    "support_files": sorted(support)}, indent=2) + "\n", encoding="utf-8")
    (destination / "provenance.json").write_text(json.dumps(provenance, indent=2) + "\n", encoding="utf-8")
    return manifest


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    print(stage(args.destination))
