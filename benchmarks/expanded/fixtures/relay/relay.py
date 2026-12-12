"""Format Relay inventory reports."""
import argparse
import json
import sys
from collections import defaultdict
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


def render(rows, output="table"):
    if output == "json":
        return json.dumps(dict(rows), ensure_ascii=False, sort_keys=True) + "\n"
    if output == "table":
        lines = ["GROUP\tUNITS"]
        lines.extend(f"{group}\t{units}" for group, units in rows)
        return "\n".join(lines) + "\n"
    raise ValueError(f"Unknown format: {output}")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inventory", type=Path)
    parser.add_argument("--output", default="table")
    args = parser.parse_args(argv)
    try:
        rows = read_inventory(json.loads(args.inventory.read_text(encoding="utf-8")))
        result = render(rows, args.output)
    except (OSError, ValueError) as exc:
        parser.exit(2, f"{exc}\n")
    sys.stdout.write(result)


if __name__ == "__main__":
    main()
