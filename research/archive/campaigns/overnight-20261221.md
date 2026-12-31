# Overnight follow-up, December 20–21

Status: completed at the frozen cutoff on December 21: **430 completed,
one cutoff interruption and eight unexecuted assignments**. The simulation
restarted at **07:35:22 Eastern**, before the authorized 08:00 deadline, and
the read-only review completed successfully. The design below was predeclared
after reviewing the daytime results. This campaign follows the
[measurement standard](../../measurement-policy.md) and preserves the original
[daytime design](daytime-20261220.md) and verdicts.

## Overnight results

The [sanitized observations](../../results/overnight-20261221.jsonl) retain all 430
completed entries, exact cutoff/pending accounting, model/server provenance,
submitted-request hashes, paired outcomes and recovery evidence. The
[automated review](../../results/overnight-20261221-review.md) is preserved separately;
its interpretation is not a substitute for the observations. Completed rows
used **1,443 inference calls and 2,003,887 generated tokens**. Additional
interrupted generation remains unknown rather than being charged as zero.

The complete two-task/five-seed transport grid has ten assignments per cell,
one call, 8000 source characters and a common 900-second ceiling:

| Cap | Structured JSON | Schema-constrained JSON | Baseline | Range blocks |
| ---: | ---: | ---: | ---: | ---: |
| 512 | 0/10 | 0/10 | 0/10 | 0/10 |
| 1024 | 0/10 | 0/10 | 0/10 | 0/10 |
| 2048 | 0/10 | 0/10 | 0/10 | 0/10 |
| 4096 | 0/10 | 2/10 | 4/10 | 5/10 |
| 8192 | 0/10 | 4/10 | 4/10 | 4/10 |
| 16384 | 0/10 | 4/10 | 4/10 | 4/10 |

All **60 primary pairs** had identical submitted messages, seeds and output
caps; only the native schema request differed. Schema-constrained editing
passed **10/60 versus 0/60** for unconstrained structured JSON. All ten wins
were queue repairs. At the three larger caps the free JSON arm produced
response-syntax rejections on all 30 assignments; at the smaller caps it
produced 30 incomplete generations. Schema enforcement helped this specific
transport interface reach correct repairs, while still allowing invalid
targets, invalid implementation syntax and behaviorally incorrect edits.
Baseline and range comparisons change the edit interface and, for baseline,
source presentation; they do not isolate native schema enforcement.

A subsequent [syntax-only archived-response diagnostic](../../results/overnight-20261221-json-envelope-diagnostic.json)
qualifies the practical interpretation: all 30 free-JSON replies at caps
4096/8192/16384 start with Markdown fences. Strict `json.loads` rejects them;
the existing permissive JSON extractor recovers a nonempty `edits` object
with the requested field names from every reply. No recovered edit was
applied, compiled, executed or independently judged, and no original verdict
was changed. This does not establish any recovered repair. The measured
schema advantage is relative to the existing strict structured-edit parser;
an advantage over a robust free-decoding baseline remains unmeasured.

The subsequent [framing-only replay](../../results/overnight-20261221-envelope-replay.json)
extracts each sole fenced block verbatim and runs the original editor and
independent checks, preserving generated JSON/edit contents and original live
verdicts. It recovers **11/30 accepted repairs**, all on the queue task.
Twenty-one candidates reach judging; ten fail acceptance, all on the API
task. Nine stop before judging. The original schema-constrained arm passed
10 of these 30 higher-cap assignments. This post-result replay shows that
fence handling materially explains the apparent schema advantage on this
panel; it is not fresh inference, a demonstration that robust free decoding
is superior, or a new set of live wins. The API semantic failures remain.

The observed cap responses are not a universal threshold, optimum or
plateau. Baseline scored 4/10 at each of the three larger caps; range blocks
scored 5/10, then 4/10 and 4/10. Configured caps do not force additional
generation. No cap configuration passed the API task, so the two-task,
two-seed readiness milestone remains unmet.

Transfer completed 36/45 assignments: each line-edit workflow completed 12
assignments. Schema-constrained editing passed **1/12**, structured JSON
**0/12**, and range blocks **0/12**. The sole win was earth-models, seed 1.
All 12 completed transfer pairs also matched submitted requests except for
the schema. Combined across the two distinct cohorts there were 72 matched
pairs, 11 constrained successes and zero unconstrained successes; retain the
cohort/task breakdown. These are reused development fixtures. Transfer
coverage includes all five tasks at seeds 0–1 and access/checkpoint at seed 2;
one partial-refunds assignment was interrupted and eight assignments were
unexecuted. Neither supplies a judged failure or a win.

All 114 allocation continuations completed, with **zero independent accepted
repairs**. Public checks still sometimes admitted wrong candidates and ended
the search early; configured K=8 could therefore use only one call. This is
evidence about the tested proposal/feedback and stopping policies, not proof
that additional actual proposals or better public evidence cannot help.

All 32 population continuations completed, with **three full-report passes**:
seed 1 at N=8/immediate/fixed-per-worker, N=16/immediate/fixed-per-worker and
N=8/private/fixed-total. The prior daytime N=1/2/4/8 seed-zero panel had no
full-report pass. N=32 did not pass on either seed. At fixed total budget,
N=16 and N=32 reduced per-turn allowances to 512 and 256: this overnight
panel produced 2/128 and 0/256 valid notes respectively. At fixed per-worker
budget, every scheduled note was valid, but most reports still failed.
These distinguish protocol capacity from correctness, without establishing
a general population benefit, a monotonic curve or a causal communication
advantage. All workers used one serial inference client on one fixture.

Binding canaries passed both encodings for Gemma/Relay only. Gemma/Spread
passed expressions but failed typed calls; Mistral passed neither encoding
on either task. Four entries contain eight calls; representation/model
comparisons must retain those arm-level outcomes.

Operational recovery succeeded: the host released PAUSE at 07:35:03, the
checkpoint-validating supervisor restarted the simulation at 07:35:22, and
the host confirmed recovery at 07:35:27. The watchdog then exited after
seeing the recovery record. The export independently confirmed the running
container and actual solver child after 08:45. The host's three successive
child checks are implemented in code; its log retains only the final
confirmation, rather than three separately timestamped observations.
The earlier daytime recovery failure remains documented below.

The framing replay closes the cheap syntax diagnostic. Next, use a robust
free-decoding control and investigate a concrete semantic failure mechanism,
then test the resulting procedure on independent tasks. The current
results support a local transport benefit; they do not establish broad
repair reliability. No further campaign was launched for this publication.

## Daytime observations and operational repair

The [sanitized observations](../../results/daytime-20261220.jsonl) contain 690
completed entries, one cutoff interruption and 149 unexecuted entries from
the 840-entry queue. Completed entries used 915 inference calls and
1,822,637 reported generation tokens; interrupted work has additional cost
retained in private journals. The file contains configuration, outcomes and
resources, without raw replies, patches or private verifier logs.

Gemma completed the entire seven-task, five-seed cap grid, with a common
900-second ceiling and one completion per assignment:

| Cap | Baseline / 35 | Scaffold / 35 |
| ---: | ---: | ---: |
| 512 | 0 | 0 |
| 1024 | 0 | 0 |
| 2048 | 5 | 1 |
| 4096 | 10 | 6 |
| 8192 | 8 | 5 |
| 16384 | 9 | 6 |

These are nonmonotonic development observations, not an optimum or plateau.
Many low-cap replies were truncated or empty. Larger caps also exposed
invalid edits and incorrect implementations. Mistral passed 0/48 queue/API
assignments. The context panel passed 1/120, but many configured caps exposed
identical small snapshots; it does not identify a context-capacity curve.
Allocation passed 0/78 and population reports 0/16; keep parsing, public
selection, role coverage and independent correctness separate. No fixed
workflow passed both queue and API on the two-seed milestone.

The **18:00 simulation restoration deadline was missed**. The runner
released its PAUSE marker at 17:45, but the simulation supervisor had counted
the clean maintenance shutdown as its fifth failure and exited. Neither the
runner nor its independent recovery jobs could restart that halted supervisor.
The 18:05 review correctly flagged recovery as unconfirmed; its original
artifact and all failure logs remain intact.

At 20:11 the existing periodic checkpoint validated at simulation time
46334.021041298001. The exact halt event was inspected, its marker archived,
and the existing supervisor restarted. A small deployed-script correction
now excludes a zero-exit stop while PAUSE exists from the failure count;
unplanned zero-exit and nonzero stops still halt after five failures.
The [patch](../../overnight/supervisor-maintenance.patch) records only this change,
preserving existing changes in the Thea/Gaia checkout. No solver parameters,
HDF5 snapshots or science configuration were edited.

`supervisor_controls.py` runs the actual deployed script with fake Docker,
GPU and sleep commands: six planned stops complete without a halt; five
unplanned or nonzero stops still halt. A live detached cycle then verified
graceful exit zero, supervisor PAUSE acknowledgement, checkpoint validation,
restart and three observations of the actual solver child. It completed at
20:18:53 Eastern. The runner now waits for that acknowledgement before
benchmarking, preserves legitimate halt markers, can restart an absent
nonhalted supervisor, and records recovery errors explicitly. Docker process
inspection includes the PID column required by Docker. The earlier exploratory
cycle logs are retained rather than counted as scientific trials.

## New frozen queue

| Cohort | Design | Entries |
| --- | --- | ---: |
| Transport cap | Queue/API × five seeds × four workflows × six caps, 512 through 16384 | 240 |
| Transport transfer | Other five Python fixtures × three seeds × three line-edit workflows, 8192 tokens | 45 |
| Peer recalibration | Two seeds × 1024/2048 tokens, two workers and two rounds | 4 |
| Allocation continuation | Every unfinished daytime allocation, including one fresh restart of the cutoff assignment | 114 |
| Population continuation | Every unfinished daytime population treatment | 32 |
| Binding canaries | Four unfinished model/task entries, two encodings each | 4 |
| **Total backlog** | **A bounded queue, not a promise of completion** | **439** |

The primary transport comparison is `structured-edit` versus
`constrained-edit`. Both use the existing typed line-operation contract,
identical system/user messages, source excerpts, edit permissions and public
verifier; the latter requests the existing backend JSON schema. The
`range-repair` arm uses text range blocks over the same source excerpts and
permissions. Baseline is a bridge control with a different source presentation
and anchor-edit interface, so that comparison measures a workflow bundle.
All are unchanged supported strategies. No private-judge diagnostics become
new schemas, hints or public checks.
The runner hashes submitted messages and schemas before inference;
`transport-pairs.json` verifies matching prompts, seeds and token caps and
flags any pair that differs beyond the schema request. No raw prompts are
added to the public metadata.

Every transport assignment has one completion, 8000 source characters,
900 seconds and the selected per-call cap. The six cap levels are
512/1024/2048/4096/8192/16384. Cases and seeds are paired; levels and workflow
order are deterministically shuffled within blocks before inference.
The source/task/judge/editor inputs, model hashes and existing expanded
study implementations must match the daytime campaign before continuation
is admitted. Orchestration/reporting changes are recorded as a new campaign.

Continuation runs are fresh assignments in separate directories. Each cites
its prior campaign/entry; the original interruption, returned tokens and
reservations remain charged in the old journals. Completed daytime runs are
not silently rerun or counted as new wins. Allocation retains public early
stopping and 8192-token per-call reservations at K=1/2/4/8. Population retains
private/immediate notes, two rounds, fixed-per-worker/fixed-total regimes,
and the declared validity-only admission gate, using fresh 2048-token pilots.
Binding arms retain their existing catalogues and 4096-token limits.

The queue prioritizes seed-zero transport curves, peer controls and binding
canaries, then missing N=16 population points, seed-one transport curves,
remaining allocation/population blocks, further transport seeds and transfer.
It does not adapt to private correctness. New trials retain failures and
pending/cutoff rows separately. Repeated seeds do not create new repositories;
transfer here remains development evidence.

## Scripted lifecycle and review

The full launch freezes model/task/judge/study hashes, the simulator control
scripts, exact queue and the passed live recovery control. It installs
independent recovery and review timers before detaching. The host exclusively
owns PAUSE, requests a graceful stop without a forced kill, requires exit
zero and supervisor acknowledgement, then runs one inference client at a
time. Cleanup restores Mistral, releases only its marker and confirms the
solver child is running. The existing checkpoint validator remains in charge
of restart selection. No legitimate halt marker is automatically removed.

**Testing stops at 07:35; watchdog and independent recovery run at 07:40**,
leaving twenty minutes before the **08:00** restoration deadline and read-only
review. Recovery services retry on failure; explicit failure status and logs
remain available if restoration cannot safely succeed. A detached watchdog
also handles parent death. Three consecutive infrastructure/backend errors
stop the queue. None of these depend on the chat staying active.

```sh
.venv/bin/python research/overnight/night.py --check-controls
.venv/bin/python research/overnight/host.py --check-controls
.venv/bin/python research/overnight/supervisor_controls.py --script /home/gus/software/thea_gaia/workspace/simulations/denton_2026/reconstruction/runs/production_collision_cold400k_v1/supervise_collision.sh
.venv/bin/python research/overnight/night.py --launch \
  --state research/overnight-runs/2026-12-20-night \
  --previous-state research/overnight-runs/2026-12-20-day \
  --recovery-control research/overnight-runs/2026-12-20-recovery-cycle-ack \
  --restore-at 2026-12-21T08:00:00-05:00
```

Check the gitignored state directory's `plan.json`, `host-status.json`,
`host.log`, `watchdog.log`, `campaign-brief.md`, `curve-points.json` and
`morning-review.md`. Summaries do not fit laws, infer equivalence from equal
scores or pool task cohorts. The review receives checkpoint and server
metadata, stage counts and input-processing measurements as well as outputs.
Keep original and continuation campaign boundaries visible in any combined
analysis, and do not edit frozen Python sources or fixtures while running.
