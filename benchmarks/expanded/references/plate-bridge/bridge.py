"""Bridge independently documented South and North conventions."""
import argparse
import json
import re
import sys

EPOCH = 946684800


def integer(item, low, high):
    if type(item) is not int or not low <= item <= high:
        raise ValueError("invalid integer")
    return item


def exact(data, fields):
    if not isinstance(data, dict) or data.keys() != set(fields):
        raise ValueError("invalid document")


def identifier(value, pattern, prefix):
    if not isinstance(value, str) or re.fullmatch(pattern, value) is None:
        raise ValueError("invalid ID")
    return prefix + value[-3:]


def matrix(value):
    if not isinstance(value, list) or not 1 <= len(value) <= 12:
        raise ValueError("invalid first axis")
    if any(not isinstance(row, list) or not 1 <= len(row) <= 12 or len(row) != len(value[0]) for row in value):
        raise ValueError("invalid second axis")
    return value


def compare(report, path, given, changed, restored, rounding):
    if given != restored:
        if not rounding:
            raise ValueError("exact conversion unavailable")
        report.append({"path": path, "from": given, "to": changed})
    return changed


def south(data, rounding):
    exact(data, ("id", "at", "mode", "cells"))
    plate = identifier(data["id"], r"plate-[0-9]{3}", "P#")
    time = integer(data["at"], EPOCH - 100, EPOCH + 199)
    if data["mode"] not in ("survey", "detail"):
        raise ValueError("invalid mode")
    result = []
    losses = []
    for index, current in enumerate(matrix(data["cells"])):
        converted = []
        for column, reading in enumerate(current):
            if reading is None:
                converted.append("?")
            elif reading == "fault":
                converted.append("!")
            else:
                micrometres = integer(reading, -100000, 100000)
                stepped = (abs(micrometres) + 4) // 8 * (-1 if micrometres < 0 else 1)
                converted.append(compare(losses, f"cells/{index}/{column}", micrometres,
                                         stepped, stepped * 8, rounding))
        result.append(converted[::-1])
    scan = [list(column[::-1]) for column in zip(*result)]
    return {"data": {"plate": plate, "tick": 2 * (time - EPOCH),
                     "profile": 9 if data["mode"] == "survey" else 2, "scan": scan}, "loss": losses}


def north(data, rounding):
    exact(data, ("plate", "tick", "profile", "scan"))
    name = identifier(data["plate"], r"P#[0-9]{3}", "plate-")
    clock = integer(data["tick"], -200, 398)
    profile = integer(data["profile"], 2, 9)
    if profile not in (2, 9):
        raise ValueError("invalid profile")
    losses = []
    at = compare(losses, "tick", clock, EPOCH + clock // 2, (clock // 2) * 2, rounding)
    columns = []
    for column in reversed(matrix(data["scan"])):
        result = []
        for sample in reversed(column):
            if sample == "?":
                result.append(None)
            elif sample == "!":
                result.append("fault")
            else:
                result.append(8 * integer(sample, -12500, 12500))
        columns.append(result)
    cells = [list(row) for row in zip(*columns)]
    return {"data": {"id": name, "at": at, "mode": "survey" if profile == 9 else "detail", "cells": cells},
            "loss": losses}


def convert(source, document, *, rounding=False):
    if source == "south":
        return south(document, rounding)
    if source == "north":
        return north(document, rounding)
    raise ValueError("unknown source")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("source")
    parser.add_argument("--round", action="store_true")
    args = parser.parse_args()
    try:
        result = convert(args.source, json.load(sys.stdin), rounding=args.round)
    except ValueError:
        print("invalid survey", file=sys.stderr)
        return 2
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
