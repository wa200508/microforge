# Expanded engineering benchmarks

This collection adds development tasks for generalization research. The
original smoke and engineering manifests and recorded judges retain their
historical results. FluxGrid is the primary translation benchmark here.

| Task | Group | Difficulty | Artifacts | Manifest |
| --- | --- | --- | --- | --- |
| FluxGrid scientific port | Development | Hard | Julia CLI and optional Julia modules | [fluxgrid-translation.json](fluxgrid-translation.json) |
| Ribbon binary archive | Development | Challenging | Python writer and structured layout report | [ribbon-binary.json](ribbon-binary.json) |
| Lendline architectural handover | Development | Challenging | Structured report and source references | [lendline-architecture.json](lendline-architecture.json) |
| MF-2400 recorder | Development | Hard | Driver integrated into collector | [mf2400-integration.json](mf2400-integration.json) |
| Workshop manufacturing planner | Development | Hard | Persistent planner CLI | [workshop-mrp.json](workshop-mrp.json) |
| Instrument summaries | Development | Localized | Stable numerical implementation and diagnostic note | [spread-stability.json](spread-stability.json) |
| Crew job scheduler | Development | Hard | Persistent scheduler with a command-line interface | [crew-scheduler.json](crew-scheduler.json) |
| Aster service integration | Development | Hard | Signed, resumable client integrated with an inventory cache | [aster-api.json](aster-api.json) |
| Plate survey interoperability | Development | Challenging | Bidirectional command-line bridge with loss reporting | [plate-interoperability.json](plate-interoperability.json) |
| Quarry import recovery | Development | Hard | Recoverable SQLite batch import and receipt publication | [quarry-recovery.json](quarry-recovery.json) |
| Rill network queries | Development | Moderate | Faster batch graph queries with the same observable behavior | [rill-optimization.json](rill-optimization.json) |
| Relay output plugins | Development | Hard | Extensible CLI report formats with an independently supplied plugin | [relay-plugins.json](relay-plugins.json) |
| Yard maintenance simulation | Development | Hard | Seeded discrete-event queue and outage simulator | [yard-simulation.json](yard-simulation.json) |
| Lendline checkout investigation | Architecture validation | Moderate | Repair and executable regression | [Variant generator](variants/materialize_lendline.py) |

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

The authoring checker has a 125-second default timeout per judge invocation.
Use `--seconds 240` on slower or shared CPUs. The flag changes the authoring
check's process timeout. Live experiment time limits remain in their profiles.

The authored reference is used for judge validation. The test also rejects
fault controls for interpolation at the exact gap threshold, variance
denominator, and accepting invalid numeric syntax. The authored reference
and those faults are separate evidence from live model runs.

Run the performance probe from a temporary copy of the fixture containing
the desired Julia port. Pass `profile` to `support/fluxgrid_judge.py` using an
absolute path. It measures latency per process and peak process RSS where
Linux `wait4` accounting is available. The process measurement includes
executable startup, Julia compilation and runtime. Profile measurements
exclude agent and model use.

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

The architecture-validation variant reproduces a checkout failure at the
exact reservation expiration time. Its judge runs earlier, exact, and
later checkouts and repeats a successful checkout to check idempotency.
It runs the submitted regression test against both the repaired code and
the separately staged original defective repository.

```sh
python benchmarks/expanded/variants/materialize_lendline.py /path/to/new-suite
python benchmarks/expanded/check_suite.py /path/to/new-suite/architecture-validation.json
```

## MF-2400

The fictional protocol has a mixed-endian frame, a rotating check value,
a sequence modulus of 251, two firmware handshakes, calibration, two
measurement scales, and asynchronous alarms. Public verification uses
one fixed transcript. The independent emulator exercises fragmented input,
bad checks, stale replies, busy and timeout recovery, rollover, mode
selection, and uncertain commits. The case executes the existing collector
with the candidate driver over an in-process link.

## Workshop planning

The end-to-end judge exercises purchasing, multilevel recipes, frozen
material requirements, reservations, persistent orders, machine slots,
production cost, cancellation, and invalid transitions. Each CLI
invocation opens a fresh process. The direct assignment gives the agent
freedom to choose a software architecture. A separate supplied
decomposition and component verifiers are used by the swarm experiment.

## Instrument summaries

The fixture computes population variance from raw moments and loses
precision for large offsets. The judge uses a high-precision Decimal
reference with controlled seeded inputs. It covers constant series,
overflow-prone magnitudes, near-zero variance, very small values, and
ordinary behavior. The reference and the agent receive no extra packages.

## Crew scheduler

The judge opens multiple scheduler instances against the same database and
uses a thread barrier to coordinate competing claims. It checks dependency
and priority ordering, capacity limits, cancellation, lease expiration,
retry, failure propagation, and restart. An active cancelled job holds
capacity until its worker acknowledges it or the lease expires.

## Aster service

The supplied manual specifies a fictional HTTP service. The independent
loopback server verifies signed requests and exercises expiring tickets,
opaque pagination, rate limits, malformed records, and an interrupted
reply after a successful submission. It checks that retries preserve the
idempotency key and that a partial refresh preserves the existing cache.

## Plate survey interoperability

Two survey workstations store the same measurements with different axes,
units, timestamps, identifiers, enumerations, and missing-value conventions.
The judge checks exact conversions, signed rounding and its loss report,
dimension and input validation, and seeded round trips. Both workstation
formats are documented in the fixture.

## Quarry batch import

Quarry has an existing SQLite ledger and a file-based receipt. Five process
termination hooks exercise the intervals before and after database commit,
receipt staging, and publication. The judge starts a fresh process for each
operation and interrupts recovery again after publication. It checks
idempotent re-import, conflicting inputs, recovery without source files,
payload validation, and preservation of data written by the earlier CLI.

## Rill network queries

The judge compares results with the pinned starter algorithm across seeded
networks with changing topology, isolated stations, repeated edges, and
unknown identifiers. It limits adjacency reads on increasing graph sizes
and checks a relative CPU speedup on equivalent large batches. A separate
profile records repeated CPU times and peak traced Python allocations.

## Relay output plugins

Relay starts with two formats coupled to the CLI. The case requires
backward-compatible format registration, option isolation, and cleanup
when opening or formatting fails. The independent judge imports a
downstream plugin through the published CLI and verifies the public
interface through separately written lifecycle probes.

## Yard maintenance simulation

Yard schedules prioritized jobs across machines that suspend and resume
work during outages. The judge compares complete traces with a tick-by-tick
oracle on small seeded workloads and checks a sparse 900-million-tick
scenario against a fixed analytical result. Fault controls exercise queue
priority, processing time, and simultaneous event order.
