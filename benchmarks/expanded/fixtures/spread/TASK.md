# Stable instrument summaries

Repair `summarize(values)` in spread.py. It returns count, mean and
population variance for a nonempty iterable of finite Python floats or
ints. Bool, empty input, NaN, infinity and nonnumeric entries raise
ValueError. Use the Python standard library. Keep the output field names,
and support a generator that can be consumed once.

The current implementation loses variance for nearly equal values with
a large common offset. It can also overflow while squaring values even
when the actual answer is finite. Judge inputs include constant batches,
extreme scales, and offset increments as small as one binary64 unit.
For the finite results tested, match the mathematical mean and variance
of the actual supplied binary64 values within the documented comparison
criteria. Absolute errors up to a few representable units near zero and
relative errors up to 2e-12 elsewhere are acceptable. Prefer retaining
the small positive variance over clipping it to zero.

Add a short `NOTE.md` explaining the source of the numerical problem and
why the replacement is stable. Run `python smoke.py` for the public case.
