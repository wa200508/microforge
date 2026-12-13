"""Public examples derived from Relay's documented plugin contract."""

import json
import os
import runpy
import subprocess
import sys
import tempfile
from pathlib import Path


ROOT = Path.cwd()
EXTERNAL_FORMAT = '''\
def factory(options):
    class External:
        def open(self):
            pass

        def format(self, rows):
            return options["prefix"] + ":" + str(sum(count for _, count in rows)) + "\\n"

        def close(self):
            pass

    return External()
'''


def cleanup_example():
    from relay import Registry, RenderError, render

    actions = []

    class FailedOpen:
        def open(self):
            actions.append("open")
            raise ValueError("cannot allocate example formatter")

        def format(self, rows):
            raise AssertionError("format ran after open failed")

        def close(self):
            actions.append("close")
            raise RuntimeError("example cleanup also failed")

    registry = Registry()
    registry.register("allocation", lambda options: FailedOpen())
    try:
        render((("example", 2),), "allocation", registry=registry)
    except RenderError as exc:
        assert "allocation" in str(exc) and "cannot allocate example formatter" in str(exc), str(exc)
    else:
        raise AssertionError("expected RenderError after the plugin failed to open")
    assert actions == ["open", "close"], "close must run after any attempted open"


def isolation_examples():
    from relay import Registry, render

    class Caption:
        def __init__(self, options):
            self.label = options["presentation"]["label"]
            options["presentation"]["label"] = "changed by the factory"

        def open(self):
            pass

        def format(self, rows):
            return self.label + "\n"

        def close(self):
            pass

    first, second = Registry(), Registry()
    first.register("caption", Caption)
    second.register("caption", Caption)
    options = {"presentation": {"label": "unaltered"}}
    for registry in (first, second):
        assert render((), "caption", registry=registry, options=options) == "unaltered\n"
        assert options == {"presentation": {"label": "unaltered"}}, "factory options need a deep copy"


def external_cli_example():
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        (root / "example_public_plugin.py").write_text(EXTERNAL_FORMAT, encoding="utf-8")
        inventory = root / "items.json"
        inventory.write_text(json.dumps([{"group": "pears", "units": 6}]), encoding="utf-8")
        options = root / "options.json"
        options.write_text('{"prefix":"total"}\n', encoding="utf-8")
        process = subprocess.run(
            [sys.executable, "relay.py", str(inventory), "--output", "summary",
             "--plugin", "summary=example_public_plugin:factory", "--options", str(options)],
            capture_output=True, text=True, timeout=8, env=os.environ | {"PYTHONPATH": directory},
        )
        assert process.returncode == 0 and process.stdout == "total:6\n", (
            "The documented NAME=MODULE:FACTORY CLI must load the factory and read the options file.\n" + process.stderr
        )


if __name__ == "__main__":
    sys.path.insert(0, str(ROOT))
    runpy.run_path("smoke.py", run_name="__main__")
    cleanup_example()
    isolation_examples()
    external_cli_example()
