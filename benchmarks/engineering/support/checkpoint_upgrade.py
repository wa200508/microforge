import json
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import checkpoint


def cli(path, *args):
    result = subprocess.run([sys.executable, "cli.py", str(path), *args], check=True,
                            capture_output=True, text=True)
    return json.loads(result.stdout)


with TemporaryDirectory() as tmp:
    root = Path(tmp)
    path = root / "checkpoint.json"
    old = '{"completed":["z","a","z"]}'
    path.write_text(old, encoding="utf-8")
    if sys.argv[1] == "regression":
        path.write_text('{"completed":["z","a"]}', encoding="utf-8")
        assert cli(path) == ["z", "a"]
        assert cli(path, "--mark", "fold") == ["z", "a", "fold"]
        assert cli(path) == ["z", "a", "fold"]
    else:
        assert cli(path) == ["z", "a"] and path.read_text(encoding="utf-8") == old
        assert cli(path, "--mark", "m") == ["z", "a", "m"]
        assert json.loads(path.read_text(encoding="utf-8")) == {
            "version": 2, "jobs": {"z": "done", "a": "done", "m": "done"}
        }
        assert cli(path, "--mark", "a") == ["z", "a", "m"]

        path.write_text('{"version":2,"jobs":{"z":"pending","a":"done","m":"pending"}}', encoding="utf-8")
        assert cli(path) == ["a"]
        assert cli(path, "--mark", "z") == ["z", "a"]
        state = path.read_bytes()
        assert json.loads(state)["jobs"] == {"z": "done", "a": "done", "m": "pending"}

        with patch("os.replace", side_effect=OSError("replace failed")):
            try:
                checkpoint.mark(path, "m")
            except OSError:
                pass
            else:
                raise AssertionError("mark should surface a failed atomic replace")
        assert path.read_bytes() == state and list(root.iterdir()) == [path]

        for invalid in ('{"version":3,"jobs":{}}', '{"version":2,"jobs":{"a":false}}',
                        '{"completed":[1]}', '{"version":true,"jobs":{}}', "{"):
            path.write_text(invalid, encoding="utf-8")
            try:
                checkpoint.mark(path, "m")
            except ValueError:
                assert path.read_text(encoding="utf-8") == invalid
            else:
                raise AssertionError(f"accepted invalid checkpoint: {invalid}")
