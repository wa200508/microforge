"""Refresh a local catalogue after a successful remote traversal."""
import json
import os
import tempfile
from pathlib import Path


def refresh(client, destination):
    path = Path(destination)
    rows = client.pull()
    entry = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as stream:
            entry = Path(stream.name)
            json.dump(rows, stream, ensure_ascii=False, sort_keys=True)
            stream.write("\n")
        os.replace(entry, path)
    finally:
        if entry is not None:
            entry.unlink(missing_ok=True)
    return len(rows)
