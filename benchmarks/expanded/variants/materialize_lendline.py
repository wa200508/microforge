"""Stage the pinned Lendline expiry investigation for architecture validation."""

import argparse
import hashlib
import json
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ORIGINAL = "WHERE expires <= ? ORDER BY expires, holds.request_id"
DEFECT = "WHERE expires < ? ORDER BY expires, holds.request_id"


def generate(destination):
    destination.mkdir(parents=True)
    fixture = destination / "repo"
    shutil.copytree(ROOT / "fixtures/lendline", fixture, ignore=shutil.ignore_patterns("__pycache__"))
    source = fixture / "lendline/allocation.py"
    current = source.read_bytes()
    if hashlib.sha256(current).hexdigest() != "36aafdbe27c1d25aa03d002113db97e44fb3c9b4ea1adddacad75337f1192872":
        raise ValueError("Pinned Lendline allocation source changed")
    if current.count(ORIGINAL.encode()) != 1:
        raise ValueError("Expected exactly one expiration predicate")
    source.write_bytes(current.replace(ORIGINAL.encode(), DEFECT.encode(), 1))
    shutil.copyfile(ROOT / "variants/lendline-expiry.md", fixture / "ISSUE.md")
    support = destination / "support"
    support.mkdir()
    shutil.copyfile(ROOT / "support/lendline_expiry_judge.py", support / "lendline_expiry_judge.py")
    shutil.copytree(fixture, support / "stock")
    support_files = [path.relative_to(destination).as_posix() for path in sorted(support.rglob("*"))
                     if path.is_file()]
    case = {
        "id": "lendline-expiry", "repo": "repo", "category": "cross_module_debugging",
        "difficulty": "moderate",
        "task": "Investigate the checkout at reservation expiry in ISSUE.md. Reproduce the incorrect behavior, repair the underlying cause, and add test_expiry.py with a focused regression test. Preserve unrelated behavior and use the existing code and examples.",
        "artifacts": ["test_expiry.py"],
        "reference_replacements": ["lendline/allocation.py"],
        "verify": ["{python}", "test_expiry.py"],
        "accept": ["{python}", "{support}/lendline_expiry_judge.py", "accept"],
        "regression": ["{python}", "{support}/lendline_expiry_judge.py", "regression"],
    }
    path = destination / "architecture-validation.json"
    path.write_text(json.dumps({"version": 1, "group": "architecture-validation",
                                "cases": [case], "support_files": support_files}, indent=2) + "\n")
    return path


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    print(generate(parser.parse_args().destination))
