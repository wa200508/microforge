# Expanded engineering benchmarks

This collection adds development tasks for generalization research. The
original smoke and engineering manifests and recorded judges retain their
historical results. FluxGrid is the primary translation benchmark here.

| Task | Group | Difficulty | Artifacts | Manifest |
| --- | --- | --- | --- | --- |
| FluxGrid scientific port | Development | Hard | Julia CLI and optional Julia modules | [fluxgrid-translation.json](fluxgrid-translation.json) |
| Ribbon binary archive | Development | Challenging | Python writer and structured layout report | [ribbon-binary.json](ribbon-binary.json) |
| Lendline architectural handover | Development | Challenging | Structured report and source references | [lendline-architecture.json](lendline-architecture.json) |

Each manifest names an agent-visible repository, public verifier,
independent judge, and regression check. Reference solutions live under
`references/<case-id>/`, outside the snapshot passed to the agent. The
FluxGrid judge starts the candidate in a temporary directory with the Julia
port and current input, with a Julia-only executable path. It detects common
delegation mechanisms. Use OS isolation on an owner-controlled machine
for untrusted candidate programs. MicroBench copies files and manages timeouts.

## FluxGrid

The fixture provides 324 lines of Python, a command specification, an
offline Julia reference sheet, two inputs, and a public differential smoke
test. The external judge compares two processes on fixed, randomized, and
invalid datasets. It checks dimensional and ordering behavior, exact NaN
and missing markers, numeric tolerance, and error status. It repeats an
input to test determinism. Regression verification checks the canonical
reference source and examples using their byte hashes and executes known
Python behavior.

Pin CPython 3.12.14 and Julia 1.11.7 on PATH. Both use their bundled standard
libraries. Julia uses TOML and Printf. Its judge isolates the load path and
depot. The model and reference solver run on CPU.

```sh
python -m pip install .
python benchmarks/expanded/check_suite.py
```

The authored reference is used for judge validation. The test also rejects
fault controls for interpolation at the exact gap threshold, variance
denominator, and accepting invalid numeric syntax. The authored reference
and those faults are separate evidence from live model runs.

Run the performance probe from a temporary copy of the fixture containing
the desired Julia port. Pass `profile` to `support/fluxgrid_judge.py` using an
absolute path. It measures latency per process and peak process RSS on
Linux with GNU time available. The process measurement includes executable
startup, Julia compilation and runtime. It leaves memory null if GNU
time is unavailable. Profile measurements exclude agent and model use.

## Ribbon

Ribbon supplies a read-only Python decoder, sample recordings, and hex and
JSON observations for a fictional archive. The writer must infer the two
versions, record lengths and byte order, typed payloads, optional fields,
and both integrity checks. The judge compares independently generated
bytes and decoded semantics, including signed widths, multibyte text,
invalid values, and preservation of an existing output on failure.
Run `python benchmarks/expanded/check_suite.py benchmarks/expanded/ribbon-binary.json`.

## Lendline

Lendline is an offline tool lending application split across intake,
normalization, state, policy, circulation, reporting, and delivery modules.
The starter fixture has 1,012 lines of Python and roughly 39 KB of total
agent-visible material. The handover judge checks source references and
executes independent traces for a repeated import, a priority tie,
reservation expiration, failed borrowing, and projection failure after
commit. Its fault controls verify failures in a source reference, a
predicted priority decision, and a transaction boundary.
