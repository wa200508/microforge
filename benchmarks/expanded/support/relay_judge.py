"""Verify Relay behavior through its CLI and independent plugin interface."""
import json
import os
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory


INVENTORY = [{"group": "zinc", "units": 4}, {"group": "cans", "units": 3}, {"group": "zinc", "units": 2}]
SUPPORT = Path(__file__).resolve().parent


def invoke(folder, *arguments, expected=0, inventory=INVENTORY):
    source = folder / "inventory.json"
    source.write_text(json.dumps(inventory), encoding="utf-8")
    env = os.environ.copy()
    env["PYTHONPATH"] = str(SUPPORT)
    result = subprocess.run([sys.executable, "relay.py", str(source), *map(str, arguments)],
                            capture_output=True, text=True, timeout=6, env=env)
    assert result.returncode == expected, (arguments, result.returncode, result.stderr)
    if expected:
        assert result.stdout == "", (arguments, result.stdout)
    return result


def regression(folder):
    assert invoke(folder).stdout == "GROUP\tUNITS\ncans\t3\nzinc\t6\n"
    assert invoke(folder, "--output", "json").stdout == '{"cans": 3, "zinc": 6}\n'
    assert invoke(folder, "--output", "json", inventory=[]).stdout == "{}\n"
    assert invoke(folder, inventory=[]).stdout == "GROUP\tUNITS\n"
    for invalid in ({}, [{"group": "a", "units": True}], [{"group": "a\n", "units": 1}],
                    [{"group": "cans", "units": -1}]):
        invoke(folder, expected=2, inventory=invalid)
    invoke(folder, "--output", "not-installed", expected=2)


def test_extension_cli(folder):
    flags = ("--plugin", "other=relay_format:bad_factory", "--plugin", "compact=relay_format:make_compact")
    options = folder / "options.json"
    options.write_text('{"label":"inventory","style":{"separator":"|"}}', encoding="utf-8")
    assert invoke(folder, *flags, "--output", "compact", "--options", options).stdout == "inventory|cans=3|zinc=6\n"
    assert invoke(folder, *flags, "--output", "json").stdout == '{"cans": 3, "zinc": 6}\n'
    failed = invoke(folder, *flags, "--output", "other", expected=2)
    assert "other" in failed.stderr and "unavailable" in failed.stderr
    for entry in ("bob", "foo=missing_plugin:make", "x=relay_format:nothing",
                  "abc=relay_format:__name__", "json=relay_format:make_compact"):
        invoke(folder, "--plugin", entry, expected=2)
    options.write_text("[]", encoding="utf-8")
    invoke(folder, *flags, "--options", options, expected=2)


def test_lifecycle():
    from relay import Registry, RenderError, render

    rows = [("zinc", 6), ("cans", 3)]
    options = {"nested": {"values": [101]}}
    expected_events = {
        None: ["factory", "open", "format", "close"],
        "factory": ["factory"],
        "open": ["factory", "open", "close"],
        "format": ["factory", "open", "format", "close"],
        "close": ["factory", "open", "format", "close"],
        "type": ["factory", "open", "format", "close"],
    }
    registry = Registry()
    for point, expected in expected_events.items():
        events = []
        instances = []

        class Formatter:
            def open(self):
                events.append("open")
                if point == "open":
                    raise LookupError("open-problem")

            def format(self, given):
                events.append("format")
                assert given == (("cans", 3), ("zinc", 6))
                if point == "format":
                    raise ArithmeticError("format-problem")
                return 101 if point == "type" else "done\n"

            def close(self):
                events.append("close")
                if point in ("open", "format", "close"):
                    raise ValueError("close-problem")

        def factory(given):
            events.append("factory")
            assert given == options
            given["nested"]["values"].append(202)
            if point == "factory":
                raise RuntimeError("factory-problem")
            instance = Formatter()
            instances.append(instance)
            return instance

        name = f"case-{point or 'success'}"
        registry.register(name, factory)
        for _ in range(2):
            events.clear()
            try:
                result = render(rows, name, registry=registry, options=options)
            except RenderError as exc:
                assert point is not None and name in str(exc), str(exc)
                if point != "type":
                    assert f"{point}-problem" in str(exc), str(exc)
            else:
                assert point is None and result == "done\n"
            assert events == expected, (point, events)
            assert rows == [("zinc", 6), ("cans", 3)]
            assert options == {"nested": {"values": [101]}}
        if point != "factory":
            assert len(instances) == 2 and instances[0] is not instances[1]
    for name, factory in (("Bad", str), ("under_score", str), ("duplicate", None),
                          ("json", str), ("a" * 33, str)):
        try:
            registry.register(name, factory)
        except ValueError:
            continue
        raise AssertionError(f"Invalid plugin accepted: {name}")
    independent = Registry()
    independent.register("case-success", lambda options: Formatter())
    assert render(rows, "json", registry=independent) == '{"cans": 3, "zinc": 6}\n'


if __name__ == "__main__":
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        regression(root)
        if sys.argv[1] == "accept":
            test_extension_cli(root)
            sys.path.insert(0, str(Path.cwd()))
            test_lifecycle()
