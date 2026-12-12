# Plate survey interoperability

Implement `convert(source, document, *, rounding=False)` in `bridge.py`.
Source is `south` or `north`. Return
`{"data": DESTINATION_DOCUMENT, "loss": REPORT}`. Follow the two device
manuals for each document and preserve both applications.

Exact mode is the default. Raise ValueError if input is invalid or any
value cannot be represented exactly in the destination. With rounding,
South cells convert to the nearest multiple of 8 micrometres, with ties
away from zero. North half-second timestamps round down to an earlier
whole second. Reject invalid data in either mode.

Each lossy cell has one report entry
`{"path":"cells/ROW/COLUMN","from":MICROMETRES,"to":TICKS}`, where indices
are zero-based and refer to the source South matrix. Report them in
source row order and then column order. A lossy timestamp has one entry
`{"path":"tick","from":TICKS,"to":UNIX_SECONDS}`. Report only values that
lose information. Preserve missing and fault meanings exactly.

The CLI `python bridge.py SOURCE < file.json` reads one input from stdin
and prints the result. An optional `--round` enables rounding. Invalid
input exits 2 and writes `invalid survey` to stderr with no stdout.
Neither way of invoking the bridge may modify the input object.

Run `python smoke.py` for an exact non-square example.
