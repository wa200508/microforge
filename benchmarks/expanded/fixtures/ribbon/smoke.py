"""Round-trip one sample with the writer CLI."""
import json
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from ribbon import decode

sample = Path("samples/shift-a.rbl").read_bytes()
with TemporaryDirectory() as tmp:
    root = Path(tmp)
    source, destination = root / "sample.json", root / "sample.rbl"
    source.write_text(json.dumps(decode(sample)), encoding="utf-8")
    subprocess.run([sys.executable, "writer.py", str(source), str(destination)], check=True)
    assert destination.read_bytes() == sample, "Sample requires a byte-identical round trip"
