# Generalization research

These development measurements follow the [project standard](../measurement-policy.md). The [study register](../measurement-register.json) separates observed operating points from the sweeps, controls and independent transfer still needed.

The [architecture interventions](architecture-interventions.md) record the
constrained decoder, budget sweep, distributed comprehension, and expression
editing experiments on these existing fixtures.

The expanded public fixtures are development evidence because the runtime
developers can inspect them. Keep three distinct groups in individual
MicroBench manifests.

- Development includes the original tasks and public expanded examples.
- Architecture validation includes separately prepared variations. Record
  all uses of them to select, revise, or compare an architecture.
- Held-out consists of tasks supplied and evaluated by the owner outside
  the development checkout. Only the owner's provenance establishes
  whether the tasks are eligible for confirmatory analysis.

The expansion starts with scientific translation. The experiment compares
the existing direct anchored editor and scaffold under the same model,
seed, context, inference budget, and judge. It adds no FluxGrid operator to
the production agent.

## Reproduce an experiment

Use the model checkpoint and llama.cpp version in the profile. Start the
server with one slot and matching configuration. Verify that the process
actually serves the pinned artifact before running. The freeze command
hashes the supplied model file. The owner's configuration determines the
running process and hardware.

```sh
llama-server -m /path/to/weights.gguf -ngl 0 -t 2 -c 12288 -np 1 \
  --port 18081 --alias qwen35:4b --reasoning off -fa on --cache-ram 256
```

With Julia 1.11.7 and CPython 3.12.14 available:

```sh
python research/expanded/run_matrix.py freeze benchmarks/expanded/profiles/fluxgrid-cpu.json \
  /private/path/fluxgrid-lock.private.json --weights /path/to/weights.gguf
python research/expanded/run_matrix.py run /private/path/fluxgrid-lock.private.json \
  benchmarks/expanded/fluxgrid-translation.json /private/path/fluxgrid-runs
```

The runner keeps each arm's journal, private report, and a compact
resource and correctness summary. Repeat the same run command to reuse
completed arms or resume unfinished cases. The lock pins runtime source
and the runner source, plan, model digest, and Python version before task
selection. The first invocation separately locks the case snapshots,
manifest, and judge file hashes. Keep the lock and results together.

Use `benchmarks/expanded/profiles/complex-engineering-cpu.json` to compare
scaffold, indexed, and adaptive on the Crew, Aster, Plate, or Quarry
manifest. Apply the same frozen plan to each manifest with separate output
directories. Each arm has three attempts, 4,000 generated tokens, a
14,000-character retrieval budget, and a 900-second wall limit. This is
a runnable configuration for deployment and has no live results yet.

## Owner-provided suites

1. Prepare a MicroBench version 1 manifest outside the development
   checkout. Put each case's task, documentation and mutable source in its
   repository. Put acceptance and regression executables under the
   manifest's separate `support/` directory, declared in `support_files`.
   Set the manifest's `group` to `held-out`, matching the frozen plan.
2. Design independent acceptance and regression checks before evaluation.
   Record fixture revisions, judge hashes, author provenance, budgets,
   expected artifacts and task strata. Keep reference solutions outside
   supplied repositories and outside the manifest. Keep both the task
   collection and its judge out of development access before the freeze.
3. Freeze each comparison configuration with `role: "held-out"` before
   opening the suite. Run privately on owner-controlled hardware. Retain
   each checkpoint, inference backend revision, plan, and journal. The
   runner records identity and consistency. Use the owner's provenance to
   establish whether a task was previously unseen.
4. Give developers aggregate reports first. If a task or failure is used
   to improve the runtime, move that task into the development or
   architecture-validation records before the next confirmatory evaluation.
   Keep the original result and judge version.

Use the separate [held-out protocol](../evaluation-protocol.md) for sample
size, pairing, and comparison with stronger models. Generalization and
larger-model parity claims require the held-out comparison.

## Initial results

The first FluxGrid CPU comparison used one attempt per strategy. The direct
editor timed out at 540 seconds. The server logged at least 2,321 generated
tokens before cancellation. The client received no final token accounting.
Scaffold generated 147 tokens and targeted the Python entry point. Its
symbol block failed validation. Both arms scored 0/1. No emitted candidate
reached the independent judge. [Run summary](../expanded/results/fluxgrid-qwen35-cpu.json).

The authored Julia reference passed all 23 differential cases. Median
cold CLI latency was 4.16 seconds for Julia and 0.05 seconds for Python on
the validation machine. The Julia figure includes compilation and startup.
Process memory was unavailable during this measurement.
[Authored reference profile](../expanded/results/fluxgrid-reference-profile.json).

A second authored run used Linux process accounting. Across the same
23 inputs, the largest peak process RSS was 335.5 MiB for Julia and
12.5 MiB for Python. Median cold process time was 3.67 seconds and
0.052 seconds respectively. These measurements cover the program
processes, including language startup, apart from model inference.
[Memory and timing profile](../expanded/results/fluxgrid-reference-rss.json).

The Lendline retrieval probe scores complete source references on eight
questions. It reuses path-order and lexical retrieval from MicroForge and
compares an index over source declarations and documentation sections.

| Context characters | Path order | Lexical | Indexed sections |
| ---: | ---: | ---: | ---: |
| 2,400 | 0/19 | 0/19 | 5/19 |
| 6,000 | 2/19 | 6/19 | 12/19 |
| 12,000 | 4/19 | 13/19 | 13/19 |

These are deterministic retrieval results on development questions. The
opt-in `indexed` strategy uses the same scaffold editor as `scaffold`, with
source ranges in excerpt headers and the same budget. The live comparison uses both
strategies at 6,000 characters. [Retrieval report](../expanded/results/lendline-retrieval.json).

Both Lendline model arms scored 0/1 at the declared budget. Scaffold emitted
an invalid file block. Indexed emitted a report that passed the public
shape check and regression. The independent execution trace disagreed.
[Live results](../expanded/results/lendline-qwen35-cpu.json).

## Supplied decomposition

Workshop supplies three component contracts with disjoint paths and a
dependency graph. The experimental process uses one backend. Each
component's files pass an isolated verifier before its successors are
eligible. Successors receive a receipt of artifact paths and SHA-256
hashes, plus the supplied interface. The complete patch then runs the
same independent acceptance and regression judges as the direct task.

```sh
python research/expanded/swarm_workshop.py --evidence mock --artifact-format blocks --population 3
python research/expanded/swarm_workshop.py --evidence mock --population 100
```

The mock arms use the authored reference and activate three agents in
each population. The 97 surplus registrations in the second arm are
suspended. Both arms passed component and end-to-end checks. This
measures coordination and integration plumbing. The initial live JSON
artifact arm stopped at storage artifact validation after one call.
[Live JSON report](../expanded/results/workshop-swarm-cpu-json.json).

The live file-block arm used the same task decomposition and model.
Storage exhausted its 980-token allocation and failed artifact
validation. Neither live arm produced an integrated patch. Autonomous
decomposition, concurrent advancement of independent tasks, and
fixed-time versus fixed-token population sweeps remain separate
experiments. [Live file-block report](../expanded/results/workshop-swarm-cpu-blocks.json).

## Offline knowledge acquisition

The instrument-summary reference experiment stages a local statistics
note into a private copy of the fixture and uses the same acceptance and
regression commands, scaffold strategy, seed, and limits as the original
arm. The documentation describes standard-library semantics. It is a
post-failure development experiment.

```sh
python research/expanded/stage_reference.py benchmarks/expanded/spread-stability.json \
  research/expanded/references/python-statistics.md /private/path/spread-reference
```

All three live arms scored 0/1. Scaffold omitted the diagnostic note
with and without the reference. Adaptive produced both requested files
and failed the independent precision check. The additional reference
gave the model usable library information. The recorded reply continued
to use its own unstable variance calculation.
[Base arms](../expanded/results/spread-base-cpu.json) and
[reference arm](../expanded/results/spread-reference-cpu.json).

Artifact checking is now opt-in through `--check-artifacts` or a
`check_artifacts: true` matrix plan. The runtime checks manifest-declared
paths before verification and reports missing paths to the model.
Adaptive editing can retain a valid partial patch while adding the
missing files. Independent judges continue to check behavior.

## Cross-module repair and test authoring

The checkout investigation is an architecture-validation variant of
Lendline. With the same 4B checkpoint, seed, 1,700 output-token budget and
320-second cap, `scaffold` and `indexed` scored 0/1. Three responses reached
their 850-token reservation while emitting a test file, so no complete
candidate reached a judge. The second `indexed` response timed out after
the server logged at least 806 generated tokens. The client lacks final
token accounting for that response. [Run summary](../expanded/results/lendline-expiry-cpu.json).

The follow-up introduces the generic `regression-first` strategy. It uses
one call to write a requested regression script against the unchanged
application. If the script fails the public check, the repair phase keeps
the script fixed and uses indexed retrieval. Both calls share the declared
time and token budgets. The independent judge tests the accepted candidate
and runs the submitted regression separately against the original defect.
This is a post-failure comparison on an inspected validation task.

The 4B model exhausted the first call's 850-token allocation during the
test-writing phase. The unfinished script failed syntax validation after
193 seconds, so the repair phase did not run. The same protocol is covered
by deterministic replay tests for a valid two-phase repair, a test that
passes on the original snapshot, and an attempted test rewrite.
[Run report](../expanded/results/lendline-expiry-regression-first-cpu.json).

```sh
python benchmarks/expanded/variants/materialize_lendline.py /private/path/lendline-validation
python research/expanded/run_matrix.py freeze benchmarks/expanded/profiles/lendline-expiry-regression-first-cpu.json \
  /private/path/regression-first-lock.private.json --weights /path/to/weights.gguf
python research/expanded/run_matrix.py run /private/path/regression-first-lock.private.json \
  /private/path/lendline-validation/architecture-validation.json /private/path/regression-first-runs
```

## Algorithmic performance

Rill compares a batch connectivity algorithm with a pinned pairwise
breadth-first search on identical graphs and queries. Acceptance combines
differential correctness, a bound on adjacency reads, and repeated CPU
timing on the largest workload. Reproduce the separate performance profile
by running `support/rill_judge.py profile` from a temporary copy of the
fixture containing the candidate `rill.py`. The profile excludes input
construction and separately measures traced Python allocations.

The authored reference reduced median CPU time on 1,200 stations and
1,800 queries from 177.5 ms to 0.38 ms. Adjacency reads decreased from
962,504 to 1,200. Peak traced allocations on that workload changed from
59,216 bytes to 42,144 bytes. On the 480-station workload, allocations
increased from 17,920 bytes to 19,944 bytes.
[Authored reference profile](../expanded/results/rill-authored-reference-profile.json).

In the matched 4B run without the offline note, scaffold reproduced the
starting file. Indexed produced a candidate that passed the public and
regression checks while still running a graph search for each pair. It
failed the independent adjacency-work bound. Both scored 0/1. The authored
FluxGrid checks shared the CPU during part of the experiment. Use these
arms for correctness and token comparisons.
[Live baseline arms](../expanded/results/rill-cpu.json).

The post-failure knowledge-acquisition arm stages a general note on
connected-component labels. It keeps the indexed strategy, model, seed,
retrieval budget, output budget, and independent judge fixed. Only the
document collection changes. The note provides the algorithm without a
Python implementation.

```sh
python research/expanded/stage_reference.py benchmarks/expanded/rill-optimization.json \
  research/expanded/references/graph-query-optimization.md /private/path/rill-reference
python research/expanded/run_matrix.py freeze benchmarks/expanded/profiles/rill-reference-cpu.json \
  /private/path/rill-reference-lock.private.json --weights /path/to/weights.gguf
python research/expanded/run_matrix.py run /private/path/rill-reference-lock.private.json \
  /private/path/rill-reference/rill-optimization.json /private/path/rill-reference-runs
```

The 4B model used the note to generate a component-labeling implementation
in 296 output tokens. The public smoke test raised `UnboundLocalError` when
a nested helper updated its enclosing numeric counter. That arm scored 0/1.
[Live reference arm](../expanded/results/rill-reference-cpu.json).

`indexed-repair` keeps the indexed prompt and adds one deterministic
edit proposal for this class of traceback. It requires a new or changed
nested Python function, a numeric binding in its immediate enclosing
function, one additive update, and a matching fault location in the
candidate workspace. It proposes `nonlocal` and reruns the public check.
Existing declarations, unrecognized scope patterns, and dependency frames
are outside this rule. Tests exercise an unrelated cursor counter and
cases where there is no valid enclosing binding.

The exact recorded reply fails under `indexed` and passes both independent
judges under `indexed-repair`. Replay uses zero new model calls. This
post-failure result establishes the effect of the repair on that reply.
[Replay comparison](../expanded/results/rill-closure-repair-replay.json).

```sh
python research/expanded/scope_repair_probe.py /private/path/rill-reference/rill-optimization.json \
  /private/path/rill-reference-runs/indexed-29/report.private.json
```

For a fresh inference run with the same fixture and budgets, freeze
`benchmarks/expanded/profiles/rill-closure-repair-cpu.json` and use the same
staged manifest with a separate output directory.

The fresh run generated the same reply as the reference arm in one model
call with 296 output tokens. With the closure repair enabled, acceptance
and regression both passed. The server reused the prompt cache, so this
run does not establish a cold-start latency improvement.
[Fresh CPU run](../expanded/results/rill-closure-repair-cpu.json).

We rechecked the delivered patch after extending the work meter to cover
`get`, `items`, and `values`, which also expose adjacency data. The
original runs retain their judge hashes. The revised judge accepted the
generated patch. On 1,200 stations and 1,800 queries, the median CPU time
was 173.8 ms for the starter and 0.46 ms for the generated patch. The
meter recorded 962,504 and 1,200 adjacency reads respectively. Peak
traced allocations were 59,216 and 42,424 bytes.
[Generated-candidate profile](../expanded/results/rill-closure-repair-candidate-profile.json).

## Plugin contracts and simulation

Relay adds a public interface to a tightly coupled report generator. In
the first indexed-repair CPU arm, the 4B model passed the public smoke
test and legacy checks but failed to parse the documented three-part CLI
plugin flag. The generated code also missed cleanup paths and used
dynamic evaluation in its malformed-flag fallback. It scored 0/1 after
1,126 output tokens. [Live baseline](../expanded/results/relay-cpu.json).

The follow-up supplies an offline package-plugin and lifecycle reference
using `stage_reference.py`. Both runs use `relay-cpu.json`, the same
checkpoint, seed, budgets, and independent judge. The note illustrates
identifier parsing, deep option copies, and exception-safe cleanup with
generic plugin examples.

The follow-up exhausted all 1,700 output tokens during a whole-file
replacement. The edit block never closed, so no candidate reached public
verification or the independent judge. Both Relay arms scored 0/1.
[Live reference arm](../expanded/results/relay-reference-cpu.json).

Yard supplies a discrete-event maintenance simulation. To test transfer
of the closure correction, the probe removes a declaration from an
authored event-queue implementation. Indexed alone exhausts its one
authored reply. Indexed-repair restores the declaration and passes the
independent tick oracle, sparse case, and regression checks. The probe
also rejects a second behavioral error after repair and declines a binding
outside its AST contract. These controls use zero fresh inference calls.
[Authored failure replay](../expanded/results/yard-authored-scope-transfer.json).

```sh
python research/expanded/yard_scope_probe.py
```

## Repository scale

The scalable Lendline generator preserves the architecture assignment,
underlying lending code and judge. It adds an executable satellite-desk
planner that consumes a Lendline CLI export and runs generated local
policies. Every additional policy participates in report generation.
This isolates growth in related supporting code while keeping required
source locations fixed.

```sh
python research/expanded/lendline_scale_probe.py /private/path/lendline-scales
python benchmarks/expanded/check_suite.py \
  /private/path/lendline-scales/sites-2304/architecture-validation.json
```

| Python lines | Python files | Lexical, 6,000 chars | Indexed, 6,000 chars |
| ---: | ---: | ---: | ---: |
| 1,020 | 17 | 6/19 | 12/19 |
| 5,374 | 116 | 6/19 | 12/19 |
| 18,334 | 404 | 6/19 | 12/19 |
| 104,734 | 2,324 | 6/19 | 12/19 |

These are full source-reference retrieval counts. The probe measures CPU
time for snapshot loading, indexing, and the full set of retrieval queries.
It also executes the generated planner with a real CLI export and a
synthetic supply-and-demand scenario. Probe CPU time increased from 0.11
seconds to 8.82 seconds across the four scales. Final task success on the
scaled repositories still requires live agent trials. Use the
`lendline-scale-cpu.json` profile with the generated architecture-validation
manifest to run the model comparison.
[Scale report](../expanded/results/lendline-scale-retrieval.json).

## Retrieval index cost

The section index now stores postings from query terms to sections. It
preserves the existing scores, tie order, and character budget. Across 24
question and budget combinations at each scale, both implementations
returned the same ordered spans.

On the 104,734-line fixture, the median CPU time for 24 queries dropped
from 4.71 seconds to 0.25 seconds across five samples. Median index
construction changed from 1.03 seconds to 0.99 seconds. Peak traced Python
allocations while querying dropped from 60.0 MB to 36.9 MB, including the
index. On the 1,020-line fixture the median build took 14.7 ms instead of
12.2 ms, while the query batch took 1.4 ms instead of 14.5 ms. These
measurements cover indexing and retrieval in Python.
[Profiles](../expanded/results/lendline-index-costs.json).

To reproduce, run the same probe with each revision on PYTHONPATH and the
same generated fixture. It records rank digests, CPU time, and allocations.

```sh
python research/expanded/index_cost_probe.py \
  /private/path/lendline-scales/sites-2304/repo research/expanded/lendline-retrieval.json
```

## Live evaluation at 104,734 lines

The pinned 4B CPU comparison gave scaffold and indexed one attempt each
with 6,000 context characters and up to 1,450 output tokens. Both scored
0/1. Scaffold produced an invalid edit block. Indexed passed the public
shape and regression checks but failed the independent purpose check.
Its report matched zero of the 14 supported source roles and zero of the
eight trace fields on a descriptive inspection of the candidate. The live
comparison ran on the revision preceding the index optimization.
[CPU comparison](../expanded/results/lendline-104k-cpu.json).

The broad task query included one complete required source declaration
out of 14 in each arm's retrieved context. The earlier 12/19 retrieval
result used focused questions with a separate budget per question. A
round-robin merge of those authored questions found two of 14 roles in a
single shared 6,000-character context. That merge was a deterministic
probe with no model inference. These findings identify context coverage
as a problem in the complete assignment alongside inaccurate reasoning
about the program's observable behavior.
[Prompt coverage](../expanded/results/lendline-104k-prompt-coverage.json).

## Focused retrieval

The `focused` strategy selects across up to eight ranked excerpts per
supplied question. It gives less credit to a second excerpt on a question
that already has strong coverage and favors excerpts with smaller
character costs. It fills unused space from the task's overall ranking.
The editor, total context budget, and number of inference calls stay the
same as for `indexed`.

On 104,734-line Lendline, revised questions derived from the public brief
improved round-robin selection from 2/14 to 7/14 complete source roles.
The focused selector found 8/14 using the same revised questions and
6,000-character budget. The probes use authored questions, and the
selector was evaluated after inspecting this development failure.
[Lendline coverage](../expanded/results/lendline-focused-coverage.json).

For Aster, the selector improved coverage from two to three of five
complete manual sections at 2,400 characters. MF-2400 stayed at two of
four. At 6,000 characters both manuals were fully retrieved by all tested
strategies. These measures cover retrieved text.
[Manual coverage](../expanded/results/focused-manual-coverage.json).

```sh
python benchmarks/expanded/variants/materialize_lendline_scale.py /private/path/lendline-focused \
  --sites 2304 --focus research/expanded/focus/lendline.json
python research/expanded/lendline_prompt_probe.py /private/path/lendline-focused/architecture-validation.json \
  research/expanded/lendline-retrieval.json
python research/expanded/focused_manual_probe.py
```

In the fresh 4B CPU run with focused retrieval, the report matched eight
of 14 source roles and all three purpose fields. The earlier indexed
report matched zero source roles and two purpose fields. Both used one
attempt under the same 6,000-character limit. Focused generated 387
tokens, passed the public and regression checks, and failed the independent
execution trace with one of eight trace fields correct. The final task
score stayed 0/1. This comparison changes both the supplied questions
and selection method. [Live focused run](../expanded/results/lendline-focused-cpu.json).

## Starting-state observations

The `observed` arm runs eight commands from the public Lendline scenario
before inference. These include repeated imports, the failed batch, and
subsequent state reads. The commands obtain their values through the
existing CLI, with no answer strings embedded in the observation plan.
Steps share a disposable directory so the database can persist between
commands. The independent acceptance judge stays fixed and runs later.

At 6,000 total context characters, eight observations occupied 903
characters and took 0.93 seconds. The 4B report improved from one to six
of eight trace fields. It matched six of 14 source roles and one of three
purpose fields, compared with eight source roles and three purpose fields
in the focused arm. Both scored 0/1 on complete acceptance. This compares
two uses of the same context budget.
[Live observation arm](../expanded/results/lendline-observed-cpu.json).

```sh
python benchmarks/expanded/variants/materialize_lendline_scale.py /private/path/lendline-observed \
  --sites 2304 --focus research/expanded/focus/lendline.json \
  --observations research/expanded/observations/lendline-trace.json
python research/expanded/run_matrix.py freeze benchmarks/expanded/profiles/lendline-observed-cpu.json \
  /private/path/lendline-observed-lock.private.json --weights /path/to/weights.gguf
python research/expanded/run_matrix.py run /private/path/lendline-observed-lock.private.json \
  /private/path/lendline-observed/architecture-validation.json /private/path/lendline-observed-runs
```

## Supplied report decomposition

The structured-report arm divides the handover into purpose, source roles,
boundaries, and an execution trace. Each call returns one typed JSON
object, and deterministic integration writes the final report only after
all contracts pass. The trace section receives the eight command
observations. The source section receives the relevant indexed excerpts.
The complete artifact runs the same public, acceptance, and regression
checks as the other arms.

Both observed and structured-report have limits of 6,000 evidence
characters, 1,450 generated tokens, and 345 seconds. The structure arm has
four calls. Its repeated task and contract text is accounted for in
processed input tokens. This is an authored decomposition experiment on
an inspected task.

The four-call run matched all eight trace fields, eight of 14 source roles,
three of five boundary fields, and one of three purpose fields. It used
396 generated and 2,306 processed input tokens. The single-call observed
arm matched six trace fields with 423 generated and 1,846 processed input
tokens. Both scored 0/1 on complete acceptance.
[Structured report run](../expanded/results/lendline-structured-report-cpu.json).

```sh
python benchmarks/expanded/variants/materialize_lendline_scale.py /private/path/lendline-structured \
  --sites 2304 --focus research/expanded/focus/lendline.json \
  --observations research/expanded/observations/lendline-trace.json \
  --report-contract research/expanded/report_contracts/lendline.json
python research/expanded/run_matrix.py freeze benchmarks/expanded/profiles/lendline-structured-report-cpu.json \
  /private/path/lendline-structured-lock.private.json --weights /path/to/weights.gguf
python research/expanded/run_matrix.py run /private/path/lendline-structured-lock.private.json \
  /private/path/lendline-structured/architecture-validation.json /private/path/lendline-structured-runs
```

A deterministic binding variant fills the eight trace fields directly
from the same public observations. It uses JSON pointers, ordered value
collection, and an exit-status comparison. In the controlled replay, the
remaining three prompts and the assembled report contents matched those
of the four-call arm. Binding removed the trace call, which had consumed
524 logical input and 93 generated tokens. The regression and acceptance
outcomes stayed the same. Both replays used zero fresh model calls.
[Binding replay](../expanded/results/lendline-report-binding-replay.json).

On an unrelated Yard simulation, the same binding primitive recorded
completion order and final tick from the authored simulator with zero
inference calls. An analytical check agreed with the report. The starter's
output lacked a required event, and the binding declined to assemble a
report. [Yard binding probe](../expanded/results/yard-report-binding.json).

```sh
python research/expanded/report_binding_probe.py /private/path/lendline-structured/architecture-validation.json \
  /private/path/lendline-structured-runs/structured-report-29/report.private.json \
  research/expanded/report_contracts/lendline-bound.json
```

The fresh CPU binding run reproduced the first three reply texts and the
same assembled report. It used three model calls, 1,782 processed input
tokens, and 303 generated tokens. Regression passed and acceptance failed
on the unchanged remainder of the report. Use the structured-report CPU
profile with `lendline-bound.json` in place of `lendline.json` to reproduce
this arm. [Fresh bound run](../expanded/results/lendline-bound-cpu.json).

| Live 4B arm | Calls | Generated tokens | Source roles | Trace fields | Task success |
| --- | ---: | ---: | ---: | ---: | ---: |
| Focused | 1 | 387 | 8/14 | 1/8 | 0/1 |
| Observed | 1 | 423 | 6/14 | 6/8 | 0/1 |
| Structured report | 4 | 396 | 8/14 | 8/8 | 0/1 |
| Structured report with trace binding | 3 | 303 | 8/14 | 8/8 | 0/1 |

## Declaration-scoped editing

Relay's reference-assisted run stopped inside a complete-file block. The
`symbols` strategy asks for one named Python declaration per edit. It
keeps existing declarations outside the edit and places additions before
an existing module entry guard. The runtime rejects overlapping edits and
whole-file replacements of existing Python modules. The indexed retrieval
and verified closure correction are shared with `indexed-repair`.

The authored control encoded each reference as a whole file and as
changed declarations. Both encodings passed the same public, acceptance,
and regression checks in all three cases. The pinned 4B tokenizer gave
these reply lengths. The controls used no inference calls.

| Fixture | Whole-file tokens | Declaration tokens |
| --- | ---: | ---: |
| Relay plugins | 1,010 | 910 |
| Quarry recovery | 1,010 | 998 |
| Rill connectivity | 373 | 125 |

[Authored controls](../expanded/results/authored-symbol-encodings.json).

```sh
python research/expanded/symbol_edit_probe.py \
  --tokenizer http://127.0.0.1:18081 \
  --tokenizer-profile benchmarks/expanded/profiles/relay-symbols-cpu.json
```

The live arms use `relay-symbols-cpu.json` and `rill-symbols-cpu.json` with
`run_matrix.py`. Stage the same offline plugin lifecycle and graph-query
reference notes used by the prior Relay and Rill arms. The current Rill
judge meters additional adjacency access methods. The recorded paired
run uses the original staged Rill judge to keep its comparison fixed.

In the first live declaration arm, Rill passed acceptance and regression
with 282 generated tokens. Relay stopped at 981 tokens with a complete
reply. Its edit was rejected because the model used the example path and
grouped several declarations inside a single named block.
[Relay](../expanded/results/relay-symbols-cpu.json) and [Rill](../expanded/results/rill-symbols-cpu.json).

The follow-up accepts an existing module path followed by a fragment of
imports and top-level declarations. It compiles the fragment into the
same named edits and rejects executable statements outside declarations,
unrecognized module paths, and overlapping changes. In tasks with a
declared Python artifact, the prompt shows that path in the block header.

The authored module fragments needed 807 tokens for Relay, 935 for
Quarry, and 123 for Rill. All three passed the same judges. The authored
probe preserves the whole-file and separate-declaration controls.
[Module fragment controls](../expanded/results/authored-module-encodings.json).

The first module-fragment replies on Relay and Rill both used the real
module name and a complete end marker. Both omitted the closing delimiter
on the opening line. The runtime now completes that delimiter when an
existing Python path and the end marker are explicit. It preserves a
repeated entry guard only when its AST matches the original. The normal
edit validation and verifiers still run.

Replaying those 4B replies with the correction let Rill pass both judges
with zero new calls. Relay reached public verification and failed when
calling its formatter, which identifies a behavior failure beyond the
response syntax. The fresh 1.5B Rill run returned an unsupported anchored
edit object and received no independent verdict. The smaller checkpoint
and the 4B checkpoint are from different model families.
[Relay replay](../expanded/results/relay-module-envelope-replay.json),
[Rill replay](../expanded/results/rill-module-envelope-replay.json), and
[1.5B run](../expanded/results/rill-symbols-qwen15-cpu.json).

```sh
python research/expanded/symbol_envelope_probe.py /private/path/staged/relay-plugins.json \
  /private/path/relay-runs/symbols-29/report.private.json
```

A fresh 4B Rill run on the corrected runtime returned the same fragment
text as the failed framing arm. It passed acceptance and regression in a
single call with 218 generated tokens. The resulting patch also passed
both checks under the current, stricter judge. The earlier passing
`indexed-repair` run used 296 generated tokens. This comparison uses one
development task, one checkpoint, and one seed.
[Fresh Rill run](../expanded/results/rill-module-normalized-cpu.json).

## Candidate retention for declaration repairs

`adaptive-symbols` starts with the same retrieval and editor as `symbols`.
After a syntactically valid candidate fails public verification, it indexes
that candidate and includes the diagnostic in the next prompt. Earlier
edits stay staged while the next call changes individual declarations.
The two calls share one generated-token budget. A rejected edit retains
the earlier candidate and diagnostic, and a failed run yields no patch.

The authored controls used identical first proposals and corrections for
both strategies. The first proposals failed a public check for a faulty
Yard outage duration and a faulty Quarry receipt digest. The retained
candidates passed both independent judges after the declaration repair.
The restart control for Quarry passed the public receipt test and failed
acceptance. Both controls used zero fresh model calls.
[Authored comparisons](../expanded/results/adaptive-symbols-authored.json).

```sh
python research/expanded/adaptive_symbols_probe.py
```

The fresh Relay arm uses `relay-adaptive-symbols-cpu.json` and the staged
offline lifecycle note from the earlier runs. It gives the 4B model two
attempts within the same 1,700-token and 300-second limits. The independent
judge and starting snapshot stay fixed.

On Relay, the first public check failed at formatter dispatch. The second
call received the retained implementation and the public diagnostic. Its
684 remaining tokens ended in an incomplete edit block. The two calls
used all 1,700 output tokens, and the run scored 0/1.
[Live Relay result](../expanded/results/relay-adaptive-symbols-cpu.json).

The same budget on Yard went to two incomplete edit replies of 1,275
and 425 tokens. Neither produced a candidate to retain. The authored
module fragment for the same solution tokenized to 604 tokens, which
fits within the first reservation. [Live Yard result](../expanded/results/yard-adaptive-symbols-cpu.json).

## Public verifier and candidate continuation

The stronger Relay public verifier exercises cleanup after an exception,
independent registries, nested option copies, and CLI plugin loading.
Each is stated in the public requirements. The reference passed both
public verifiers. The new verifier rejected all three authored fault
controls that passed the original smoke test. It is staged outside the
editable snapshot. Acceptance and regression commands and support files
keep their original bytes.
[Public verifier comparison](../expanded/results/relay-public-feedback-authored.json).

Four other development fixtures showed a similar gap in the selected
fault controls. Their public checks caught zero of three for Aster and
Quarry, two of three for Rill, and one of three for Yard. To reproduce
the sampled baseline, pass the same manifest twice to
`public_feedback_probe.py`. [Public check coverage](../expanded/results/public-verifier-fault-coverage.json).

The continuation experiment restores the first valid proposal that failed
public verification from its private live trace. It runs a fresh edit on that
candidate with the stronger public verifier and a separate token limit.
Its outcome measures repair from a recorded candidate.

Run the staging commands at `fe5f522334e5e9c388a48ed0b3a38ed822e8d071` with
that revision's package installed or `PYTHONPATH=src`. That revision has
the same runtime source as the trace and includes the staging scripts.

```sh
python research/expanded/stage_reference.py benchmarks/expanded/relay-plugins.json \
  research/expanded/references/python-plugin-lifecycle.md /private/path/relay-public \
  --public-check research/expanded/public_checks/relay_lifecycle_public.py
python research/expanded/stage_candidate_repair.py /private/path/relay-original/relay-plugins.json \
  /private/path/relay-public/relay-plugins.json /private/path/relay-runs/adaptive-symbols-29/report.private.json \
  /private/path/relay-repair
```

Use `relay-continuation-cpu.json` with the resulting manifest. The stage
command checks the recorded snapshot, runtime, and judge identities and
keeps the candidate in the private destination directory.

The fresh 4B continuation hit its 1,300-token cap inside an unfinished
edit after 191 seconds. The stronger verifier rejected the saved candidate
at preflight. No new edit reached that verifier or either independent
check. The saved candidate took 1,016 generated tokens to produce. The
original run also spent 684 tokens on its failed refinement before this
separate continuation. This outcome measures generation under the cap,
with the effect of the stronger feedback on live repair still unresolved.
[Live continuation](../expanded/results/relay-continuation-cpu.json).

## Line-range repair

`range-repair` numbers the lines in the source excerpts and compiles the
model's selections against that snapshot. The editor rejects locations
outside the excerpts and overlapping edits. It preserves unaffected source,
reindexes valid candidates after failed public checks, and shares the
generated-token limit across attempts. Number prefixes count against the
source character budget.

The initial live Relay continuation produced a 61-token reply but inserted
an extra literal `path:` in the header. The addressed lines were also
absent from its excerpts. This run scored 0/1 and returned no candidate to
the independent checks. It used the same staged Relay candidate and budget
as the earlier declaration continuation.
[Initial line-range continuation](../expanded/results/relay-continuation-ranges-cpu.json).

The revised strategy prioritizes Python traceback frames from the public
verifier within half the source budget. On the same staged Relay snapshot,
it made all four local traceback locations visible within 6,200 characters.
The original numbering strategy showed two. The prompt also now uses
concrete edit-header examples.

A fresh continuation with these changes saw all four locations and
produced 761 tokens against the 1,300-token cap. Its reply copied source
line numbers, included symbol names in the edit headers, and omitted the
first block's terminator. It scored 0/1 without a candidate for independent
judging. This run tested traceback selection together with the revised
prompt. It demonstrates better source coverage on this snapshot while
leaving live repair unresolved.
[Traceback-aware continuation](../expanded/results/relay-continuation-traceback-cpu.json).

On the original Yard implementation task, the initial line editor used
all 1,700 generated tokens in two incomplete replies and scored 0/1. The
Cloud interruption stopped an earlier call before a complete journal row
existed. Its backend log had already recorded at least 1,187 generated
tokens. The recorded campaign charge is at least 2,887 generated tokens,
including that earlier call and the completed retry.
[Full Yard task](../expanded/results/yard-ranges-cpu.json).

For four authored solutions from their starting fixtures, line edits
used 23 to 41 more output tokens than module fragments under the same
tokenizer. For two known one-line repairs, the same editor reduced
the required tokens from 545 to 27 on Yard and from 152 to 38 on Relay.
All encodings passed independent acceptance and regression when replayed.
These measurements count tokenized authored replies and used no fresh
generation. [Authored controls](../expanded/results/authored-range-encodings.json).

The localized comparison stages Yard's off-by-one outage and Relay's
shallow option copy from existing development fault controls. The generated
repositories contain the faulty source, public requirements, and public
smoke tests. Both faulty starts pass regression and fail public and
acceptance checks. Each correct authored repair passes all three checks.
The live profile gives both edit strategies one attempt and 180 generated
tokens per case. Use a separate output path for each run.

```sh
python research/expanded/range_edit_probe.py
python research/expanded/stage_localized_faults.py /private/path/localized
python research/expanded/run_matrix.py freeze benchmarks/expanded/profiles/localized-repairs-cpu.json \
  /private/path/localized.lock.private.json --weights /path/to/weights.gguf
python research/expanded/run_matrix.py run /private/path/localized.lock.private.json \
  /private/path/localized/localized-faults.json /private/path/localized-runs
```

Both live 4B strategies scored 0/2. On Yard, each reply ran out of tokens
mid-edit at 180 tokens. On Relay, the range and declaration replies used
43 and 149 tokens respectively. Both failed edit parsing. The line
strategy used 223 output and 4,735 logical input tokens across both cases.
The declaration strategy used 329 output and 4,150 logical input tokens.
No live candidate reached independent judging.
[Matched live comparison](../expanded/results/localized-repairs-cpu.json).

The live line editor returned a 43-token reply for Relay's shallow-copy
fault. The reply proposed a deep copy and copied the line number into
the replacement. Its header covered the changed line and the next line,
whose number also appeared on the end marker. In a fixed-response replay,
removing the copied numbers and honoring the inclusive header deleted
the next line and still failed the public check. Applying only the line
with replacement text passed public, acceptance, and regression checks.
The two interpretations are a research control. The runtime still
requires an unambiguous edit and the original live attempt scored zero.
[Reply interpretation control](../expanded/results/relay-localized-range-replay.json).

The declaration reply proposed the same deep copy. Completing only its
abbreviated footer let the existing opening-header normalization parse it.
The replay passed public, acceptance, and regression checks without changing
the code in the reply. Both controls identify an encoding problem on this
localized task and used zero fresh model calls.
[Declaration replay](../expanded/results/relay-localized-symbol-replay.json).

```sh
python research/expanded/edit_reply_probe.py /private/path/localized/localized-faults.json \
  /private/path/localized-runs/range-repair-29/report.private.json shallow-options-leak
python research/expanded/edit_reply_probe.py /private/path/localized/localized-faults.json \
  /private/path/localized-runs/symbols-29/report.private.json shallow-options-leak
```
