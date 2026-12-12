# Offline Julia standard library notes

These examples use Julia 1.11 and standard libraries.

- `using TOML` and `TOML.parsefile(path)` read nested dictionaries with string
  keys. A TOML array is a vector. `Bool <: Integer`, so test for Bool explicitly
  when validating an integer field. Malformed files throw.
- `ARGS` holds command-line arguments. `println(stderr, message)` writes a
  diagnostic. `exit(2)` sets the process status.
- Array indices start at 1. `searchsortedfirst(times, time)` returns the first
  index with value at least time, or `length(times) + 1` if none qualifies.
  `sortperm(times)` returns indices, so observations can follow the same
  permutation as timestamps. In `start:step:stop`, stop is an upper bound.
- Julia native matrices store columns contiguously. A vector of TOML row
  vectors is time-major. Keep the axes explicit when building a matrix.
  `eachindex(a)` visits valid indices, and `axes(matrix, 2)` lists column indices.
- `Union{Missing,Float64}` can store missing observations and floating
  readings. Use `ismissing`, `isnan`, and `isfinite` for distinct cases.
  Ordinary comparisons involving missing can return missing. Julia's
  `missing` needs handling before a boolean condition.
- `tryparse(Float64, token)` yields `nothing` when parsing fails. Apply the
  input specification's lexical and finite checks as separate steps.
  Use an anchored regular expression with `occursin` to validate syntax.
- Mean and sample standard deviation can be computed in separate passes
  over finite observations. `sum` over a vector of floating values and
  `sqrt` are in Base. A specialized accumulator can improve cancellation.
- `using Printf` provides `@sprintf("%.12g", x)`. `join(fields, '\t')`
  produces a TSV row. Use explicit number formatting for missing and NaN.
- `include("helpers.jl")` resolves relative paths from the containing source
  file. Model-side programs should use the CLI and test the whole pipeline.
