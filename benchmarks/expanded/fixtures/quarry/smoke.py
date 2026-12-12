import hashlib
import json
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory


with TemporaryDirectory() as temporary:
    root = Path(temporary)
    raw = b'[{"material":"sand","units":4}]'
    source = root / "source.json"
    source.write_bytes(raw)
    created = subprocess.check_output([sys.executable, "quarry.py", str(root), "import", "first", str(source)])
    receipt = json.loads(created)
    assert receipt == {"batch": "first", "rows": 1, "sha256": hashlib.sha256(raw).hexdigest()}
    assert json.loads((root / "receipts/first.json").read_bytes()) == receipt
