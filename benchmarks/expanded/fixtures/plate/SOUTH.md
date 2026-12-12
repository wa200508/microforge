# South survey capture

South files use exactly these top-level fields:

- `id` is `plate-` and exactly three decimal digits.
- `at` is an integer Unix timestamp in seconds from 946,684,700 through
  946,684,999. Both applications agree on UTC.
- `mode` is `survey` or `detail`.
- `cells` is a nonempty rectangular array, 1–12 rows and 1–12 columns.
  The outer axis is northing, from south to north. Each inner row
  goes west to east.
- A cell is a signed integer micrometre reading in −100,000 through
  100,000, null for no observation, or the literal string `fault` for
  an observation rejected by the sensor.

Integer fields exclude booleans.
