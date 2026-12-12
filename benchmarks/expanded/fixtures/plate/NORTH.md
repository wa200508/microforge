# North survey capture

North files use exactly these fields:

- `plate` is `P#` and exactly three decimal digits.
- `tick` is a signed integer count of half-seconds since the Unix second
  946,684,800. Its range is −200 through 398.
- `profile` is integer 9 for survey and 2 for detail.
- `scan` is a rectangular array, 1–12 outer entries and 1–12 elements
  per entry. The outer axis is easting, from east to west. Each inner
  entry goes north to south. This is a different axis order and direction
  from South.
- Numeric cells count 8 micrometres per unit and are signed integers in
  −12,500 through 12,500. Question mark `?` means no observation.
  Exclamation mark `!` means a rejected observation.

Integer fields exclude booleans.
