"""Stage pinned upstream issue revisions and separate benchmark judges."""

import argparse
import hashlib
import json
from pathlib import Path
import shutil
import tarfile
from urllib.request import urlopen


ROOT = Path(__file__).resolve().parent
PROJECT_FILES = {"src", "tests", "docs", "pyproject.toml", "README.md", "README.rst", "LICENSE", "LICENSE.txt"}
CASES = {
    "attrs": {
        "repo": "python-attrs/attrs", "pr": 1678,
        "stock": ("89350d09c3756e115917cf5c472cdb1313a239fd",
                  "ea33bf4c46f7ee42b55135f5005170662add63b09176d1df4495a1b09696bccc"),
        "reference": ("35eb9d15f8ed9523426c4179016e82fb40b29ea0",
                      "d97e2eeab98f95dbf07757a1cc0560ef9ead680dbee45faa4fd83837f731dda0"),
        "judge": "attrs_weakref.py",
        "task": "Fix attrs asdict conversion of live weakref.proxy objects that refer to attrs instances. "
                "With recursive conversion enabled, convert proxies in direct fields, list elements, and dictionary "
                "values as ordinary attrs instances. Preserve ordinary nesting, astuple, and recurse=False behavior.",
    },
    "click": {
        "repo": "pallets/click", "pr": 3896,
        "stock": ("ac0e297ec2d7d78455a7d18ce306996e668c4a85",
                  "dd9d1b3667d5110f4008a08baf7f9ef1084d3cb908d2b76be9b3f3b574e15b4c"),
        "reference": ("90a2973f85fffc4d8a20effb2bcdff3f394c5e62",
                      "7090fa473b010d289b6a304d971cc30f907679b3f20027548b5fc993ae3f638a"),
        "judge": "click_context.py",
        "task": "Add an optional context_settings mapping to CliRunner.invoke. Its values must reach the "
                "Click Context, including color independently of the runner's terminal color flag. An explicit "
                "Context color controls styling, and a None Context color preserves the runner default. Overrides "
                "apply only to that invocation and preserve unspecified command defaults. A duplicate key supplied "
                "both in extra keyword arguments and context_settings raises TypeError. Preserve old invocation behavior.",
    },
}


def checkout(name, spec, revision, cache, destination):
    archive = cache / f"{name}-{revision}.tgz"
    ref, expected = spec[revision]
    if not archive.exists():
        with urlopen(f"https://codeload.github.com/{spec['repo']}/tar.gz/{ref}", timeout=45) as response:
            with archive.open("xb") as stream:
                shutil.copyfileobj(response, stream)
    if hashlib.sha256(archive.read_bytes()).hexdigest() != expected:
        raise ValueError(f"Archive failed checksum validation: {archive.name}")
    # The checksum pins the upstream archive. The data filter rejects unsafe members.
    destination.mkdir()
    with tarfile.open(archive) as bundle:
        members = [member for member in bundle.getmembers() if
                   len(member.name.split("/")) == 1 or member.name.split("/")[1] in PROJECT_FILES]
        bundle.extractall(destination, members, filter="data")
    extracted, = destination.iterdir()
    return extracted


def stage(out, cache):
    cache.mkdir(exist_ok=True, parents=True)
    for name, spec in CASES.items():
        case = out / name
        case.mkdir(parents=True)
        stock = checkout(name, spec, "stock", cache, case / "stock")
        judge = spec["judge"]
        support = case / "support"
        support.mkdir()
        shutil.copy2(ROOT / judge, support / judge)
        (stock / "REQUIREMENTS.md").write_text(spec["task"] + "\n", encoding="utf-8")
        regression = (ROOT / judge).read_text(encoding="utf-8")
        public = regression[:regression.index("def accept():")] + regression[regression.index("def regression():"):]
        public = public[:public.index('if __name__ == "__main__":')] + "regression()\n"
        (stock / "smoke.py").write_text(public, encoding="utf-8")
        manifest = {
            "version": 1, "group": "architecture-validation", "support_files": ["support/" + judge],
            "cases": [{"id": f"upstream-{name}-{spec['pr']}", "repo": stock.relative_to(case).as_posix(),
                       "task": spec["task"], "verify": ["{python}", "smoke.py"],
                       "accept": ["{python}", "{support}/" + judge, "accept"],
                       "regression": ["{python}", "{support}/" + judge, "regression"]}],
        }
        (case / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
        print(case / "manifest.json")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--archives", type=Path, required=True)
    args = parser.parse_args()
    stage(args.directory.resolve(), args.archives.resolve())
