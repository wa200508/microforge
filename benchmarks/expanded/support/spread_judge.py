"""Check population variance against an independent decimal calculation."""
import argparse
import math
import random
from decimal import Decimal, localcontext

from spread import summarize


def oracle(values):
    with localcontext() as context:
        context.prec = 900
        items = [Decimal.from_float(x) if type(x) is float else Decimal(x) for x in values]
        mean = sum(items) / len(items)
        return float(mean), float(sum((value - mean) ** 2 for value in items) / len(items))


def compare(rows):
    actual = summarize(iter(rows))
    expected = oracle(rows)
    assert actual.keys() == {"count", "mean", "variance"} and actual["count"] == len(rows)
    for value, field in zip(expected, ("mean", "variance"), strict=True):
        observed = actual[field]
        assert math.isfinite(observed) and math.isclose(
            observed, value, rel_tol=2e-12, abs_tol=5 * math.ulp(value)
        ), f"{field}: result outside tolerance"


def regression():
    for rows in ([0, 2, 4, 6], [-3.0, 0.25, 1, 7.0], [7, 7, 7], [0]):
        compare(rows)
    for rows in ((), [True], ["3"], [float("nan")], [float("inf")]):
        try:
            summarize(iter(rows))
        except ValueError:
            continue
        raise AssertionError("invalid input accepted")


def accept():
    from pathlib import Path
    assert Path("NOTE.md").is_file(), "missing diagnostic note"
    compare([1e160] * 12)
    compare([1e-160, 2e-160, 4e-160])
    compare([1e130, -1e130, 0.125])
    rng = random.Random(77183)
    for offset in (1e-140, 1e-18, -1e12, 1e106, 1e158):
        smallest = math.ulp(offset)
        for count in (2, 7, 35):
            rows = [offset + smallest * rng.randint(-42, 42) for _ in range(count)]
            compare(rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("accept", "regression"))
    mode = parser.parse_args().mode
    if mode == "accept":
        accept()
    else:
        regression()
