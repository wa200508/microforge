"""Batch analysis of irregular, grouped station measurements."""

from __future__ import annotations

import argparse
import math
import re
import sys
import tomllib
from bisect import bisect_left
from collections import deque
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Iterator, TextIO

IDENTIFIER = re.compile(r"[A-Za-z][A-Za-z0-9_-]{0,23}")
DECIMAL = re.compile(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?")
HEADER = ("scope", "name", "channel", "time", "value", "mean", "sd", "area", "valid")
MAX_TIME = 10**12
MAX_POINTS = 1024
MAX_STATIONS = 32
MAX_CHANNELS = 8
MAX_READINGS = 4096
MAX_READING = 10**9

Reading = float | None
Matrix = list[list[Reading]]


@dataclass(frozen=True)
class Grid:
    start: int
    stop: int
    step: int
    window: int
    max_gap: int

    @property
    def times(self) -> range:
        return range(self.start, self.stop + 1, self.step)


@dataclass(frozen=True)
class Station:
    name: str
    group: str
    times: tuple[int, ...]
    rows: tuple[tuple[Reading, ...], ...]


@dataclass(frozen=True)
class Input:
    grid: Grid
    channels: tuple[str, ...]
    stations: tuple[Station, ...]


@dataclass(frozen=True)
class OutputRow:
    scope: str
    name: str
    channel: str
    time: int
    value: Reading
    mean: Reading
    sd: Reading
    area: float
    valid: int


def fields(table: object, expected: set[str], label: str) -> dict:
    if not isinstance(table, dict) or set(table) != expected:
        raise ValueError(f"invalid {label} fields")
    return table


def integer(item: object, low: int, high: int, label: str) -> int:
    if type(item) is not int or not low <= item <= high:
        raise ValueError(f"invalid {label}")
    return item


def identifier(item: object) -> str:
    if not isinstance(item, str) or IDENTIFIER.fullmatch(item) is None:
        raise ValueError("invalid identifier")
    return item


def sequence(item: object, low: int, high: int, label: str) -> list:
    if not isinstance(item, list) or not low <= len(item) <= high:
        raise ValueError(f"invalid {label} length")
    return item


def reading(item: object) -> Reading:
    if not isinstance(item, str):
        raise ValueError("readings must be strings")
    if item == "":
        return None
    if item == "NaN":
        return math.nan
    if DECIMAL.fullmatch(item) is None:
        raise ValueError("invalid reading")
    value = float(item)
    if not math.isfinite(value) or abs(value) > MAX_READING:
        raise ValueError("reading out of range")
    return value


def parse_grid(table: object) -> Grid:
    data = fields(table, {"start", "stop", "step", "window", "max_gap"}, "grid")
    grid = Grid(
        integer(data["start"], -MAX_TIME, MAX_TIME, "start"),
        integer(data["stop"], -MAX_TIME, MAX_TIME, "stop"),
        integer(data["step"], 1, MAX_TIME, "step"),
        integer(data["window"], 1, MAX_POINTS, "window"),
        integer(data["max_gap"], 0, 2 * MAX_TIME, "max_gap"),
    )
    if grid.start > grid.stop or len(grid.times) > MAX_POINTS:
        raise ValueError("invalid grid extent")
    return grid


def parse_station(table: object, width: int) -> Station:
    data = fields(table, {"name", "group", "times", "values"}, "station")
    name = identifier(data["name"])
    group = identifier(data["group"])
    times = [
        integer(value, -MAX_TIME, MAX_TIME, "sample time")
        for value in sequence(data["times"], 0, MAX_READINGS, "sample times")
    ]
    if len(set(times)) != len(times):
        raise ValueError("duplicate sample time")
    rows = [
        tuple(reading(value) for value in sequence(row, width, width, "sample row"))
        for row in sequence(data["values"], len(times), len(times), "sample rows")
    ]
    ordered = sorted(zip(times, rows, strict=True))
    return Station(name, group, tuple(time for time, _ in ordered), tuple(row for _, row in ordered))


def parse_input(document: object) -> Input:
    data = fields(document, {"grid", "channels", "stations"}, "input")
    grid = parse_grid(data["grid"])
    channels = tuple(identifier(item) for item in sequence(data["channels"], 1, MAX_CHANNELS, "channels"))
    if len(set(channels)) != len(channels):
        raise ValueError("duplicate channel")
    stations = tuple(
        parse_station(item, len(channels))
        for item in sequence(data["stations"], 0, MAX_STATIONS, "stations")
    )
    if len({station.name for station in stations}) != len(stations):
        raise ValueError("duplicate station")
    return Input(grid, channels, stations)


def interpolate(left: Reading, right: Reading, fraction: float) -> Reading:
    if left is None or right is None:
        return None
    if math.isnan(left) or math.isnan(right):
        return math.nan
    return left + fraction * (right - left)


def resample(station: Station, grid: Grid, width: int) -> Matrix:
    """Rows correspond to grid times and columns to channels in input order."""
    result = []
    empty_row: list[Reading] = [None] * width
    for time in grid.times:
        right = bisect_left(station.times, time)
        if right < len(station.times) and station.times[right] == time:
            result.append(list(station.rows[right]))
            continue
        if right == 0 or right == len(station.times):
            result.append(empty_row.copy())
            continue
        left = right - 1
        distance = station.times[right] - station.times[left]
        if distance > grid.max_gap:
            result.append(empty_row.copy())
            continue
        fraction = (time - station.times[left]) / distance
        result.append([
            interpolate(before, after, fraction)
            for before, after in zip(station.rows[left], station.rows[right], strict=True)
        ])
    return result


def aggregate(values: Iterable[Reading]) -> Reading:
    finite = []
    invalid_sensor = False
    for value in values:
        if value is None:
            continue
        if math.isnan(value):
            invalid_sensor = True
        else:
            finite.append(value)
    if invalid_sensor:
        return math.nan
    if finite:
        return math.fsum(finite) / len(finite)
    return None


def groups(stations: tuple[Station, ...], matrices: dict[str, Matrix], grid: Grid, width: int) -> dict[str, Matrix]:
    members: dict[str, list[Matrix]] = {}
    for station in stations:
        members.setdefault(station.group, []).append(matrices[station.name])
    return {
        name: [
            [aggregate(matrix[row][column] for matrix in current) for column in range(width)]
            for row in range(len(grid.times))
        ]
        for name, current in members.items()
    }


def finite(value: Reading) -> bool:
    return value is not None and math.isfinite(value)


class Rolling:
    def __init__(self, window: int) -> None:
        self.window: deque[Reading] = deque(maxlen=window)

    def push(self, value: Reading) -> tuple[Reading, Reading, int]:
        self.window.append(value)
        usable = [item for item in self.window if finite(item)]
        count = len(usable)
        if any(item is not None and math.isnan(item) for item in self.window):
            return math.nan, math.nan, count
        if not usable:
            return None, None, count
        mean = math.fsum(usable) / count
        if count == 1:
            return mean, None, count
        squared = math.fsum((item - mean) ** 2 for item in usable)
        return mean, math.sqrt(squared / (count - 1)), count


class Integration:
    def __init__(self, step: int) -> None:
        self.step = step
        self.previous: Reading = None
        self.total = 0.0
        self.correction = 0.0

    def push(self, value: Reading) -> float:
        if finite(self.previous) and finite(value):
            segment = self.step * (self.previous + value) / 2
            # Compensated accumulation avoids dropping small increments.
            adjusted = segment - self.correction
            total = self.total + adjusted
            self.correction = (total - self.total) - adjusted
            self.total = total
        self.previous = value
        return self.total


def summarize(scope: str, name: str, matrix: Matrix, grid: Grid, channels: tuple[str, ...]) -> Iterator[OutputRow]:
    for column, channel in enumerate(channels):
        rolling = Rolling(grid.window)
        integration = Integration(grid.step)
        for time, samples in zip(grid.times, matrix, strict=True):
            value = samples[column]
            mean, sd, valid = rolling.push(value)
            area = integration.push(value)
            yield OutputRow(scope, name, channel, time, value, mean, sd, area, valid)


def analyze(data: Input) -> Iterator[OutputRow]:
    width = len(data.channels)
    stations = tuple(sorted(data.stations, key=lambda station: station.name))
    matrices = {station.name: resample(station, data.grid, width) for station in stations}
    grouped = groups(stations, matrices, data.grid, width)
    for scope, collection in (("station", matrices), ("group", grouped)):
        for name in sorted(collection):
            yield from summarize(scope, name, collection[name], data.grid, data.channels)


def render_number(value: Reading) -> str:
    if value is None:
        return "NA"
    if math.isnan(value):
        return "NaN"
    if value == 0:
        return "0"
    return f"{value:.12g}"


def write_output(rows: Iterable[OutputRow], output: TextIO) -> None:
    output.write("\t".join(HEADER) + "\n")
    for row in rows:
        output.write("\t".join((
            row.scope,
            row.name,
            row.channel,
            str(row.time),
            render_number(row.value),
            render_number(row.mean),
            render_number(row.sd),
            render_number(row.area),
            str(row.valid),
        )) + "\n")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    args = parser.parse_args(argv)
    try:
        with args.input.open("rb") as stream:
            data = parse_input(tomllib.load(stream))
    except (OSError, ValueError):
        print("invalid input", file=sys.stderr)
        return 2
    write_output(analyze(data), sys.stdout)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
