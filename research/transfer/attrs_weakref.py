"""Dependency-free adaptation of attrs #1678's upstream regression tests."""
from pathlib import Path
import sys
import weakref

sys.path.insert(0, str(Path.cwd() / "src"))
from attr import asdict, astuple, define


@define
class Pair:
    x: object
    y: object


def accept():
    target = Pair(1, 2)
    proxy = weakref.proxy(target)
    outer = Pair(proxy, [proxy, {"item": proxy}])
    expected = {"x": 1, "y": 2}
    actual = asdict(outer)
    assert actual == {"x": expected, "y": [expected, {"item": expected}]}, actual


def regression():
    target = Pair(1, 2)
    proxy = weakref.proxy(target)
    assert astuple(Pair([proxy], {"x": proxy})) == ([(1, 2)], {"x": (1, 2)})
    assert asdict(Pair(Pair(1, 2), None)) == {"x": {"x": 1, "y": 2}, "y": None}
    assert asdict(Pair(proxy, 1), recurse=False)["x"] is proxy


if __name__ == "__main__":
    {"accept": accept, "regression": regression}[sys.argv[1]]()
