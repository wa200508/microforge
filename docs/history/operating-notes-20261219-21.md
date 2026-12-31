> Historical session record. Live status and operating commands are in the [operations guide](../operations.md).

# Handoff: larger-model smoke benchmark runs

## Branch / setup
- Active branch: `larger-model-benchmarks` (based on `main`).
- Project set up with a local venv: `.venv/` (created with `python3 -m venv .venv && .venv/bin/pip install -e .`).
- Unit tests verified passing: `89 tests ... OK` (`.venv/bin/python -m unittest discover -s tests -v`).

## Model server (use this)
- Use the existing llama.cpp Docker Compose at `~/stacks/ollama/docker-compose.yaml` (service `llama-cpp`, image `ghcr.io/ggml-org/llama.cpp:server-cuda`).
- It serves an OpenAI-compatible API on `http://127.0.0.1:11434/v1` (host port 11434 -> container 8080).
- Models currently in `~/stacks/ollama/models/`:
  - `Mistral-7B-Instruct-v0.3-Q4_K_M` (7B Q4_K_M, loaded by default)
  - `gemma-4-E4B-it` (E4B)
- The compose is configured with `--models-max 1 --n-gpu-layers 99 --ctx-size 32768 --jinja`; llama.cpp will swap models on demand.

## What was run (same smoke tests/budget as prior CPU runs)
Prior CPU smoke runs (for comparison): `research/results/cpu-qwen15-baseline.json`, `cpu-qwen15-hybrid.json`, `cpu-qwen4-baseline.json`, `cpu-qwen4-hybrid.json` (model qwen2.5-coder:1.5b / qwen3:4b, attempts=1, context_chars=1200, output_tokens=512, seconds=120, check_seconds=30, seed=0).

Completed this session:
- `research/results/cpu-mistral7b-baseline.json` — Mistral-7B-Instruct-v0.3-Q4_K_M, strategy=baseline, smoke suite: **0/6 successes** (all `exhausted`).

Launched overnight (sequential, detached via `nohup`) by `/tmp/opencode/run_microforge_benchmarks.sh`:
1. `research/results/cpu-mistral7b-hybrid.json` (Mistral-7B, hybrid)
2. `research/results/cpu-gemma4e4b-baseline.json` (gemma-4-E4B-it, baseline)
3. `research/results/cpu-gemma4e4b-hybrid.json` (gemma-4-E4B-it, hybrid)

Same command shape for all:
```sh
.venv/bin/microbench benchmarks/smoke.json --evidence cpu \
  --api openai --endpoint http://127.0.0.1:11434/v1 \
  --model <MODEL> --strategy <baseline|hybrid> \
  --attempts 1 --context-chars 1200 --output-tokens 512 \
  --seconds 120 --check-seconds 30 --seed 0 --progress
```

## Where to check progress/results
- Master log: `/tmp/opencode/microforge-runs/master.log`
- Runner stdout/stderr: `/tmp/opencode/microforge-runs/runner.out`
- Per-run logs: `/tmp/opencode/microforge-runs/mistral7b-hybrid.log`, `/tmp/opencode/microforge-runs/gemma4e4b-baseline.log`, `/tmp/opencode/microforge-runs/gemma4e4b-hybrid.log`
- Result JSONs: `research/results/cpu-mistral7b-hybrid.json`, `research/results/cpu-gemma4e4b-baseline.json`, `research/results/cpu-gemma4e4b-hybrid.json`
- Check if still running: `ps -af | grep microbench` or look for `ALL DONE` in `master.log`.

## Follow-up completed 2026-12-19

Three detached batches finished (`ALL DONE`, all rc=0):
1. `cpu-mistral7b-baseline.private.json` — traced baseline: raw replies show
   prose/fences around otherwise valid JSON, causing the 0/6 parse failures.
2. `cpu-mistral7b-structured.json` / `cpu-mistral7b-constrained.json` —
   prompt-level contract still 0/6; backend JSON schema makes all 6 replies
   parse but fails on line targeting.
3. `cpu-mistral7b-constrained-a3.json` / `cpu-gemma4e4b-constrained-a3.json`
   — retries do not rescue Mistral (0/6, 16 calls) and constrained editing
   hurts gemma (1/6 versus 3/6 hybrid).

Full write-up: `research/larger-smoke-transfer.md`. Runner scripts and logs:
`/tmp/opencode/microforge-runs/followup/` (`master.log`, `retries-master.log`).
Nothing is running now; all processes were launched with `nohup setsid` and
are independent of this terminal.

## Opt-in reply parser (2026-12-19 13:50)

`--permissive-json` is now available on `microforge` and `microbench`.
Default remains strict; replay reports validate the recorded mode. Full suite:
97 tests OK. Four traced matrix runs with the flag are recorded as public
`research/results/cpu-*-permissive.json` files; the private traces are
gitignored. Mistral baseline and hybrid each go 0/6 -> 2/6 under the option,
gemma stays 2/6 baseline and 3/6 hybrid. Logs: `/tmp/opencode/permissive-runs/`.

## Notes / next steps
- Public results are under `research/results/`; raw traces stay in gitignored private files.
- If you want to test a truly larger model, add its GGUF to `~/stacks/ollama/models/` (mounted by the compose) and run the same command with `--model <id>`; confirm the model id via `curl http://127.0.0.1:11434/v1/models`.
- The smoke suite is `benchmarks/smoke.json` (6 cases). The larger engineering suite is `benchmarks/engineering/suite.json` (see `benchmarks/engineering/README.md`).
- Keep using the llama.cpp compose in `~/stacks/ollama/` as the serving backend (do not replace it).

## Permissive block parser follow-up (2026-12-19 evening)

`--permissive-blocks` is implemented for scaffold-based strategies on both
CLIs, with complete block recovery, an extra-`>` terminator allowance, and
matching replay/resume settings. Benchmark reports now persist both parser
flags (the earlier JSON option was present in journals but missing from
reports). The offline suite passes 109 tests, including 12 new tests.

Live smoke benchmarks are controlled by the detached runner
`/tmp/microforge-permissive-blocks-20261219/runner.py`. Its `status.json`
records each phase and result; `runner.log` and `watchdog.log` record progress.
The runner owns the simulation's `PAUSE` marker, gracefully stops the
`collision_cold400k_v1` container without a forced-kill deadline, and removes
the marker in a cleanup handler so the existing cron-launched supervisor
resumes the simulation. An independent watchdog does the same if the runner
dies or exceeds 25 minutes. No system/user `denton-collision` service exists
on this host despite the simulation script's service-oriented comments.

Completed live runs: Mistral `scaffold`, `adaptive`, `indexed-repair`, and gemma
`scaffold`, seed 0, original smoke budget, both permissive flags. Each trace
is replayed with block recovery enabled and disabled using explicitly
relabeled copies for the paired parser intervention; original traces remain
unchanged. New public reports use `deployment-*-blocks.json` because the
existing llama.cpp backend uses the Tesla P100 GPU. Private traces remain
gitignored. All four suites completed successfully; the Mistral arms each
scored 1/6 versus 0/6 on strict-block replay, while gemma scored 4/6 with
either parser. Full case-level paired replay and environment records are in
`research/results/permissive-blocks-{paired-replay,environment}.json`.

The runner verified simulation restart at 2026-12-20T01:30:22Z (20:30 EST
on Dec 19); the watchdog also confirmed it and exited. The PAUSE marker is
gone and the original Mistral model is loaded again. The supervisor validated
and resumed checkpoint `collision.0025` at simulation time 46165.971750743527;
it recomputes the short interval after that periodic checkpoint rather than
using the special graceful-stop snapshot. `status.json` records
`phase: complete` and `simulation_resumed: true`. No runtime edits were made
after the live runs. See `research/larger-smoke-transfer.md` for details.

## Gemma engineering screen (2026-12-19 evening)

Local `main` was advanced to `c087288`, then merged into this branch at
`83fbb72`. The next experiment is frozen at `5cb26c3`; see
`research/gemma-engineering-screen.md` and
`benchmarks/expanded/profiles/gemma-engineering-deployment.json`.
All 109 unit tests, main's call-binding and peer-memory controls, and the
new authored 14-case screen controls pass offline.

The detached runner is `/tmp/microforge-gemma-capability-20261219/runner.py`.
It pauses the simulation gracefully, runs the complete frozen panel, restores
Mistral, and removes its own PAUSE marker for the existing supervisor.
An independent 40-minute watchdog performs recovery if the runner exits or
hangs. `status.json`, `runner.log` and `watchdog.log` record lifecycle state.
The `screen/` directory contains frozen inputs, case and inference journals,
private traces, public reports, replay checks and the final `summary.json`.
Resume with `research/run_checkpoint_screen.py --state <screen directory>`
only while inference can run independently; the host wrapper owns simulation
pause/resume. Do not delete the PAUSE marker or stop the watchdog during a run.

Both phases are now complete. The fixed panel passed smoke 5/6 and engineering
0/2 in each workflow/seed arm; 15 of 16 engineering calls hit their 2048-token
per-attempt cap and no candidate reached independent judging. The results
are public under `research/results/*capability*.json`, with the failure audit
in `gemma-engineering-summary.json`. The original milestone is not met.

A separate one-completion diagnostic was frozen at `49c29df`, preserving the
4096-token total task allowance. Scaffold seed 0 produced a passing queue
repair in 2969 tokens. Its API reply finished in 2353 tokens but had an
invalid block kind. Header-only replay exposed an exception-scope defect;
the implementation still failed acceptance. Original live scores are intact.
See `research/gemma-engineering-screen.md` and the diagnostic summary/report.

The diagnostic ran autonomously from
`/tmp/microforge-gemma-single-completion-20261219/runner.py`, with a cleanup
handler and independent 20-minute watchdog. Both status files now say
`complete` and `simulation_resumed: true`; both watchdogs confirmed recovery
and exited. Final resume was verified at 2026-12-20T02:25:49Z. Mistral is
loaded again, no PAUSE marker remains, and the solver (PID 1330713 at the
final check) is progressing. Its validated restart checkpoint time was
46178.587855879443; subsequent solver output advanced beyond that point.

Next: repeat the full-completion queue result on the second seed and test
public-contract API exception boundaries as a separately declared arm,
with an unchanged direct-generation control. Do not send private judge
feedback to the model or replace the original panel with the diagnostic.

## Overnight campaign, Dec 19–20 (review at 08:00 Eastern)

The user requested the largest useful batch that fits overnight and an
08:00 America/New_York results review. The fixed plan at `c1633e9` has 310
entries: 298 case runs plus 12 two-encoding library-call studies, at most
342 completion attempts. See `research/overnight/README.md` for the matrix,
priorities and stopping rules. No source or model-prompt tuning mid-run.

State: `/home/gus/software/microforge/research/overnight-runs/2026-12-19/`
(gitignored). `plan.json` pins inputs and the queue; `host.log` and
`host-status.json` show execution and recovery. `summary.json`,
`morning-brief.md` and `morning-review.md` are the review artifacts. Every
entry retains its own private progress/usage journals and public report.
Unexecuted/cutoff/error rows must not be counted as judged failures.

The detached host script owns the simulation PAUSE marker, gracefully stops
the solver, executes serially, restores Mistral, and resumes in cleanup.
An independent watchdog detects runner death. Testing stops by Dec 20
07:45 EST; independent recovery is scheduled for 07:50 EST. Verified active
systemd user timers are `microforge-overnight-recovery-20261220.timer` and
`microforge-overnight-review-20261220.timer`. The latter starts a local
read-only Codex CLI review at 08:00 EST, using supplied normalized results,
without tools, subagents, edits, new benchmarks or publication. It writes
the review artifact and logs; this does not depend on a ChatGPT automation.

Before launch: all seven selected Python engineering fixtures fail stock
acceptance, preserve regressions and pass authored references; 109 unit
tests, the queue mock controls, owned-pause/idempotent/parent-death recovery
controls and worker-descendant cleanup checks pass. Node is absent, so
port-buckets and sqlite-store are excluded. Server version/build/hash are
the same as the previous runs; the server logs confirm 32768 context per
slot and four available slots, while this campaign submits serially.

Do not edit frozen Python sources or fixtures while the batch runs. At
morning review, verify `simulation_resumed` and inspect both binding arms;
look for one configuration passing both queue and API assignments on two
seeds, with clean independent acceptance/regression. No such result should
be inferred from pending rows or the earlier one-seed queue diagnostic.

## Project-wide measurement standard (Dec 20 morning)

The user asked to apply the distinction between limited observations and
response-curve conclusions throughout the project. See
`research/measurement-policy.md` and `research/measurement-register.json`:
16 directions now record bounded observations, unestablished claims and
specific next controls/sweeps/transfer studies. Binary categorical contrasts
remain valid; numerical response shapes need broader coverage and uncertainty.
Milestones are readiness screens on predeclared tasks, not generalization.

`research/check_measurement_register.py --check-controls` checks coverage of
21 research documents and 24 evidence files, rejects unsupported curve
metadata/missing evidence, and accepts valid two-level categorical questions.
It is in CI and does not certify the truth of a scientific conclusion.
Contributor guidance and study/index claims now point to the shared method.
Legacy larger-smoke `cpu` labels are explicitly identified as GPU-served
inference, without changing the historical reports.

The completed overnight run has 310/310 entries, zero execution errors, and
verified simulation recovery. Its previous summary mixed smoke and
engineering cohorts. The reporting key now separates them; a three-stratum
authored regression control checks smoke, engineering and binding groups.
Old summaries are archived in the run state's `before-measurement-audit/`.
The versioned `research/results/overnight-measurement-audit.json` contains
sanitized observations for 298 case trials and 24 binding arms, with source
provenance and configuration limits. No original live verdict was replaced.

The 08:00 local review remains scheduled and now receives the project-wide
standard, stratified records, and instructions not to invent curve fits,
uncertainty or equivalence. The completed 4096/8192 settings also differed
in task-time limits; they are not a pure cap intervention. No new GPU
campaign was started for this methodology update. All 109 unit tests and
the register, reporting and host controls passed.

## Daytime omnibus, Dec 20 (restore simulation by 18:00 Eastern)

The user authorized another large batch until 18:00 Eastern. The predeclared
design is `research/daytime-omnibus.md`; `research/overnight/daytime.py`
queues 840 entries across completion caps, source context, proposal/feedback
allocation, peer protocol calibration, conditional populations and binding
canaries. It extends the measurement program without treating the prior
two-cap screen as a plateau. Other registered research proposals remain
unlaunched. This is development evidence, not held-out validation.

All six completion caps now share a 900-second ceiling. Allocation uses
1/2/4/8 calls at 8192 tokens each, with public early stopping and a common
1800-second ceiling. Peer populations require 7/8 valid calibration notes;
nonadmitted populations stay separate from task failures. Fixed-total peer
arms reduce per-turn tokens with population. Keep transport validity,
workers completing turns, role coverage and full-report correctness separate.

`launch_daytime.py` freezes inputs, installs independent recovery/review
timers and detaches `host.py`. State is gitignored under
`research/overnight-runs/2026-12-20-day/`. The owned-pause/graceful-stop/
serial-benchmark/resume lifecycle is wholly scripted, including runner-death
recovery. Test cutoff is 17:45, independent recovery is 17:50, and the local
read-only review is 18:05 Eastern. This leaves margin to restore by 18:00.
The old 08:00 historical review remains scheduled; its payload distinguishes
a newer intentional campaign pause from a historical recovery failure.

109 unit tests, old queue and host controls, and measurement-register controls
pass. Daytime controls cover forced 1/2/4/8 calls in all four allocation
workflows, unchanged independent judges, public-contract stock/reference
behavior, context metadata, peer calibration admission/nonadmission and
resume. Do not edit frozen Python sources, fixtures or support mid-run.

Launch observed at 07:34:55 Eastern from source `8ba834c` (pushed). The
solver exited cleanly at 07:35:07 Eastern, exit code 0, with no OOM or forced
kill; the runner started the first live cap-cohort entry. Runner PID 1716470
and independent watchdog PID 1716486 are detached. Active systemd timers:
`microforge-daytime-recovery-20261220.timer` (17:50) and
`microforge-daytime-review-20261220.timer` (18:05). `plan.json` records verified
weight hashes, the server image/arguments, complete input fingerprints and
all 840 treatments. `research/overnight-runs/active.json` points to this state.

## Overnight follow-up, Dec 20–21 (restore by 08:00 Eastern)

Daytime finished at its test cutoff: 690 completed, one interrupted at cutoff,
149 pending. Completed generation was 1,822,637 tokens across 915 calls.
Sanitized per-entry observations are `research/results/daytime-20261220.jsonl`.
See `research/overnight-followup.md` for results, limits and the next design.

The promised 18:00 simulation restoration was missed. The simulation's
supervisor counted the planned clean shutdown toward its five-failure limit
and halted at 07:35 Eastern; after PAUSE removal the host/watchdog could only
wait for an exited supervisor. The 18:05 local review flagged this correctly.
At 20:11 the checkpoint validated and the halted marker was archived after
inspection of the exact clean exit. The existing supervisor was restarted.
Original review/failure logs are preserved, and host status explicitly records
the missed deadline and later repair. No science parameters or HDF5 state
were changed.

The deployed Thea/Gaia `supervise_collision.sh` now excludes clean exits
while PAUSE exists from its failure count. Only this seven-line addition was
made; preexisting Thea/Gaia changes remain intact and uncommitted. The exact
delta is `research/overnight/supervisor-maintenance.patch`; original script,
hashes and halt evidence are in the daytime state's `recovery-repair/`.
Fake-host tests run the actual supervisor: six maintenance exits stay healthy,
while five unplanned or nonzero exits still halt. The live detached control
at `research/overnight-runs/2026-12-20-recovery-cycle-ack/` completed at
20:18:53 Eastern with exit zero, explicit supervisor PAUSE acknowledgement,
validated checkpoint restart and three observations of the solver child.

Host cleanup now requires those solver observations, checks supervisor health,
can restart an absent nonhalted supervisor, preserves legitimate halt markers,
and writes explicit recovery errors. It waits for a new PAUSE acknowledgement
before testing so short queues cannot race the supervisor's maintenance check.
The independent recovery service retries on failure. A Docker process-list
format issue was found in the first exploratory cycle and corrected; both
exploratory and passing cycle logs remain available.

The next frozen backlog has 439 entries: 240 six-cap transport comparisons,
45 development transfer comparisons, four fresh peer protocol controls and
150 unfinished daytime assignments (including one fresh retry of the cutoff
entry). Main paired contrast: existing structured-edit versus constrained-edit
with identical messages, source visibility and edit permissions; only the
backend schema request differs. Hash submitted messages/schemas and inspect
`transport-pairs.json` before claiming a matched comparison. Baseline is a
workflow bundle control. Private judging never enters model feedback.

State: `research/overnight-runs/2026-12-20-night/`. The user selected 08:00
Eastern on Dec 21. Testing stops 07:35; independent recovery is 07:40; read-only
review is 08:00. The new plan checks the passed live recovery control, pins
simulation control hashes, and verifies unchanged runtime/task/judge inputs
before continuing daytime treatments. Fresh runs retain prior interruption
costs and provenance. Do not edit frozen Python sources or fixtures mid-run.

Launch observed at 20:25:05 Eastern from pushed source `184439c`. The solver
exited zero at 20:25:18, the supervisor acknowledged PAUSE, and runner PID
1829080 started the queue with a detached watchdog. Verified active timers:
`microforge-overnight-followup-recovery-20261221.timer` (07:40, recovery service
restarts on failure with 30-second backoff) and
`microforge-overnight-followup-review-20261221.timer` (08:00). First live
structured-edit request completed with matching replay and no backend error;
its 1024-token cap was reached and the assignment did not pass. This is an
observed trial, not an inferred transport conclusion. All 109 unit tests and
old/daytime/night, measurement-register and host controls passed before launch.
The active-state pointer now references the overnight follow-up directory.

## Overnight completion and publication, Dec 21

The 439-entry follow-up ended at its 07:35 cutoff: 430 completed, one
cutoff-interrupted transfer assignment, eight unexecuted transfer assignments.
There were no other execution/backend errors. Completed rows used 1,443 calls
and 2,003,887 generation tokens; interrupted usage remains separately unknown.
The simulation restarted at 07:35:22 Eastern and recovery was confirmed at
07:35:27, before the 08:00 deadline. The watchdog exited normally. The 08:00
read-only review returned zero. Live Docker and solver-child checks after
08:45 also confirmed the simulation was running. No benchmark remains active.

Results: `research/results/overnight-20261221.jsonl`; preserved automated
review: `research/results/overnight-20261221-review.md`; human-readable
outcomes and limits: `research/overnight-followup.md`. Export validation
reconciles all 439 assignments, costs and all 72 matched request pairs, and
checks completed case replay agreement. The morning review could not audit
the three intermediate recovery observations: the code makes those checks,
but logs only final confirmation. Do not invent per-observation timestamps.

Primary 60 cap pairs: constrained JSON 10/60 versus free JSON 0/60, with
identical submitted prompts/seeds/caps except native schema enforcement.
Every cap-cohort win was queue repair; the API milestone remains open.
Transfer: constrained 1/12 versus free 0/12 and range 0/12, on incomplete
development task/seed coverage. Overall matched pairs: 11/72 versus 0/72,
without treating different cohorts or repeated seeds as independent tasks.
Allocation continuations: 0/114. Population continuations: 3/32 full reports,
all seed 1 at N=8 or N=16; none at N=32. Fixed-total N=16/32 mostly failed
note validity because per-turn caps shrank. Binding both-encoding success:
Gemma/Relay only. Preserve these boundaries before any broader claim.

The run is finished and the simulation is restored. Future live work needs
a new frozen campaign and the same fully scripted recovery safeguards.

Heading-check qualification: a syntax-only archived-response diagnostic
found all 30 higher-budget free-JSON cap replies wrapped in Markdown fences.
Strict JSON decoding rejects every reply; the existing permissive extractor
recovers an edits object with the requested fields in all 30. No edits were
applied/compiled/judged, and this is not 30 recovered wins. Evidence is
`research/results/overnight-20261221-json-envelope-diagnostic.json`. The
10/60 schema advantage remains the original live result against a strict
free-JSON parser; practical advantage over a robust free parser is still
unmeasured. Resolve that control before interpreting the schema result as
broader capability or launching more broad parameter sweeps.

The framing-only replay is now complete: extracting the sole code fence
verbatim recovers 11/30 independently accepted archived repairs, all queue
cases. Of 21 candidates reaching judging, ten API candidates fail acceptance;
nine other candidates stop before judging. Original live scores remain
unchanged. The schema arm had 10/30 passes at these same higher caps.
`research/results/overnight-20261221-envelope-replay.json` records response
hashes, the exact intervention and per-case outcomes. This is post-result
replay evidence, not fresh robust-decoding superiority or 11 new live wins.
No new inference ran and the simulation was not paused. The research goal
is to develop a method that closes the smaller-model capability gap;
the larger-model comparison is a measurement/control, not that method.
