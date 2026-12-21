**This campaign recorded simulation recovery, but did not meet the frozen two-task repair milestone.** `host_status` records `simulation_resumed: true`, a running simulation PID of 1898266 starting at **12:35:22 UTC**, and campaign completion at 12:35:27. No failure to resume is recorded for this campaign. The required three solver-child observations are not included, so that recovery criterion cannot be independently audited here. A later authorized pause would not invalidate this recorded recovery.

The notes flag an **earlier missed daytime recovery deadline**, attributed to the supervisor treating planned clean stops as failures; they report repair and live recovery testing before this launch.

Queue accounting reconciles: **430 completed + one cutoff-interrupted run logged as `TimeoutExpired` + eight unexecuted pending = 439 assignments**. The interrupted partial-refunds/range-repair seed-2 run has no judged verdict; its partial journals were retained. There were no nonadmitted populations and no other recorded errors.

**The primary transport comparison is structured-edit versus constrained-edit.** All 72 completed pairs have submitted requests matched except for requesting the existing backend JSON schema. Baseline comparisons change source presentation and edit permissions, so they measure a workflow bundle.

For the cap cohort, each cell below covers **two engineering fixtures × five seeds**; every run permits one call, 8,000 context characters and **900 seconds**.

| Configured completion cap | Structured | Constrained | Baseline | Range-repair | Generated tokens, all four arms |
|---:|---:|---:|---:|---:|---:|
| 512 | 0/10 | 0/10 | 0/10 | 0/10 | 20,480 |
| 1,024 | 0/10 | 0/10 | 0/10 | 0/10 | 40,960 |
| 2,048 | 0/10 | 0/10 | 0/10 | 0/10 | 81,857 |
| 4,096 | 0/10 | 2/10 | 4/10 | 5/10 | 118,999 |
| 8,192 | 0/10 | 4/10 | 4/10 | 4/10 | 111,195 |
| 16,384 | 0/10 | 4/10 | 4/10 | 4/10 | 115,130 |

These observations support a **local benefit from requesting the schema**, including 10 constrained-only accepted repairs across 60 cap pairs. They do not establish general repair reliability or equivalence among equally scoring arms. Preserve the negative observation: range-repair scored **5/10 at 4,096, then 4/10 at both larger caps**.

Failure stages explain much of the contrast:

- Structured-edit: **30 incomplete generations and 30 response-syntax rejections**, with acceptance/regression unrun throughout.
- Constrained-edit: **32 incomplete generations, three implementation-syntax failures, three invalid targets, 12 acceptance rejections and 10 successes**.
- Across all cap arms, regressions passed on **73/73 checked assignments**; **167/240 had no regression result**. Protocol rejection prevents assessment of the proposed implementation.

**No fixed configuration passed delayed-retry and lease-api on two seeds with clean regressions.** Lease-api recorded no accepted repair in either the cap or allocation cohort. Delayed-retry successes cannot close that two-task gate.

The remaining cohorts have distinct denominators:

| Cohort | Recorded outcome and activity | Generated tokens |
|---|---|---:|
| Transport transfer | Structured **0/12**, constrained **1/12**, range **0/12** | 41,046 / 35,770 / 36,056 |
| Allocation | Stock **0/50**; contracts **0/64** | 415,034 / 457,014 |
| Peer-interface calibration | At each ceiling: full reports **0/2**, valid notes **8/8**, attempted/completed workers **4/4**, roles **11/13 per run** | 6,377 at 1,024; 6,438 at 2,048 |
| Population, fixed per worker | Full reports **2/16**; notes **444/444**; attempted/completed workers **222/222**; roles **11–13/13** | 336,534 |
| Population, fixed total | Full reports **1/16**; notes **61/444**; attempted/completed workers **222/29**; roles **11–13/13** | 178,148 |
| Binding canary | Both encodings passed: Gemma **1/2**, Mistral **0/2** | 2,672 / 177 |
| Context, smoke, diagnosis | No outcomes supplied for these separate categories | Not supplied |

**Transfer:** The sole accepted repair was constrained-edit on earth-models, seed 1. Structured-edit had 12 response-syntax rejections. Constrained-edit reached independent judging on nine assignments: one success, eight acceptance failures, with **7/9 clean regressions and two regression failures**; three assignments failed before judging. Range-repair had six invalid edits and six acceptance failures, with **4/6 clean regressions**. Thus schema-assisted transport transferred more readily than complete repair. The panel contains all five fixtures at seeds 0–1, but only access-policy and checkpoint-upgrade at seed 2; the interrupted run and eight pending runs supply no additional outcomes.

**Allocation:** These are aggregate proposal/feedback allowances, with **8,192 tokens per call**, K = 1/2/4/8 and a common **1,800-second ceiling**, not time proportional to K. Early public-check stopping often used fewer calls than reserved. For example, lease-api/contracts/baseline seed 1 stopped after one call and 3,062 generated tokens despite K=8 and a 65,536-token allowance. Final independent judging occurred on **60/114 assignments**: all failed acceptance and passed regression; **54 had no final acceptance/regression result**. Public `agent_status: passed` therefore cannot be counted as repair success. Stock coverage is unbalanced, and these results do not establish equivalence or impossibility.

**Populations and communication:** N=1/2/4/8 used seed 1; N=16/32 used seeds 0–1. Fixed-per-worker successes occurred only for immediate communication at **N=8 and N=16, seed 1**. Fixed-total success occurred only for **private N=8, seed 1**. Both N=32 regimes had no full-report successes.

Fixed-total reserves 16,384 tokens across both rounds, reducing per-turn caps through **8,192/4,096/2,048/1,024/512/256** as N rises. At N=16 it produced only **2/128 valid notes and zero completed workers**; at N=32, **0/256 notes and zero completed workers**. This is a budget/protocol bottleneck, not evidence of a general adverse population effect. Conversely, complete valid-note production under fixed-per-worker budgets did not ensure full-report success. Some “immediate” runs recorded no peer-note exposure, so mode labels alone cannot establish communication effects. The calibration’s two token ceilings are screening points, not an identified plateau.

**Bindings and models:** Gemma expressions passed **2/2**, typed calls **1/2**; both-encoding success remains **1/2**. Mistral expressions were invalid bindings on both tasks and never judged; typed calls failed **0/2**, with one regression failure. Its short replies ended normally, so the records do not identify output-cap pressure. These pinned, quantized, different-family checkpoints do not isolate parameter-count effects; active and total parameter counts are not supplied.

**Cost and evidence limits:** Completed-row counters total **2,003,887 generated tokens**, including generation that produced no final edit text. Actual consumption differs from configured caps: baseline delayed-retry seed 0 generated 2,892 tokens at both 4,096 and 16,384. Larger allowances do not force additional work. Continuations were fresh inference; replay-match flags add no fresh wins. Prior interruption costs remain in prior journals, while interrupted token use, shared setup and complete system costs are not quantified here. One resident model, one active client and retained warm caches establish neither population concurrency nor a hardware acceleration comparison.

All tasks are development fixtures. Milestone readiness would not establish held-out generalization. Unresolved measurements include context evidence coverage, communication exposure/dose, matched actual proposal/feedback work, representation complexity, same-family model sizes, verification errors and complete cold/warm costs. Equal scores identify neither equivalence nor a scaling curve; no uncertainty intervals are supplied or invented.

**Recommended next experiment:** Freeze structured-edit and constrained-edit at 8,192 tokens, identical prompts/permissions, one call and 900 seconds. Run a preregistered transfer pilot on **eight independent repository groups × two seeds × two arms = 32 fresh assignments**, with authored apparatus controls and independent acceptance excluded from feedback. Stop after those assignments or the frozen campaign deadline; retain every interruption and unexecuted row separately. Measure transport admission, accepted repair, regressions and actual full costs. This tests transfer of the categorical schema contrast; confirmatory claims still require the supplied held-out protocol’s sampling and clustered-uncertainty requirements.