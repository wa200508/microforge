# Engineering cycle

These development measurements follow the [project standard](../measurement-policy.md). The [study register](../measurement-register.json) separates observed operating points from the sweeps, controls and independent transfer still needed.

The nine engineering tasks are development tasks. The runtime receives each task,
its source files, and the output of its declared public verifier. MicroBench alone
runs independent acceptance and regression judges. The agent receives no
reference solution or judge feedback during a run.

The reliability target is all nine cases passing independent acceptance and
regression on two full runs with different seeds, with the model revision,
strategy, prompt, case inputs, and limits frozen before those repeat runs.
This measures repeatability on the development suite. Generalization still
requires fresh repositories and independently authored tests.

## Comparisons

Use a fixed model checkpoint and compare the existing anchored-JSON baseline
with ranked retrieval, deterministic patch assembly and validation, independent
candidate search, and deterministic search followed by test-guided repair.
Record output reservations, actual tokens, latency, public verification outcomes
and independent scores, including failed tasks. Limited runs on individual cases
can diagnose failures but do not establish a suite pass rate.

The initial CPU server uses the Qwen3 4B GGUF and llama.cpp build pinned in the
[CPU smoke results](../README.md). The engineering run increases context to
8,192 tokens and keeps one inference slot. A representative invocation is:

```sh
microbench benchmarks/engineering/suite.json --evidence cpu --api openai \
  --endpoint http://127.0.0.1:18081/v1 --model qwen3:4b \
  --strategy adaptive --attempts 1 --output-tokens 1100 --seconds 155 \
  --seed 0 --progress
```

To run the optional public-check intervention, stage an identical set of case
snapshots with additional trusted verification commands:

```sh
python research/engineering-cycle/prepare_feedback.py /path/to/feedback-suite
```

Add `--contracts` for the richer public contract checks. Add `--counterexamples`
for a public translation probe that compares the source and port on the same
inputs and prints any difference. Use the printed manifest path for that arm. Keep the original manifest for
comparisons that isolate the agent from the added feedback. Run the two modes
with the same token budget, case order, and server configuration before
interpreting a difference as causal.

For failure analysis, add `--case ID`. Multiple `--case` flags select multiple
cases. Keep replies and execution traces private when using `--trace`.

## What the runtime handles

- Execute trusted public tests against an unchanged snapshot and pass the concise
  failure evidence forward.
- Convert complete file blocks into checked patches, validate paths, and reject
  malformed Python and JSON before running tests.
- Generate a bounded set of small guard variants from the Python syntax tree.
  The adaptive strategy accepts one without model calls only if a previously
  failing public check passes, and MicroBench still runs the independent judges.
- Retain syntactically valid candidate changes across repair turns in an isolated
  working snapshot and reconstruct the next prompt from it. Only the final
  verified cumulative patch is emitted.

A weight-training comparison needs separate, license-cleared training examples.
Keep engineering challenge solutions and judge scripts out of training data.
Use matched checkpoints, an identical inference scaffold, and fresh tasks
before attributing a change to fine-tuning. Model selection and prompt examples
measure different interventions.

## Initial measurements

The original Qwen3 4B anchored-JSON baseline on the nine unchanged case snapshots
passed 0/9 on seed 0. It used one attempt per case, up to 1,100 generated tokens,
an 8,000-character source budget, a 155-second per-case limit, and a CPU server
with one slot. Six proposals were rejected by the editor. Two other proposals
failed independent execution due to missing imports, and one failed its public
queue check. Wall time summed over cases was 721.6 seconds. The server reported
5,459 logical input tokens and 3,322 output tokens.

On the queue case, deterministic guard replacement passed the public check
and both independent judges on three reruns with different seed arguments.
Each rerun activated zero model calls. The seed argument is irrelevant when
inference is skipped. The solver changed a mapping membership guard to compare
the scheduled record with the record removed from the heap. A separate
unit test has also exercised the boundary-comparison variant on unrelated code.

These observations isolate two contributions from the runtime. The queue
change came from deterministic search plus executable evidence. The baseline
transport failures show the cost of making the model reproduce edit anchors.
A missing import check can eliminate a class of execution errors, while the
underlying behavioral obligations still need verification.

The first adaptive CPU pass with the same Qwen3 4B checkpoint passed 1/9.
All eight initial model replies were convertible to patches. The queue passed
without inference. Three model-generated patches passed public checks and
failed independent acceptance. Five failed the public checks. Three failed
repairs repeated the same code, so resampling under a changed seed alone did
not reliably produce an alternative. This pass changed public feedback, token
budget, and server scheduling together. It is a diagnosis of that bundle of
changes, not a controlled estimate for each component.

Replay of the initial Git answer with import completion inserted the missing
`subprocess` import. Execution then failed because the command was not scoped
to the repository passed to the function. This separates a repairable
mechanical error from a missing behavioral requirement in one fixed reply.

A second deterministic operator extracts a named loop predicate when the task
specifies the new module, signature, and calling functions. It derives the
predicate from the existing Python AST, preserves the loop actions, adds the
qualified call to each site, and requires the public check to pass. The catalog
refactor passed both independent judges in two runs with zero model calls.
A unit test exercised the same operator on an unrelated filtering and scoring
example with different names and conditions.

## Follow-up measurements

The alternate Qwen3.5 4B checkpoint passed 4/9 under the original judges with
two attempts per case and expanded public checks. The accepted cases were the
queue, Earth-model diagnosis, lease migration, and SQLite integration. A later
judge coverage check identified defects in the lease and SQLite patches.
The endpoint timed out on the refund
attempt. The other failures were a translation contract error, unresolved
shared-policy behavior, an incorrect Git branch history, and a broken
checkpoint CLI. The alternate model was
`unsloth/Qwen3.5-4B-GGUF@e87f176479d0855a907a41277aca2f8ee7a09523`,
`Qwen3.5-4B-Q4_K_M.gguf`, SHA-256
`00fe7986ff5f6b463e62455821146049db6f9313603938a70800d1fb69ef11a4`.
The CPU server used llama.cpp b13146, two threads and two inference slots.

A subsequent two-case CPU trial produced three rejected responses on each task.
Replaying the same replies after adding edit-envelope normalization made the
second Git proposal executable. It passed both judges without generating new
tokens. Normalization also exposed a real translation defect: the Python port
accepted a span above JavaScript's safe-integer limit. This was an unchanged
model reply, so the replay separates edit transport from code behavior.

The `--repair` benchmark profile adds public diagnostics for branch ancestry,
refund balance and retry effects, and checkpoint CLI compatibility. Independent
judge scripts and fixture files are unchanged. The runtime also supports
precise Python symbol edits and compiles named Git operations and atomic JSON
writes from bounded descriptions. These primitives handle file placement and
operation mechanics, while candidate logic still faces executable tests.

## Verifier-guided repairs and interruption recovery

A later replay took the first failed lease and Git replies from seed 11.
The lease verifier observed one acquired batch and emitted a typed exhaustion
diagnostic. The runtime wrapped the existing code in a loop and resolved the
exception-module alias using a unique local declaration. The Git verifier
requested a single-parent backport. The runtime replaced a plain merge with
a cherry-pick and removed an immediately following redundant commit with the
same repository scope. Both replays passed independent acceptance and
regression with zero new model calls. These operators act on an existing edit
and keep it only if the public check passes.

Template compilation, patch normalization, and evidence-driven edits have
separate measurements. An authored recipe tests the compiler. Reusing a saved
reply tests an intervention with fixed model output. A live run tests how
often the system produces a usable result end to end. The same reports should
keep those evidence sources distinct.

Use `--trace --journal /private/path/run.jsonl` for a resumable live run.
After interruption, use the same model checkpoint, runtime, suite and
options with `--resume-from /private/path/run.jsonl` and a new journal path.
A journal stores case rows as they complete. Runtime, snapshot and verifier
hashes guard against mixing revisions, and resumed results identify the
rows restored from disk. The cumulative case times include restored rows.

The expanded public profile also reports observed ledger state before a refund
failure and tests the Node SQLite adapter against repeated updates, rollback,
and reopening a database. A debit tool compiles the mechanical journal update
from a model-supplied binding description. It checks request replay before the
balance cap and records a new debit exactly once in the supplied journal
interface. The authored tool recipe passed both refund judges. This tests the
compiler. A live pass also requires the model to bind the existing interfaces
and integrate the caller correctly.

### Seed 11 continuation

The seed-11 CPU campaign finished at **4/9** across two server sessions.
Four completed cases passed before interruption, and the lease case failed.
The continuation ran the remaining four cases. Its SQLite and Git attempts
exhausted their retries, and its refund and checkpoint attempts hit the
per-case CPU deadline. The segmented report records combined case durations.
It has no continuous wall-time measurement.

Replaying those same nine sets of replies with the updated editor and public
verification profile passed **6/9** with zero additional model calls. The
lease and Git repairs account for the two additional passes. This is a
comparison of the full scaffold and public-check changes with fixed model
output. Both reports use the same independent acceptance and regression
judges. The SQLite, refund, and checkpoint cases still fail that replay.

The interrupted campaign used a legacy row-only journal. The next live run
uses the resumable format with a configuration header. To recreate the
latest profile and run a fresh seed locally:

```sh
python research/engineering-cycle/prepare_feedback.py /path/to/engineering-profile \
  --contracts --counterexamples --repair
microbench /path/to/engineering-profile/suite.json --evidence cpu --api openai \
  --endpoint http://127.0.0.1:18081/v1 --model qwen35:4b --strategy adaptive \
  --attempts 3 --output-tokens 2800 --seconds 425 --workers 2 \
  --seed 29 --temperature 0.35 --progress --trace --journal /private/path/seed29.private.jsonl
```

A focused independent-candidate run used seed 41, temperature 0.60, and the
expanded SQLite contract. Both completed candidates failed public execution
with different API errors. One read a missing row without handling the empty
result, and the other called the database constructor without `new`. The
third request hit the case deadline. This small run establishes observed
candidate diversity and its cost. It produced no accepted patch.

### Seed 29 interventions

The frozen seed-29 CPU run passed **3/9**. Queue repair and refactoring
required zero model calls, and release history required one. The Earth-model
patch passed the public probe and failed independent acceptance on the frame
acronym. The SQLite and refund cases exhausted their retries, and checkpoint
migration hit the case deadline. The run overlapped the independent SQLite
trial on the same two CPU cores, so its timing is descriptive. The
[CPU report](../engineering-cycle/results/cpu-qwen35-adaptive-seed29.json) includes every case.

Replaying the saved replies for all nine cases with the updated public profile
and runtime raised the score to **5/9** without a new model call. Translation and
lease repairs account for both gains. The
[replay report](../engineering-cycle/results/replay-qwen35-seed29-composed-repairs.json) records
the attempted repairs and the independent scores.

The seed-29 translation reply had correct values in lists of Python tuples.
The translation contract required lists of lists and separately required an
upper bound on the width. A saved-reply replay passed both independent judges
on its first candidate after composing the two verifier-guided edits.

The seed-29 lease adapter rebuilt the supplied pool from implementation-specific
attributes. Its exception handler also caught errors from multiple operations.
The public probe now checks both object identity and which errors propagate.
The runtime replaced the constructor call with the supplied dependency and
split the handlers by operation. Replaying the original first reply passed
both independent judges after those edits, without additional inference.

The expanded SQLite probe checks accumulation, validation, rollback, and
reopening in separate databases, then summarizes the observed failures. The
probe still uses the real Node SQLite API. This development intervention gives
the repair turn evidence for more than the first failing operation.

The `declarative` strategy gives supported operations a dedicated prompt for
the existing recipe compilers. Its trace records the requested recipe and
whether it compiled. The approach tests whether the model can identify
repository-specific bindings while the runtime supplies the implementation
of the operation. The focused arm uses the Git, refund, and checkpoint cases,
seed 29, three attempts, up to 1,700 generated tokens, and 330 seconds per case.
The strategy uses adaptive editing for other task descriptions and switches
to it when a submitted recipe repeats an already failed candidate.

The [first recipe trial](../engineering-cycle/results/cpu-qwen35-declarative-seed29.json) passed
**1/3**. The model supplied a checkpoint migration recipe in 101 generated
tokens. The Git recipe omitted the release and final branch switches on all
three replies. The refund replies bypassed the recipe and the case hit the
deadline. The next recipe revision accepts JSON bindings for both the debit
and dispatch branch, and the Git prompt calls out branch transitions.

The [revised recipe trial](../engineering-cycle/results/cpu-qwen35-declarative-json-seed29.json)
passed **2/3**. Git passed after two verifier-guided revisions, and checkpoint
migration again passed on its first 101-token recipe. Refund failed on
unresolved repository bindings. A compact refund recipe now asks the model
for the new method and its request fields. The compiler derives the object
lookup and eligibility field from the existing state transition, and derives
the journal entry fields from its balance calculation. An authored binding
passed both independent judges through this path.

To reproduce the offline reference intervention, stage the public diagnostic
profile with a bounded coordinate-frame note. The note gives the definitions
of multiple frames. The model still identifies the frame from the code and
reports the source-derived dimensions.

```sh
python research/engineering-cycle/prepare_feedback.py /path/to/reference-profile \
  --contracts --counterexamples --repair \
  --reference earth-models=research/engineering-cycle/references/coordinate-frames.md
```

`--reference` adds to a case's prompt input. This is a post-failure development
intervention. MicroBench records the augmented prompt through the manifest
hash, source through the snapshot hash, and judges through support file hashes.

The [focused CPU arm](../engineering-cycle/results/cpu-qwen35-reference-and-sqlite-seed29.json)
passed the Earth-model case on its first reply with the offline reference.
The SQLite case exhausted three attempts. Two tried `db.transaction`, an API
from a different SQLite library. The Node adapter diagnostic now points to
its explicit transaction operations. A separate recipe compiles durable
accumulation, bound SQL parameters, input validation, and rollback from
method names and schema fields supplied by the model.

The SQLite recipe passed both independent judges on
[seed 29](../engineering-cycle/results/cpu-qwen35-sqlite-recipes-seed29.json) and
[seed 47](../engineering-cycle/results/cpu-qwen35-sqlite-recipes-seed47.json). It used 103 generated
tokens on the first seed and 289 across three attempts on the second. Both
runs use the strengthened database rollback judge. They are repeatability
evidence for one task.

### Independent judge coverage

Two patches from the initial Qwen3.5 run passed the earlier judges and failed
against the strengthened conditions. The SQLite patch accepted an integer
beyond the safe range. The lease patch treated an acknowledgement I/O error
as a failed delivery. The [fixed-patch rescore](../engineering-cycle/results/rescore-qwen35-independent-judge-coverage.json)
records both sets of judge hashes. The new SQLite judge also injects a failed
database write and checks that the preceding write rolled back. The lease
judge checks propagation for faults from both operations.

Use the judge hashes when comparing scores. The original results describe
their frozen evaluation. Local validation passed for both the engineering
suite and diagnostic profile. CI now runs both checks.

On the strengthened judges, fixed-reply replays passed **6/9** for seed 11 and
**5/9** for seed 29. Both lease patches pass after the runtime scopes the
exceptions and completes any required imports or batch iteration. These
replays keep the model output fixed. The reports include each exact runtime
and judge hash. [Seed 11 replay](../engineering-cycle/results/replay-qwen35-seed11-stricter-judges.json)
and [seed 29 replay](../engineering-cycle/results/replay-qwen35-seed29-stricter-judges.json).

### Full declarative run

The first full declarative CPU run passed **6/9** with the strengthened
judges. Translation split mapping keys and values into separate arrays.
SQLite proposals misidentified the factory. Refund proposals mixed executable
expressions with declarative bindings. The runtime now converts mapping
columns to ordered pairs, checks exact integer types when a boolean is
rejected by the source contract, reads the SQLite factory from its existing
export, and resolves a refund eligibility expression against an actual state
transition in the repository. [CPU report](../engineering-cycle/results/cpu-qwen35-declarative-full-seed29.json).

Replaying the same replies with these changes passed **9/9** with zero new
model calls. The result isolates changes to editing and public checks while
holding the model replies fixed. [Replay report](../engineering-cycle/results/replay-qwen35-declarative-strict-seed29.json).

The fresh repeatability arm uses the `declarative` strategy, seeds 29 and 47,
three attempts, a 2,800-token output budget, a 425-second limit per case,
temperature 0.35, and two workers. Stage the offline reference and public
diagnostic profile above before starting the runs. The private journal
allows recovery after an interruption with the same code and run settings.

The first fresh seed-29 run passed **8/9** with 1,357 generated tokens
across all nine tasks. Refund was the only miss. All three model replies
located the dispatch route but targeted the journal class. The compiler now
checks for a uniquely named service with the state transition stated in the
task and a journal matching the proposed methods. A fixed-reply replay of
the run then passed **9/9**. [CPU report](../engineering-cycle/results/cpu-qwen35-reliability-seed29.json)
and [replay report](../engineering-cycle/results/replay-qwen35-declarative-service-binding.json).

Seed 47 passed **9/9** with 1,941 generated tokens and zero regressions
on the same runtime and inputs as the 8/9 seed-29 run. This is the first
full live pass. The subsequent repeatability arm includes the service
binding fix and freezes that revision for both seeds.
[Seed 47 CPU report](../engineering-cycle/results/cpu-qwen35-reliability-seed47.json).

### Binding fix and repeatability

With the service binding fix, both live seeds passed the refund case. Each
run passed **8/9**. Seed 29 wrapped the existing lease pool in a new
constructor, while seed 47 sorted series within each bucket. The latest
verifier-guided repairs address those two shapes. Replaying each complete
run with the updated runtime and public profile passed **9/9** on both seeds.
[Seed 29 CPU report](../engineering-cycle/results/cpu-qwen35-binding-fix-seed29.json),
[seed 47 CPU report](../engineering-cycle/results/cpu-qwen35-binding-fix-seed47.json),
[seed 29 replay](../engineering-cycle/results/replay-qwen35-binding-fix-seed29.json),
and [seed 47 replay](../engineering-cycle/results/replay-qwen35-binding-fix-seed47.json).

### Repeatability result

Qwen3.5 4B passed all nine development tasks on both fresh CPU runs with a
single frozen runtime, manifest, public profile, and set of independent judges.
The queue repair and policy refactor took zero model calls on both seeds.

| Seed | Acceptance and regression passes | Generated tokens | Elapsed seconds |
| --- | ---: | ---: | ---: |
| 29 | 9/9 | 1,225 | 337.2 |
| 47 | 9/9 | 1,433 | 368.9 |

This meets the development repeatability target. It establishes performance
on these nine tasks on the tested CPU configuration. Evaluation on held-out
repositories and comparison with 30–32B models are future experiments.
[Seed 29 report](../engineering-cycle/results/cpu-qwen35-frozen-seed29.json) and
[seed 47 report](../engineering-cycle/results/cpu-qwen35-frozen-seed47.json).
