import math
from spread import summarize

small = summarize(iter([1.0, 2.0, 3.0]))
assert small["count"] == 3 and small["mean"] == 2.0
assert math.isclose(small["variance"], 2 / 3, rel_tol=1e-12)
offset = summarize([1e12, 1e12 + 1.0, 1e12 + 2.0])
assert math.isclose(offset["variance"], 2 / 3, rel_tol=1e-12)
