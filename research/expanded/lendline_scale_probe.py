"""Measure Lendline source retrieval while the surrounding application grows."""

from pathlib import Path
# Keep historical direct-file entry points working alongside python -m.
if not __package__:
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import argparse
import hashlib
import json
import os
import platform
import runpy
import subprocess
import sys
from time import process_time_ns

from microforge.bench import runtime_fingerprint

from research.expanded.retrieval_probe import compare


HERE = Path(__file__).resolve().parent
GENERATOR = HERE.parents[1] / "benchmarks" / "expanded" / "variants" / "materialize_lendline_scale.py"


def checksum(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verify_planning(root, count):
    environment = os.environ | {"PYTHONDONTWRITEBYTECODE": "1"}
    cli = [sys.executable, "-m", "lendline.cli", "--db", str(root.parent / "desk.db")]
    subprocess.run([*cli, "apply", "example.jsonl"], cwd=root, env=environment,
                   stdout=subprocess.DEVNULL, check=True, timeout=10)
    source = root.parent / "view.json"
    source.write_bytes(subprocess.check_output([*cli, "view"], cwd=root, env=environment, timeout=10))
    planning = [sys.executable, "-m", "planning.cli", str(source)]
    report = json.loads(subprocess.check_output(planning, cwd=root, env=environment, timeout=30))
    assert [row["desk"] for row in report] == [f"desk{index:04}" for index in range(count)]
    filtered = json.loads(subprocess.check_output([*planning, "--region", "north"],
                                                  cwd=root, env=environment, timeout=30))
    assert filtered == [entry for entry in report if entry["region"] == "north"]
    view = json.loads(source.read_bytes())
    view["inventory"].extend({
        "item": f"excess-{category}", "category": category, "waiting": 80, "held": 1,
        "available": [f"available{index:02}" for index in range(12)],
    } for category in ("woodwork", "garden", "repair", "outdoor", "power", "home"))
    source.write_text(json.dumps(view), encoding="utf-8")
    supplied = json.loads(subprocess.check_output(planning, cwd=root, env=environment, timeout=30))
    assert len(supplied) == count and all(row["transfers"] and row["remaining_capacity"] == 0 for row in supplied)
    assert all(2 <= sum(len(transfer["copies"]) for transfer in row["transfers"]) <= 8 for row in supplied)


def probe(destination, scales, budgets):
    generator = runpy.run_path(str(GENERATOR))["generate"]
    questions_path = HERE / "lendline-retrieval.json"
    questions = json.loads(questions_path.read_bytes())
    rows = []
    for count in scales:
        manifest = generator(destination / f"sites-{count}", count)
        root = manifest.parent / "repo"
        files = list(root.rglob("*.py"))
        started = process_time_ns()
        profile = compare(root, questions, budgets)
        profile["retrieval_probe_cpu_ns"] = process_time_ns() - started
        profile["manifest_sha256"] = checksum(manifest)
        profile["satellite_desks"] = count
        profile["python_files"] = len(files)
        profile["python_lines"] = sum(len(path.read_bytes().splitlines()) for path in files)
        if count:
            verify_planning(root, count)
        rows.append(profile)
    return {"evidence": "deterministic_retrieval", "group": "architecture-validation",
            "python": platform.python_version(), "platform": platform.platform(),
            "runtime_sha256": runtime_fingerprint(), "queries_sha256": checksum(questions_path),
            "generator_sha256": checksum(GENERATOR), "retrieval_probe_sha256": checksum(HERE / "retrieval_probe.py"),
            "scaling_probe_sha256": checksum(Path(__file__)),
            "scales": rows}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--sites", type=int, action="append", default=[])
    parser.add_argument("--budget", type=int, action="append", default=[])
    args = parser.parse_args()
    print(json.dumps(probe(args.destination, args.sites or [0, 96, 384, 2304],
                           args.budget or [2400, 6000, 12000]), indent=2))
