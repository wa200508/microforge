"""Public shape check for the handover artifact."""
import json
from pathlib import Path

document = json.loads(Path("architecture.json").read_bytes())
assert document.keys() >= {"purpose", "sources", "boundaries", "trace"}
assert all(isinstance(document[key], dict) for key in ("purpose", "sources", "boundaries", "trace"))
assert all(isinstance(value, str) and ":" in value for value in document["sources"].values())
