"""Check batch import behavior using only the documented CLI and ledger."""
import hashlib
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
from contextlib import closing
from pathlib import Path


DATA = b'[{"material":"lime","units":4},{"material":"silica","units":9},{"material":"lime","units":2}]'
EXPECTED = [("lime", 4), ("silica", 9), ("lime", 2)]


def command(root, *args, expected=0, stop=None):
    env = os.environ.copy()
    env.pop("QUARRY_STOP", None)
    if stop is not None:
        env["QUARRY_STOP"] = stop
    result = subprocess.run([sys.executable, "quarry.py", str(root), *map(str, args)],
                            env=env, capture_output=True, text=True, timeout=7)
    assert result.returncode == expected, (args, stop, result.returncode, expected, result.stderr)
    return result.stdout


def rows(root, batch):
    database = root / "quarry.db"
    if not database.exists():
        return []
    with closing(sqlite3.connect(database)) as conn:
        if not conn.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'loads'").fetchone():
            return []
        return conn.execute("SELECT material, units FROM loads WHERE batch = ? ORDER BY rowid", (batch,)).fetchall()


def receipt(root, name, source, count):
    value = json.loads((root / "receipts" / f"{name}.json").read_bytes())
    assert value == {"batch": name, "rows": count, "sha256": hashlib.sha256(source).hexdigest()}
    return value


def import_initial(root, raw=DATA):
    source = root / "incoming.json"
    source.write_bytes(raw)
    return source


def phase(root, location):
    initial = import_initial(root)
    ledger_name = "shipment"
    receipt_path = root / "receipts/shipment.json"
    command(root, "import", ledger_name, initial, expected=75, stop=location)
    before = location in ("after-read", "before-commit")
    assert rows(root, ledger_name) == ([] if before else EXPECTED)
    assert receipt_path.exists() == (location == "after-publish")
    if location == "after-stage":
        assert len(list(receipt_path.parent.iterdir())) == 1
    if before:
        command(root, "recover")
        assert not receipt_path.exists() and rows(root, ledger_name) == []
        command(root, "import", ledger_name, initial)
    else:
        initial.unlink()
        if location != "after-publish":
            command(root, "recover", expected=75, stop="after-publish")
            assert rows(root, ledger_name) == EXPECTED
        command(root, "recover")
        initial.write_bytes(DATA)
    expected = receipt(root, ledger_name, DATA, 3)
    command(root, "recover")
    again = json.loads(command(root, "import", ledger_name, initial))
    assert again == expected
    assert rows(root, ledger_name) == EXPECTED
    assert list(receipt_path.parent.iterdir()) == [receipt_path]


def conflicts(root):
    with closing(sqlite3.connect(root / "quarry.db")) as conn, conn:
        conn.execute("CREATE TABLE loads(batch TEXT, material TEXT, units INTEGER)")
        conn.execute("INSERT INTO loads VALUES ('legacy', 'chalk', 18)")
    source = import_initial(root)
    command(root, "import", "legacy", source, expected=2)
    assert rows(root, "legacy") == [("chalk", 18)]
    command(root, "import", "current", source, expected=75, stop="after-commit")
    source.write_bytes(DATA + b"\n")
    command(root, "import", "current", source, expected=2)
    command(root, "import", "later", source)
    source.write_bytes(b"[]")
    command(root, "import", "empty", source)
    receipt(root, "empty", b"[]", 0)
    source.unlink()
    command(root, "recover")
    receipt(root, "current", DATA, 3)
    receipt(root, "later", DATA + b"\n", 3)
    assert rows(root, "current") == rows(root, "later") == EXPECTED
    for raw in (b'{}', b'[{"units":8,"material":"ok"},{"units":true,"material":"bad"}]',
                b'[{"units":0,"material":"bad"}]', b'[{"units":4,"material":""}]', b'\xff'):
        source.write_bytes(raw)
        command(root, "import", "invalid", source, expected=2)
        assert rows(root, "invalid") == [] and not (root / "receipts/invalid.json").exists()
    source.write_bytes(DATA)
    command(root, "import", "bad.name", source, expected=2)
    assert rows(root, "legacy") == [("chalk", 18)]
    assert {path.name for path in (root / "receipts").iterdir()} == {"current.json", "later.json", "empty.json"}


def regression(root):
    source = import_initial(root)
    output = json.loads(command(root, "import", "ordinary-1", source))
    assert receipt(root, "ordinary-1", DATA, 3) == output
    assert rows(root, "ordinary-1") == EXPECTED


if __name__ == "__main__":
    if sys.argv[1] == "regression":
        with tempfile.TemporaryDirectory() as work:
            regression(Path(work))
    else:
        for location in ("after-read", "before-commit", "after-commit", "after-stage", "after-publish"):
            with tempfile.TemporaryDirectory() as work:
                phase(Path(work), location)
        with tempfile.TemporaryDirectory() as work:
            conflicts(Path(work))
