"""Validate the original snapshot, authored references, and fault controls."""

import argparse
import json
import math
from pathlib import Path

from microforge.bench import command_args, read_support
from microforge.workspace import snapshot, verify


ROOT = Path(__file__).resolve().parent


def validate(manifest, seconds=125):
    suite = json.loads(manifest.read_bytes())
    support = read_support(manifest.parent, suite["support_files"])
    for case in suite["cases"]:
        original = snapshot(manifest.parent / case["repo"])
        commands = {
            phase: command_args(case[phase], manifest.parent, support)
            for phase in ("verify", "accept", "regression")
        }
        reference = snapshot(ROOT / "references" / case["id"])
        if set(reference) & set(original) != set(case.get("reference_replacements", [])):
            raise ValueError("Reference modifies an unexpected set of starting paths")
        checks = [
            ("stock acceptance", original, "accept", "failed"),
            ("stock regression", original, "regression", "passed"),
            *((f"reference {phase}", original | reference, phase, "passed") for phase in commands),
        ]
        for label, files, phase, expected in checks:
            result = verify(files, commands[phase], seconds)
            if result.status != expected:
                raise SystemExit(f"{case['id']} {label}: {result.status}\n{result.output}")
        quality_path = ROOT / "quality" / f"{case['id']}.json"
        mutants = json.loads(quality_path.read_bytes()) if quality_path.exists() else []
        for mutant in mutants:
            path = mutant["path"]
            data, mode = reference[path]
            search = mutant["old"].encode()
            if data.count(search) != 1:
                raise ValueError(f"Mutation needs one anchor: {mutant['id']}")
            changed = original | reference | {path: (data.replace(search, mutant["new"].encode(), 1), mode)}
            result = verify(changed, commands["accept"], seconds)
            if result.status != "failed":
                raise SystemExit(f"{case['id']} mutant {mutant['id']}: {result.status}\n{result.output}")
        print(f"{case['id']}: stock rejected, regression green, reference accepted, "
              f"{len(mutants)} mutants rejected", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", nargs="?", type=Path, default=ROOT / "fluxgrid-translation.json")
    parser.add_argument("--seconds", type=float, default=125, help="Timeout per judge invocation")
    args = parser.parse_args()
    if not math.isfinite(args.seconds) or args.seconds <= 0:
        parser.error("--seconds must be positive and finite")
    validate(args.manifest.resolve(), args.seconds)
