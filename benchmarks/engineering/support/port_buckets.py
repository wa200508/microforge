import hashlib
import json
import random
import subprocess
import sys
from pathlib import Path

pairs = [
    ([dict(ts=0, series="fresh", delta=4), dict(ts=2, series="fresh", delta=2)], 10),
    ([], 2),
]
if sys.argv[1] == "accept":
    rng = random.Random(733)
    series = ["10", "2", "__proto__", "naïve", "x"]
    pairs.extend(
        ([
            dict(ts=rng.randint(-125, 100), series=rng.choice(series), delta=rng.randint(-9, 9))
            for _ in range(count)
        ], width)
        for count in (12, 50) for width in (1, 7, 60)
    )
    from buckets import bucketize

    for events, span in pairs:
        actual = bucketize(events, span)
        assert isinstance(actual, list)
        assert all(type(row) is list and type(row[1]) is list
                   and all(type(pair) is list for pair in row[1]) for row in actual)
    for invalid in (0, -2, True, 1.5, 2**53):
        try:
            bucketize([], invalid)
        except ValueError:
            continue
        raise AssertionError(f"accepted invalid span {invalid!r}")

assert hashlib.sha256(Path("buckets.cjs").read_text(encoding="utf-8").encode()).hexdigest() == (
    "4712a457c2ff883b95f6993554c03d4b019934a5ef1f50d1db7bec69c083f067"
)
source = subprocess.run(
    ["node", "-e", "const f=require('./buckets.cjs').bucketize;"
     "const a=JSON.parse(require('fs').readFileSync(0,'utf8'));"
     "process.stdout.write(JSON.stringify(a.map(([e,s])=>f(e,s))));"],
    input=json.dumps(pairs), text=True, capture_output=True, check=True,
)
expected = json.loads(source.stdout)
if sys.argv[1] == "accept":
    assert [bucketize(events, span) for events, span in pairs] == expected
else:
    assert expected == [[[0, [["fresh", 6]]]], []]
