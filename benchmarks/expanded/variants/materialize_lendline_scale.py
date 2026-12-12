"""Scale Lendline with an executable satellite-desk planning application."""
import argparse
import json
import random
import shutil
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
CATEGORIES = ("woodwork", "garden", "repair", "outdoor", "power", "home")
REGIONS = ("north", "south", "east", "west")

POLICY = '''"""Transfer planning for satellite {identity} in the {region} region."""
from collections import Counter


IDENTITY = {identity!r}
REGION = {region!r}
CATEGORIES = {categories!r}
SAFETY_STOCK = {reserve}
TRANSFER_LIMIT = {capacity}
PRIORITY_WEIGHT = {weight}
NOTICE_THRESHOLD = {threshold}


def eligible(item):
    """Return whether this satellite can accept the inventory category."""
    return item["category"] in CATEGORIES


def pressure(item):
    """Estimate transfer demand after ready copies and held requests."""
    return max(0, PRIORITY_WEIGHT * item["waiting"] + item["held"] - len(item["available"]))


def plan(items):
    """Allocate available copies while retaining a reserve at the primary desk."""
    waiting = Counter()
    candidates = []
    for item in items:
        if not eligible(item):
            continue
        demand = pressure(item)
        waiting[item["category"]] += demand
        surplus = max(0, len(item["available"]) - SAFETY_STOCK)
        if demand >= NOTICE_THRESHOLD and surplus:
            candidates.append((-demand, item["item"], sorted(item["available"])[:surplus]))
    limits = TRANSFER_LIMIT
    transfers = []
    for _, identity, copies in sorted(candidates):
        if limits == 0:
            break
        chosen = copies[:limits]
        transfers.append({{"item": identity, "copies": chosen}})
        limits -= len(chosen)
    return {{"desk": IDENTITY, "region": REGION, "remaining_capacity": limits,
             "pressure": dict(sorted(waiting.items())), "transfers": transfers}}
'''

CLI = '''"""Estimate transfer demand from the Lendline desk view."""
import argparse
import importlib
import json
import sys
from pathlib import Path
from pkgutil import iter_modules

from . import sites


def plans(view, region=None):
    inventory = view["inventory"]
    rows = []
    for entry in sorted(iter_modules(sites.__path__), key=lambda module: module.name):
        branch = importlib.import_module(f"{sites.__name__}.{entry.name}")
        if region is None or branch.REGION == region:
            rows.append(branch.plan(inventory))
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("desk_view", type=Path)
    parser.add_argument("--region", choices=("north", "south", "east", "west"))
    args = parser.parse_args()
    view = json.loads(args.desk_view.read_text(encoding="utf-8"))
    json.dump(plans(view, args.region), sys.stdout, sort_keys=True)


if __name__ == "__main__":
    main()
'''


def write(path, body):
    path.write_text(body, encoding="utf-8", newline="\n")


def generate(destination, sites, focus=None, observations=None, report_contract=None):
    if not 0 <= sites <= 3000:
        raise ValueError("Expected between 0 and 3000 satellite desks")
    destination.mkdir(parents=True)
    fixture = destination / "repo"
    original = json.loads((ROOT / "lendline-architecture.json").read_bytes())
    case, = original["cases"]
    shutil.copytree(ROOT / case["repo"], fixture, ignore=shutil.ignore_patterns("__pycache__"))
    for name in original["support_files"]:
        target = destination / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / name, target)

    if sites:
        planning = fixture / "planning"
        packages = planning / "sites"
        packages.mkdir(parents=True)
        for directory in (planning, packages):
            write(directory / "__init__.py", '"""Satellite desk planning package."""\n')
        write(planning / "cli.py", CLI)
        rng = random.Random(617)
        for number in range(sites):
            identity = f"desk{number:04}"
            policy = POLICY.format(identity=identity, region=REGIONS[number % len(REGIONS)],
                                   categories=tuple(sorted(rng.sample(CATEGORIES, rng.randint(1, 4)))),
                                   reserve=rng.randrange(3), capacity=rng.randint(2, 8),
                                   weight=rng.randint(1, 3), threshold=rng.randint(1, 5))
            write(packages / f"{identity}.py", policy)
        write(planning / "README.md",
              "# Satellite desk planning\n\n"
              "Run python -m planning.cli VIEW.json to calculate transfer recommendations.\n"
              "The input is an exported Lendline view. Recommendations are advisory and\n"
              "can allocate the same copy to different destinations for comparison.\n")

    original["group"] = "architecture-validation"
    case["repo"] = fixture.name
    if focus is not None:
        case["retrieval_focus"] = focus
    if observations is not None:
        case["public_observations"] = observations
    if report_contract is not None:
        case["report_contract"] = report_contract
    manifest = destination / "architecture-validation.json"
    write(manifest, json.dumps(original, indent=2) + "\n")
    return manifest


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--sites", type=int, required=True)
    parser.add_argument("--focus", type=Path, help="Optional JSON array of retrieval questions")
    parser.add_argument("--observations", type=Path, help="Optional JSON observation plan")
    parser.add_argument("--report-contract", type=Path, help="Optional JSON report contract")
    args = parser.parse_args()
    focus = json.loads(args.focus.read_bytes()) if args.focus is not None else None
    observations = json.loads(args.observations.read_bytes()) if args.observations is not None else None
    contract = json.loads(args.report_contract.read_bytes()) if args.report_contract is not None else None
    print(generate(args.destination, args.sites, focus, observations, contract))
