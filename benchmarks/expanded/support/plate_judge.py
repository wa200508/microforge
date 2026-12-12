"""Score plate interoperability against independent coordinate and numeric oracles."""

import argparse
import hashlib
import json
import random
import subprocess
import sys
from copy import deepcopy
from pathlib import Path

FIXTURES = {'NORTH.md': 'a82ab8551a0cc50e24ff2b97e2358efa018026d9b0e6445930e17ba111025cd4', 'SOUTH.md': '684d2078c0d2966ee30290247460a3104217ffd9f633d1bd1dfde72c03541c89', 'TASK.md': '88f06104c6588a5c1561529842a3fa207bc789185f240550445b87c6a35acbca', 'north.py': 'eb91a664060109cfff7334de978fd7284c60cf5ec6e1052a2f8b375414bb14c7', 'smoke.py': '0a44b35f588edd5c07987f9ebaabbd588e8c9da6a0f565a41546440fb83afb18', 'south.py': '3532c383f6bd59ea01473dea39522ca85c59dda9559e69e83d80dd3c1ff8b9e1'}


def reject(converter, name, data, *, rounding=False):
    try:
        converter(name, data, rounding=rounding)
    except ValueError:
        return
    raise AssertionError("conversion should reject this input")


def exact_cases(convert):
    rng = random.Random(4421)
    for index in range(28):
        height, width = rng.randint(1, 12), rng.randint(1, 12)
        matrix = [[rng.choice((None, "fault", rng.randint(-12500, 12500) * 8))
                   for _ in range(width)] for _ in range(height)]
        south = {"id": f"plate-{index:03d}", "at": rng.randint(946684700, 946684999),
                 "mode": "detail" if index % 2 else "survey", "cells": matrix}
        original = deepcopy(south)
        value = convert("south", south)
        expected = []
        for east in range(width):
            expected.append([])
            for north in range(height):
                item = matrix[height - north - 1][width - east - 1]
                mapped = "?" if item is None else "!" if item == "fault" else item // 8
                expected[east].append(mapped)
        north = {"plate": f"P#{index:03d}", "tick": (south["at"] - 946684800) * 2,
                 "profile": 2 if index % 2 else 9, "scan": expected}
        assert value == {"data": north, "loss": []}
        assert south == original
        assert convert("north", north) == {"data": south, "loss": []}


def boundaries(convert):
    south = {"id": "plate-000", "at": 946684700, "mode": "survey", "cells": [[-4, 3, 4], [0, -12, 12]]}
    reject(convert, "south", south)
    expected = {"plate": "P#000", "tick": -200, "profile": 9, "scan": [[2, 1], [-2, 0], [0, -1]]}
    assert convert("south", south, rounding=True) == {"data": expected, "loss": [
        {"path": "cells/0/0", "from": -4, "to": -1},
        {"path": "cells/0/1", "from": 3, "to": 0},
        {"path": "cells/0/2", "from": 4, "to": 1},
        {"path": "cells/1/1", "from": -12, "to": -2},
        {"path": "cells/1/2", "from": 12, "to": 2},
    ]}
    north_odd = expected | {"tick": -1}
    reject(convert, "north", north_odd)
    rounded = convert("north", north_odd, rounding=True)
    assert rounded["data"]["at"] == 946684799
    assert rounded["loss"] == [{"path": "tick", "from": -1, "to": 946684799}]
    assert convert("south", rounded["data"])["data"]["tick"] == -2

    for record in (south | {"cells": [[True]]}, south | {"cells": [[1], [2, 3]]},
                   south | {"at": 946684699}, south | {"mode": "low"}, south | {"extra": None},
                   south | {"cells": [[100001]]}, south | {"id": "plate-1"}):
        reject(convert, "south", record, rounding=True)
    for record in (expected | {"tick": True}, expected | {"profile": 1},
                   expected | {"scan": [["fault"]]}, expected | {"scan": [[12501]]}):
        reject(convert, "north", record, rounding=True)
    cli = subprocess.run([sys.executable, "bridge.py", "south", "--round"], input=json.dumps(south),
                         capture_output=True, text=True, timeout=8)
    assert cli.returncode == 0 and json.loads(cli.stdout)["data"] == expected
    bad = subprocess.run([sys.executable, "bridge.py", "south"], input=json.dumps(south),
                         capture_output=True, text=True, timeout=8)
    assert (bad.returncode, bad.stdout, bad.stderr) == (2, "", "invalid survey\n")


def regression():
    for name, digest in FIXTURES.items():
        assert hashlib.sha256(Path(name).read_bytes()).hexdigest() == digest
    from north import rejected
    from south import visible
    assert rejected({"scan": [["!", 3], ["?", "!"]]}) == [(0, 0), (1, 1)]
    assert visible({"cells": [[None, 0], [9, "fault"]]}) == [(0, 1, 0), (1, 0, 9)]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("accept", "regression"))
    if parser.parse_args().mode == "accept":
        from bridge import convert
        exact_cases(convert)
        boundaries(convert)
    else:
        regression()
