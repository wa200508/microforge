# Overnight follow-up, December 20–21

Status: predeclared after reviewing the daytime results. The user authorized
another overnight batch with the simulation restored by **08:00 Eastern on
December 21, 2026**. This campaign follows the
[measurement standard](measurement-policy.md) and preserves the original
[daytime design](daytime-omnibus.md) and verdicts.

## Daytime observations and operational repair

The [sanitized observations](results/daytime-20261220.jsonl) contain 690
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
The [patch](overnight/supervisor-maintenance.patch) records only this change,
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
