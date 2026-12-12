"""Report concrete public counterexamples for the language-port case."""
import json
import subprocess
from collections import Counter

inputs = [
    ([{"ts": 13, "series": "later", "delta": 7},
      {"ts": -1, "series": "seriesB", "delta": -2},
      {"ts": -8, "series": "seriesA", "delta": 1},
      {"ts": -6, "series": "seriesB", "delta": 3}], 7),
    ([{"ts": 1, "series": "last", "delta": 2}, {"ts": 4, "series": "first", "delta": 3}], 9),
    ([], 5),
]
script = """
const { bucketize } = require('./buckets.cjs');
const pairs = JSON.parse(require('node:fs').readFileSync(0, 'utf8'));
process.stdout.write(JSON.stringify(pairs.map(pair => bucketize(...pair))));
"""
source = subprocess.run(["node", "-e", script], input=json.dumps(inputs), text=True,
                        capture_output=True, check=True)
expected = json.loads(source.stdout)
try:
    from buckets import bucketize
except ModuleNotFoundError as exc:
    if exc.name != "buckets":
        raise
    raise SystemExit(f"Implement buckets.bucketize(events, span). Public example: {inputs[0]!r} -> {expected[0]!r}")

for (events, span), wanted in zip(inputs, expected, strict=True):
    actual = bucketize(events, span)
    if actual != wanted:
        try:
            only_representation = json.dumps(actual) == json.dumps(wanted)
        except (TypeError, ValueError):
            only_representation = False
        if only_representation:
            evidence = {"kind": "json_array_pairs", "path": "buckets.py", "function": "bucketize"}
            print("MICROFORGE_DIAGNOSTIC " + json.dumps(evidence), flush=True)
        else:
            try:
                zipped = [[start, [list(pair) for pair in zip(keys, values, strict=True)]]
                          for start, (keys, values) in actual]
            except (TypeError, ValueError):
                zipped = None
            if zipped == wanted:
                evidence = {"kind": "mapping_columns_as_pairs", "path": "buckets.py", "function": "bucketize"}
                print("MICROFORGE_DIAGNOSTIC " + json.dumps(evidence), flush=True)
            else:
                try:
                    same_entries = len(actual) == len(wanted) and all(
                        start == expected_start and Counter(map(tuple, entries)) == Counter(map(tuple, required))
                        for (start, entries), (expected_start, required) in zip(actual, wanted, strict=True)
                    )
                except (TypeError, ValueError):
                    same_entries = False
                if same_entries:
                    evidence = {"kind": "preserve_inner_iteration", "path": "buckets.py", "function": "bucketize"}
                    print("MICROFORGE_DIAGNOSTIC " + json.dumps(evidence), flush=True)
        raise SystemExit(f"Counterexample for bucketize({events!r}, {span}):\nExpected {wanted!r}\nGot {actual!r}")

for invalid in (True, -1, 2**53):
    try:
        bucketize([], invalid)
    except ValueError:
        continue
    if invalid == 2**53:
        evidence = {"kind": "integer_upper_bound", "path": "buckets.py", "function": "bucketize",
                    "parameter": "span", "maximum": invalid - 1}
        print("MICROFORGE_DIAGNOSTIC " + json.dumps(evidence), flush=True)
    if invalid is True:
        evidence = {"kind": "exact_integer_type", "path": "buckets.py", "function": "bucketize",
                    "parameter": "span"}
        print("MICROFORGE_DIAGNOSTIC " + json.dumps(evidence), flush=True)
    raise SystemExit(f"Invalid span {invalid!r} must raise ValueError")
