"""Validate the time edge separately from the agent-provided regression test."""

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory


def desk(repo, db, *arguments, status=0):
    result = subprocess.run(
        [sys.executable, "-m", "lendline.cli", "--db", str(db), *map(str, arguments)],
        cwd=repo, capture_output=True, text=True, timeout=8,
    )
    assert result.returncode == status, f"{arguments}: expected {status}, got {result.returncode}: {result.stderr}"
    return json.loads(result.stdout) if not status else None


def test_case(repo, base, name, stamp, status):
    db = base / f"{name}.db"
    desk(repo, db, "apply", "example.jsonl")
    source = base / f"{name}.jsonl"
    source.write_text(json.dumps({
        "id": "expiry-check", "at": stamp, "kind": "borrow",
        "data": {"loan": "loan-b", "member": "bo", "copy": "hand-drill"}
    }), encoding="utf-8")
    desk(repo, db, "apply", str(source), status=status)
    view = desk(repo, db, "view")
    assert view["receipts"] == (6 if status else 7)
    assert len(view["open_loans"]) == (0 if status else 1)
    if status == 0:
        assert view["open_loans"][0]["member"] == "bo"
        assert desk(repo, db, "apply", str(source))["duplicates"] == 1
    assert desk(repo, db, "audit")["ok"]


def execute(mode):
    repo = Path.cwd()
    with TemporaryDirectory() as temp:
        root = Path(temp)
        test_case(repo, root, "early", "2026-03-14T14:29:59Z", 2)
        test_case(repo, root, "later", "2026-03-14T14:30:01Z", 0)
        if mode == "regression":
            return
        test_case(repo, root, "exact", "2026-03-14T14:30:00Z", 0)
        fixed = subprocess.run([sys.executable, "test_expiry.py"], capture_output=True, timeout=10)
        assert fixed.returncode == 0, "submitted regression test fails on the candidate"
        broken = root / "before"
        shutil.copytree(Path(__file__).parent / "stock", broken)
        shutil.copyfile(repo / "test_expiry.py", broken / "test_expiry.py")
        status = subprocess.run([sys.executable, "test_expiry.py"], cwd=broken, capture_output=True, timeout=10)
        assert status.returncode != 0, "submitted regression test missed the defective behavior"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("accept", "regression"))
    execute(parser.parse_args().mode)
