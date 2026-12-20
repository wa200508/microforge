# Daytime response-curve campaign, December 20

This is a predeclared development campaign for the `larger-model-benchmarks`
branch. It implements the next token, context, proposal-allocation and peer
population measurements under the [project measurement standard](measurement-policy.md).
The user's deadline is **18:00 America/New_York on December 20, 2026**.
Execution state and measured outcomes are recorded separately from this design.

## Frozen comparisons

| Cohort | Design | Entries |
| --- | --- | ---: |
| Completion cap, Gemma | Seven Python engineering tasks × five seeds × baseline/scaffold × 512/1024/2048/4096/8192/16384 tokens | 420 |
| Completion cap, Mistral | Queue/API × two seeds × the same workflows and six caps | 48 |
| Context | API/access/refunds/earth × three seeds × baseline/hybrid × 1000/2000/4000/8000/16000 source characters | 120 |
| Allocation and public verification | API/refunds × three seeds × stock/public-contract checks × baseline/candidates/scaffold/scaffold-candidates × 1/2/4/8 attempts | 192 |
| Peer interface pilot | Two seeds × four per-turn caps (256/512/1024/2048); two workers, two private turns each | 8 |
| Population, conditional on pilot | Two seeds × 1/2/4/8/16/32 workers × private/immediate notes × fixed-per-worker/fixed-total reservations; two turns each | 48 |
| Binding canary | Spread/Relay × Gemma/Mistral, seed 5, both existing encodings | 4 |
| **Total backlog** | **A deadline-bounded queue, not a completion promise** | **840** |

Both completion-cap models have the same **900-second** task ceiling at all
six caps, one completion, and 8000 source characters. Fresh 4096/8192 points
belong to this cohort; the previous overnight points had different time
ceilings and cannot be pooled as a pure token intervention. Record actual
consumption, cap hits, empty output, parsing, public verification and final
acceptance/regression. A higher allowance need not cause more generation.

Context trials use one completion, 8192 output tokens and 900 seconds. The
editor and public verifier are unchanged between baseline and hybrid; hybrid
uses lexical source ranking. Record the initial source-context digest,
character count and fully exposed paths. These are existing tasks of fixed
size; this does not test repository-size scaling or an oracle context.

Allocation trials reserve **8192 tokens per call**, `K` calls, and a common
1800-second task ceiling. These four existing workflows deduct each call's
reservation, so short replies cannot silently enlarge a later call's cap.
Baseline/scaffold can use public failure feedback; candidates/scaffold-candidates
make fresh proposals without that feedback. All stop at the first public
pass, then use independent final judging. Report actual calls alongside the
`K × 8192` reservation; a public false positive can stop the search early.
This measures the existing selection policy, rather than private best-of-K.
Higher K also shares the fixed time ceiling: report time censoring explicitly.

The contracts condition stages existing `engineering-cycle` public contract
checks, without counterexample generation, repair hints or extra references.
The selected source, task, authored replay, acceptance and regression checks
remain unchanged. Offline controls reject stock candidates and accept the
authored references. No independent-judge failures are sent back to a model.

The peer pilot measures whether the note protocol is usable. Population
trials are admitted only if the two 2048-token pilot seeds produce at least
**7 of 8 valid notes**. This gate ignores the independent role judge.
Nonadmitted populations are recorded separately and consume no inference;
they are not counted as failed architecture tasks. Pilot caps form their own
small protocol curve, with only two seeds on one fixture.

Population trials use the existing Lendline peer harness, invocation evidence
gate, three-note visibility limit and two rounds. Fixed-per-worker gives
2048 tokens per turn; fixed-total reserves 16384 tokens across all turns,
so each turn gets `16384 / (2N)` tokens. All turns have a 120-second ceiling.
Fixed-total arms can therefore fail the protocol at large N. Report scheduled
and dispatched calls, attempted workers, workers completing both turns,
valid notes, role coverage, communication exposures and final correctness.
Small populations cannot inspect all roles in two turns. Registered logical
workers are neither concurrent inference clients nor resident model copies.
This is one architecture fixture, not a general population law. The outer
report identifies GPU deployment and preserves the harness's inherited
`fresh_cpu` label as provenance rather than using it as a hardware claim.

Binding canaries retain the old finite catalogues and 4096-token, 420-second
per-encoding limits. They test repeatability at another seed; they do not
implement the proposed catalogue-size or composition curves. Other research
directions in the [register](measurement-register.json) retain their proposed
status. This campaign makes no new model-size, concurrency, causal-diagnosis,
scientific-prediction or held-out-transfer claim.

## Ordering, provenance and reporting

The queue first collects small complete curves: queue/API cap blocks,
API/access context blocks, peer pilot, Mistral controls, seed-zero allocation
blocks and smaller seed-zero populations. It then expands tasks, seeds and
populations. Duplicate treatments are removed. Cap and context levels are
shuffled with a fixed seed within task/seed blocks; cap workflow order
alternates. No outcomes change the queue beyond the declared peer gate and
the existing early-stop rules.

All requests are serial through the pinned local llama.cpp server, one
resident model, temperature 0.2. Model bytes, source, fixtures, trusted
support, prepared contracts, server image/arguments and exact treatments are
recorded before live work. Existing prompt caches are retained. These are
warm deployment observations, not matched cold-cache timing or CPU/GPU
speedups. Seven Python engineering cases are available; the two cases needing
Node are excluded. Do not edit frozen Python sources or fixtures mid-run.

`summary.json` separates completed, execution-error, pending and nonadmitted
rows. Per-entry private inference journals preserve partial usage.
`curve-points.json` contains observed treatments, outcomes and resources;
`aggregate.json` and `daytime-brief.md` retain cohort, workflow, cap, context,
attempt, public-check and population-regime boundaries. Case reports replay
before completion is recorded. Task/seed records remain available; repetitions
are not independent new tasks. The review must show coverage and uncertainty
limits before describing a response shape. No automatic curve fit or plateau
claim is generated from equal scores.

## Scripted lifecycle

The full launch command installs recovery and review timers before starting
the detached host. The host verifies frozen inputs, starts its independent
watchdog, exclusively owns PAUSE, and requests the solver's graceful stop
without a forced kill. It requires exit code zero before running benchmarks.
It restores Mistral, removes only its own marker and verifies simulation
restart during cleanup. The existing supervisor uses its validated periodic
checkpoint, recomputing the short interval after that checkpoint.

Testing stops at **17:45**, including a running worker. The watchdog and a
separate systemd user recovery job enforce **17:50**, leaving recovery margin
before **18:00**. Recovery runs if the chat ends or the runner dies. Three
consecutive execution/backend errors also stop the campaign. At **18:05** a
separate read-only Codex CLI job reviews normalized results without tools,
new testing, source edits or publication. Direct JSON/Markdown summaries
remain available if that optional language-model review fails.

```sh
.venv/bin/python research/overnight/daytime.py --check-controls
.venv/bin/python research/overnight/host.py --check-controls
.venv/bin/python research/overnight/launch_daytime.py --state research/overnight-runs/2026-12-20-day
.venv/bin/python research/overnight/daytime.py --state research/overnight-runs/2026-12-20-day --summarize
systemctl --user list-timers 'microforge-daytime-*'
```

Live state is gitignored under `research/overnight-runs/2026-12-20-day/`.
Check `plan.json`, `launch.json`, `host-status.json`, `host.log`,
`watchdog.log`, `daytime-brief.md` and `morning-review.md`. The historical
08:00 review stays scheduled for the completed overnight run; its input
identifies any newer authorized pause separately from historical recovery.
