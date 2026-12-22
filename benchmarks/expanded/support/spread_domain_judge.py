"""Extend Spread acceptance to finite results after an overflowing sum."""

from pathlib import Path
import runpy


if __name__ == "__main__":
    judge = runpy.run_path(str(Path(__file__).with_name("spread_judge.py")))
    judge["accept"]()
    for rows in ([1.03e308] * 2, [-8.6e307] * 5):
        judge["compare"](rows)
