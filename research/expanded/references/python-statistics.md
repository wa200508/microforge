# Python statistics on stored numeric values

The Python standard library `statistics` module distinguishes sample
variance (`variance`) from population variance (`pvariance`). Population
variance divides by the full number of observations. `pvariance` accepts
an iterable and uses its own accurate mean when no second argument is
supplied. A known mathematical population mean can be supplied as the
optional second argument, but an already rounded estimate can change the
result when the spread is tiny relative to the offset. A constant
nonempty batch has zero population variance. The sample statistic
requires at least two observations.

`statistics.mean` and `statistics.fmean` both compute arithmetic means.
The latter converts values to float. `math.fsum` helps preserve cancellation
in floating-point sums, but it cannot recover information already lost to
rounded products. A raw second moment may overflow or round to the same
number as the squared mean. Python's statistics operations avoid that
formulation for ordinary finite float inputs. Application-level validation
still determines what inputs are allowed.
