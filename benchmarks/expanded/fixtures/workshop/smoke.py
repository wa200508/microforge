"""Public manufacturing check."""
import json
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

with TemporaryDirectory() as directory:
    db = str(Path(directory) / "desk.db")

    def issue(op, **values):
        child = subprocess.run([sys.executable, "-m", "workshop", "--db", db],
                               input=json.dumps({"op": op, **values}), text=True, capture_output=True, check=True)
        return json.loads(child.stdout)

    assert issue("item", id="steel", kind="raw") == {"ok": True}
    assert issue("purchase", id="po-a", item="steel", qty=10, unit_cost=4) == {"ok": True}
    assert issue("receive", id="po-a", qty=3) == {"ok": True}
    assert issue("stock", item="steel") == {"on_hand": 3, "available": 3, "reserved": 0, "expected": 7, "value": 12}
