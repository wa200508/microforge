"""End-to-end workshop acceptance using fresh CLI processes."""
import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

FIXTURES = {'REQUIREMENTS.md': '8ddf84bafbc835a9f1748ad3e9c0b345382328a69a6d39c98fc2aa05e75cc41f', 'smoke.py': '9d7339c39ace03885136379e47950fe6c7bfa9a030c74491fe6b61e1e15625c2'}


class Desk:
    def __init__(self, path):
        self.path = path

    def __call__(self, op, _status=0, **fields):
        result = subprocess.run(
            [sys.executable, "-m", "workshop", "--db", str(self.path)],
            input=json.dumps({"op": op, **fields}), text=True, capture_output=True, timeout=8,
        )
        assert result.returncode == _status, f"{op} {fields!r}: {result.returncode}: {result.stderr}"
        if _status == 0:
            assert not result.stderr
            value = json.loads(result.stdout)
            if op not in {"stock", "order", "explode"}:
                assert value == {"ok": True}, f"{op}: incorrect response"
            return value
        assert (result.stdout, result.stderr) == ("", "invalid operation\n"), f"{op}: incorrect error"

    def reject(self, op, **fields):
        return self(op, _status=2, **fields)

    def stock(self, name, *, held=0, expected=0, count=0, value=0):
        assert self("stock", item=name) == {
            "on_hand": count, "reserved": held, "available": count - held, "expected": expected, "value": value
        }, name

    def build(self, order):
        self("start", id=order)
        self("complete", id=order)


def manufacturing(db):
    for name, kind in (("steel", "raw"), ("bolt", "raw"), ("frame", "assembly"), ("cart", "assembly")):
        db("item", id=name, kind=kind)
    db("machine", id="station", rate=7)
    db("bom", item="frame", parts={"steel": 2})
    db("bom", item="cart", parts={"frame": 1, "bolt": 4})
    assert db("explode", item="cart", qty=2) == {"raw": {"steel": 4, "bolt": 8}}
    db.reject("bom", item="frame", parts={"cart": 1})
    db.reject("bom", item="cart", parts={"steel": True})
    assert db("explode", item="cart", qty=2) == {"raw": {"steel": 4, "bolt": 8}}
    db("purchase", id="steel-a", item="steel", qty=50, unit_cost=30)
    db.stock("steel", expected=50)
    db("receive", id="steel-a", qty=30)
    db.stock("steel", count=30, value=900, expected=20)
    db.reject("receive", id="steel-a", qty=21)
    db.stock("steel", count=30, value=900, expected=20)
    db("receive", id="steel-a", qty=20)
    db("purchase", id="bolt-a", item="bolt", qty=20, unit_cost=3)
    db("receive", id="bolt-a", qty=20)
    db("work", id="build-frame", item="frame", qty=3)
    db("work", id="build-cart", item="cart", qty=2)
    db.reject("reserve", id="build-cart")
    db.stock("bolt", count=20, value=60)
    db("reserve", id="build-frame")
    db.stock("steel", count=50, value=1500, held=6)
    db("schedule", id="build-frame", machine="station", start=10, end=14)
    db.reject("complete", id="build-frame")
    db.build("build-frame")
    db.reject("complete", id="build-frame")
    db.stock("frame", count=3, value=208)
    db.stock("steel", count=44, value=1320)

    db("bom", item="cart", parts={"frame": 1, "bolt": 5})
    db("reserve", id="build-cart")
    assert db("order", id="build-cart")["requirements"] == {"frame": 2, "bolt": 8}
    db.stock("bolt", count=20, value=60, held=8)
    db.reject("schedule", id="build-cart", machine="station", start=13, end=16)
    assert db("order", id="build-cart")["status"] == "reserved"
    db("schedule", id="build-cart", machine="station", start=14, end=17)
    db.build("build-cart")
    assert db("order", id="build-cart") == {
        "status": "completed", "item": "cart", "qty": 2, "requirements": {"frame": 2, "bolt": 8},
        "machine": "station", "start": 14, "end": 17, "cost": 183,
    }
    db.stock("cart", count=2, value=183)
    db.stock("frame", count=1, value=70)
    db.stock("bolt", count=12, value=36)
    db.reject("cancel", id="build-cart")

    db("work", id="abort-run", item="cart", qty=1)
    db("reserve", id="abort-run")
    db("schedule", id="abort-run", machine="station", start=17, end=19)
    db("start", id="abort-run")
    db("cancel", id="abort-run")
    db.reject("complete", id="abort-run")
    assert db("order", id="abort-run") == {
        "status": "cancelled", "item": "cart", "qty": 1, "requirements": {"frame": 1, "bolt": 5},
        "machine": None, "start": None, "end": None, "cost": None,
    }
    db.stock("frame", count=1, value=70)
    db.stock("bolt", count=12, value=36)
    db("work", id="fill-slot", item="cart", qty=1)
    db("reserve", id="fill-slot")
    db("schedule", id="fill-slot", machine="station", start=17, end=19)
    db.build("fill-slot")
    db.stock("frame")
    db.stock("cart", count=3, value=282)


def rollback(db):
    for name, kind in (("a", "raw"), ("b", "raw"), ("ab", "assembly")):
        db("item", id=name, kind=kind)
    db("bom", item="ab", parts={"a": 1, "b": 2})
    db("purchase", id="p", item="a", qty=5, unit_cost=2)
    db("receive", id="p", qty=5)
    db("work", id="w", item="ab", qty=1)
    db.reject("reserve", id="w")
    db.stock("a", count=5, value=10)
    assert db("order", id="w")["status"] == "planned"
    db.reject("purchase", id="p2", item="a", qty=True, unit_cost=6)
    db.stock("a", count=5, value=10)


def fixtures():
    for name, checksum in FIXTURES.items():
        assert hashlib.sha256(Path(name).read_bytes()).hexdigest() == checksum, f"Fixture changed: {name}"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("accept", "regression"))
    args = parser.parse_args()
    fixtures()
    if args.mode == "accept":
        with TemporaryDirectory() as temp:
            root = Path(temp)
            manufacturing(Desk(root / "manufacturing.db"))
            rollback(Desk(root / "rollback.db"))
        print("Workshop acceptance passed")


if __name__ == "__main__":
    main()
