"""Stage the same engineering inputs with an additional preflight test per case."""
import argparse
import json
import shutil
from pathlib import Path

from contract_checks import CONTRACTS
from public_checks import CHECKS
from repair_checks import CHECKS as REPAIR_CHECKS


def prepare(original, destination, contracts=False, counterexamples=False, repair=False, references=(), *,
            lease_operation_checks=False):
    spec = json.loads((original / "suite.json").read_text(encoding="utf-8"))
    cases = {case["id"]: case for case in spec["cases"]}
    for reference in references:
        identity, separator, name = reference.partition("=")
        path = Path(name)
        if not separator or identity not in cases or not path.is_file():
            raise ValueError(f"Expected an existing case and UTF-8 file as CASE=PATH: {reference}")
        with path.open("rb") as handle:
            data = handle.read(2501)
        if len(data) > 2500:
            raise ValueError(f"Offline reference exceeds 2500 bytes: {path}")
        note = data.decode("utf-8").strip()
        addendum = f"\n\nOffline reference ({path.name}):\n{note}"
        task = cases[identity]["task"]
        if not note or len(task) + len(addendum) > 8000:
            raise ValueError(f"Offline reference exceeds the prompt budget or is empty: {path}")
        cases[identity]["task"] = task + addendum
    shutil.copytree(original, destination, ignore=shutil.ignore_patterns("__pycache__"))
    manifest = destination / "suite.json"
    shutil.copyfile(Path(__file__).with_name("public_checks.py"), destination / "support/public_checks.py")
    spec["support_files"].append("support/public_checks.py")
    if contracts or lease_operation_checks:
        shutil.copyfile(Path(__file__).with_name("contract_checks.py"), destination / "support/contract_checks.py")
        spec["support_files"].append("support/contract_checks.py")
    if lease_operation_checks:
        shutil.copyfile(Path(__file__).with_name("lease_operation_checks.py"), destination / "support/lease_operation_checks.py")
        spec["support_files"].append("support/lease_operation_checks.py")
    if counterexamples:
        shutil.copyfile(Path(__file__).with_name("comparison_check.py"), destination / "support/comparison_check.py")
        spec["support_files"].append("support/comparison_check.py")
    if repair:
        shutil.copyfile(Path(__file__).with_name("repair_checks.py"), destination / "support/repair_checks.py")
        spec["support_files"].append("support/repair_checks.py")
    for case in spec["cases"]:
        if counterexamples and case["id"] == "port-buckets":
            case["verify"] = ["{python}", "-c", "import runpy,sys; runpy.run_path(sys.argv.pop(1), run_name='__main__')",
                              "{support}/comparison_check.py"]
            continue
        judge = None
        if lease_operation_checks and case["id"] == "lease-api":
            judge = "lease_operation_checks.py"
        elif repair and case["id"] in REPAIR_CHECKS:
            judge = "repair_checks.py"
        elif contracts and case["id"] in CONTRACTS:
            judge = "contract_checks.py"
        elif case["id"] in CHECKS:
            judge = "public_checks.py"
        if judge:
            case["verify"] = [
                "{python}", "-c", "import runpy,sys; runpy.run_path(sys.argv.pop(1), run_name='__main__')",
                f"{{support}}/{judge}", case["id"],
            ]
    manifest.write_text(json.dumps(spec, indent=2) + "\n", encoding="utf-8")
    return manifest


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--contracts", action="store_true", help="Include the expanded public checks")
    parser.add_argument("--counterexamples", action="store_true", help="Show a Node oracle counterexample for the port")
    parser.add_argument("--repair", action="store_true", help="Show concrete CLI, ledger, and Git diagnostic failures")
    parser.add_argument("--lease-operation-checks", action="store_true",
                        help="Check exception propagation at each operation in the Lease API assignment")
    parser.add_argument("--reference", metavar="CASE=PATH", action="append", default=[],
                        help="Append a bounded local reference to a specific case prompt")
    args = parser.parse_args()
    original = Path(__file__).resolve().parents[2] / "benchmarks/engineering"
    try:
        print(prepare(original, args.destination, args.contracts, args.counterexamples, args.repair, args.reference,
                      lease_operation_checks=args.lease_operation_checks))
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
