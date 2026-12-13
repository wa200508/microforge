"""Supply one offline reference to a copied single-case benchmark."""
import argparse
import json
import shutil
from pathlib import Path

from microforge.bench import read_support
from microforge.workspace import safe_path


def stage(manifest, reference, destination, public_check=None):
    raw = json.loads(manifest.read_bytes())
    if len(raw["cases"]) != 1:
        raise ValueError("Expected a single-case manifest")
    name = safe_path(f"references/{reference.name}")
    if not reference.is_file() or reference.stat().st_size > 16_000:
        raise ValueError("Expected a local reference of at most 16,000 bytes")
    reference.read_text(encoding="utf-8")
    root = manifest.parent
    case = raw["cases"][0]
    support = read_support(root, raw.get("support_files", []))
    if public_check is not None:
        check_name = safe_path(f"support/{public_check.name}")
        if check_name in support or public_check.suffix != ".py" or not public_check.is_file():
            raise ValueError("Expected a new Python public verifier")
        support[check_name] = public_check.read_bytes()
        raw["support_files"] = list(support)
        case["verify"] = ["{python}", "{support}/" + public_check.name]
    destination.mkdir(parents=True)
    fixture = destination / "fixture"
    shutil.copytree(root / case["repo"], fixture, ignore=shutil.ignore_patterns("__pycache__"))
    added = fixture / name
    if added.exists():
        raise ValueError("Reference would replace a fixture file")
    added.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(reference, added)
    for path, data in support.items():
        output = destination / path
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_bytes(data)
    case["repo"] = fixture.name
    result = destination / manifest.name
    result.write_text(json.dumps(raw, indent=2) + "\n", encoding="utf-8")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("reference", type=Path)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--public-check", type=Path, help="Use a separately supplied public Python verifier")
    args = parser.parse_args()
    print(stage(args.manifest, args.reference, args.destination, args.public_check))
