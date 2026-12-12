# FluxGrid science application

`python fluxgrid.py INPUT.toml` reports regular-grid electrical measurements.
Implement the same command as `julia --startup-file=no fluxgrid.jl INPUT.toml`.
Use Julia's standard library. Additional Julia source files may be added
beside the entry point. The Julia program performs the calculations itself.

## Input

The UTF-8 TOML file has exactly `grid`, `channels`, and `stations`. Use
`stations = []` for an empty inventory or `[[stations]]` tables for stations.
A station has exactly `name`, `group`, `times`, and `values`.

- Channel, station and group identifiers match `[A-Za-z][A-Za-z0-9_-]{0,23}`.
  There are 1–8 distinct channels, in output order. There are 0–32 uniquely
  named stations. Several stations may share a group.
- Grid keys are integer `start`, `stop`, `step`, `window`, and `max_gap`.
  Times are signed seconds between −1,000,000,000,000 and 1,000,000,000,000.
  Step is 1–1,000,000,000,000. Start is at most stop. Starting at start, add
  step until the next time exceeds stop. At most 1,024 grid positions are
  allowed. The trailing window holds 1–1,024 grid positions. Max gap is
  0–2,000,000,000,000 seconds.
- Each station has 0–4,096 unique integer sample times. Samples may be
  unsorted. Every time has exactly one corresponding row of `values`.
  Rows are time-major, with one cell per channel in input order.
- A reading is a TOML string. The empty string means missing. `"NaN"` is a
  sensor failure marker. Other readings are finite decimal strings with an
  optional sign, decimal point, and exponent, in absolute range at most
  1,000,000,000. Hexadecimal, underscores, whitespace, and infinities are
  invalid. Booleans and floats in integer fields are invalid.
- Malformed TOML, missing or extra keys, inconsistent dimensions, and out
  of range values are invalid. For an invalid input file, exit 2, leave
  stdout empty, and print `invalid input` followed by a newline to stderr.

## Calculation

Sort each station by sample time and resample each channel independently.

1. An exact time uses its original reading, including missing or NaN.
2. An off-grid sample is interpolated only between the two adjacent
   observations surrounding the grid time. Outside the observed range,
   and across a gap strictly larger than max gap, produce missing.
3. For valid brackets, missing at either endpoint produces missing.
   Otherwise NaN at either endpoint produces NaN. Two finite endpoints
   produce linear interpolation.

At each grid position, average stations in each group channel by channel.
Ignore missing readings and propagate NaN if any present reading is NaN.
A group of only missing readings is missing.

For each station and group channel, compute trailing statistics including the
current position. Window width is measured in grid positions, including
missing and NaN positions. Count only finite values in `valid`. Ignore
missing values. A NaN in the window makes both statistics NaN. With no
finite value and no NaN, both are missing. With one finite value, the mean is
that value and standard deviation is missing. Otherwise compute mean and
sample standard deviation with denominator `valid - 1`.

Cumulative area starts at zero. For each pair of consecutive finite grid
values, add the trapezoid of width step. A missing or NaN point breaks the
segment. The accumulated total carries across the break. Compute with
binary64 precision and stable summation.

## Output

Write UTF-8 TSV to stdout. The tab-separated header is

```text
scope	name	channel	time	value	mean	sd	area	valid
```

Output all station rows before group rows. Within each scope, sort names
lexicographically, then use input channel order, then ascending grid time.
Use `station` or `group` as the scope. Empty inventories output the header.
Print missing as `NA`, sensor failure as `NaN`, and finite values with up to
12 significant digits. Render either sign of zero as `0`. Time and valid are
decimal integers. Equivalent finite decimal representations are accepted.
