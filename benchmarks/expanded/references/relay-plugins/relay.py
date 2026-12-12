"""Format Relay inventory reports with built-in and supplied plugins."""
import argparse
import importlib
import json
import re
import sys
from collections import defaultdict
from copy import deepcopy
from pathlib import Path


def read_inventory(source):
    if not isinstance(source, list):
        raise ValueError("Expected a row list")
    totals = defaultdict(int)
    for row in source:
        if not isinstance(row, dict) or row.keys() != {"group", "units"}:
            raise ValueError("Invalid row")
        group, units = row["group"], row["units"]
        if not isinstance(group, str) or not group.strip() or "\n" in group or "\r" in group:
            raise ValueError("Invalid group")
        if type(units) is not int or units < 0:
            raise ValueError("Invalid units")
        totals[group] += units
    return tuple(sorted(totals.items()))


class RenderError(ValueError):
    """A registered output format failed during rendering."""


class Builtin:
    def __init__(self, callback):
        self.format = callback

    def open(self):
        pass

    def close(self):
        pass


def json_report(rows):
    return json.dumps(dict(rows), ensure_ascii=False, sort_keys=True) + "\n"


def table_report(rows):
    lines = ["GROUP\tUNITS"]
    lines.extend(f"{group}\t{units}" for group, units in rows)
    return "\n".join(lines) + "\n"


class Registry:
    def __init__(self):
        self.factories = {
            "table": lambda options: Builtin(table_report),
            "json": lambda options: Builtin(json_report),
        }

    def register(self, name, factory):
        if not isinstance(name, str) or not re.fullmatch(r"[a-z][a-z0-9-]{0,31}", name):
            raise ValueError("Invalid format name")
        if name in self.factories or not callable(factory):
            raise ValueError("Duplicate format or invalid factory")
        self.factories[name] = factory


def run_format(plugin, rows):
    try:
        plugin.open()
        result = plugin.format(rows)
        if not isinstance(result, str):
            raise TypeError("Expected a string from format")
    except Exception:
        try:
            plugin.close()
        except Exception:
            pass
        raise
    plugin.close()
    return result


def render(rows, output="table", *, registry=None, options=None):
    registry = Registry() if registry is None else registry
    if options is not None and not isinstance(options, dict):
        raise ValueError("Options must be an object")
    if output not in registry.factories:
        raise ValueError(f"Unknown format: {output}")
    try:
        plugin = registry.factories[output](deepcopy(options) if options is not None else {})
        return run_format(plugin, tuple((group, units) for group, units in sorted(rows)))
    except Exception as exc:
        raise RenderError(f"{output}: {exc}") from exc


def register_flag(registry, value):
    name, equals, entry = value.partition("=")
    module, colon, attribute = entry.partition(":")
    if not equals or not colon or not all(part.isidentifier() for part in module.split(".")) or not attribute.isidentifier():
        raise ValueError(f"Invalid plugin specification: {value}")
    factory = getattr(importlib.import_module(module), attribute)
    registry.register(name, factory)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inventory", type=Path)
    parser.add_argument("--output", default="table")
    parser.add_argument("--plugin", action="append", default=[])
    parser.add_argument("--options", type=Path)
    args = parser.parse_args(argv)
    try:
        registry = Registry()
        for value in args.plugin:
            register_flag(registry, value)
        options = json.loads(args.options.read_text(encoding="utf-8")) if args.options else {}
        if not isinstance(options, dict):
            raise ValueError("Options must be an object")
        rows = read_inventory(json.loads(args.inventory.read_text(encoding="utf-8")))
        result = render(rows, args.output, registry=registry, options=options)
    except Exception as exc:
        parser.exit(2, f"{exc}\n")
    sys.stdout.write(result)


if __name__ == "__main__":
    main()
