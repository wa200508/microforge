# Gemma engineering capability screen

This branch follows main at `c087288` after the block-parser experiment.
Main's [call-binding study](../../studies/call-binding-study.md) shows that valid, compiled
proposals can still select the wrong library operation. Its
[Spread repair study](../../studies/spread-repair-study.md) found that additional output
and offline documentation did not rescue the tested Qwen configurations.
The [32-agent peer-memory comparison](../../studies/swarm-peers.md) improved one report
from 11 to 12 correct citations under immediate sharing, but no arm passed
full independent acceptance. Those findings make a matched individual
capability screen a useful next step for this branch's local checkpoint.

Gemma passed four of six smoke cases in the block-parser experiment under
both strict and permissive replay. One remaining response hit the 512-token
cap and another named an invalid target. This screen gives it more room and
asks whether success transfers to debugging and documented API integration.

## Frozen comparison

- Checkpoint: existing `gemma-4-E4B-it` Q4_K_M; hash and endpoint are pinned
  in [the profile](../../../benchmarks/expanded/profiles/gemma-engineering-deployment.json).
- Smoke pilot: all six fixtures, scaffold, seed 0. This is a configuration
  diagnostic: context, attempt and token budgets all increase together.
- Engineering panel: `delayed-retry` and `lease-api`, baseline versus
  scaffold, seeds 0 and 1. All fixtures fit in the context allowance.
- Each case receives two attempts, 8,000 context characters, 4,096 total
  output tokens, 300 seconds and 30-second verification commands.
- Temperature is 0.2; both permissive parser flags stay fixed. Each strategy
  uses its normal editor and prompt. This compares workflows, not an isolated
  parser effect. The API task has no public verifier, so a second attempt can
  repair rejected edits but does not receive independent-judge feedback.
- Independent acceptance and regression score every applied candidate.
  Failed and capped replies remain in private traces and usage journals.
- Pass milestone: one workflow passes both engineering assignments with
  clean regression checks on both seeds. The smoke pilot does not count
  toward this milestone. Development fixtures are not held-out evidence.

The schedule is fixed before inference: five suite runs, 14 case outcomes,
at most 28 agent inference attempts. Stop after the schedule even if the
milestone fails. Do not tune prompts, change parsers or add favorable trials
mid-panel. Classify truncation, invalid edits and behavioral failures
separately before choosing a follow-up. The outer live runner has a
35-minute campaign limit and a separate 40-minute recovery watchdog.

## Run and recover

```sh
.venv/bin/python research/run_checkpoint_screen.py --check-controls
.venv/bin/python research/run_checkpoint_screen.py --freeze \
  --state /private/gemma-engineering-screen \
  --weights /path/to/gemma-4-E4B-it-Q4_K_M.gguf
.venv/bin/python research/run_checkpoint_screen.py --state /private/gemma-engineering-screen
```

The freeze records runtime, runner, manifest, support-file, model and fixture
hashes. Restart the last command to reuse completed calls and compatible
case journals. Inference reservations and returned usage are flushed
separately from completed cases. Each completed suite is replayed without
inference before publication. Public reports omit replies, patches and
verification logs. Changes to frozen inputs require a fresh state directory.

Host simulation management stays outside the experiment runner. The local
detached wrapper uses the existing supervisor's `PAUSE` marker and graceful
container stop, restores the original resident model, and resumes the
simulation in cleanup. Its independent watchdog releases the pause if the
wrapper dies. Status and recovery records are retained in
`/tmp/microforge-gemma-capability-20261219/`.

## Results

The complete fixed panel used 23 inference calls, 35,486 reported generated
tokens and 704.3 seconds of case time, including unsuccessful cases. Model
startup, switching and host pause/resume time are outside those case times.

| Panel | Workflow | Seed | Acceptance and regression |
| --- | --- | ---: | ---: |
| Smoke | scaffold | 0 | 5/6 |
| Engineering | baseline | 0 | 0/2 |
| Engineering | scaffold | 0 | 0/2 |
| Engineering | baseline | 1 | 0/2 |
| Engineering | scaffold | 1 | 0/2 |

The smoke configuration gained `parse`; `cart` completed both replies but
named an invalid edit target. Multiple settings changed relative to the
earlier 4/6 pilot, so this does not isolate the effect of additional tokens.

No engineering candidate reached independent judging. Fifteen of the 16
engineering calls ended at the 2,048-token per-attempt cap. Twelve returned
empty final reply text. The other four returned partial or malformed edit
blocks; one finished normally but used a module block where scaffold
required a file block or a named declaration. Reported generated tokens
therefore do not imply an equally long final edit. The complete fixed panel
does not establish the two-assignment, two-seed capability milestone. These
are generation and editing failures, not eight independently rejected
implementations.

The [summary and failure audit](../../results/gemma-engineering-summary.json)
links all five public reports. The
[environment record](../../results/gemma-engineering-environment.json) includes
the frozen runtime, runner, model, fixture and judge hashes. All completed
live outcomes matched replay without additional inference. Original private
replies, patches and usage journals remain in the private state directory.

## Post-panel budget-allocation diagnostic

After both seed-0 workflows and the seed-1 baseline produced no candidates,
their recorded calls all ended at the 2,048-token per-attempt cap. Most final
reply texts were empty; one contained an incomplete edit. The agent splits
the 4,096-token case allowance across its two attempts. This observation
motivates a separate diagnostic after the full fixed panel has finished.

The [diagnostic profile](../../../benchmarks/expanded/profiles/gemma-engineering-single-completion.json)
changes scaffold seed 0 to one full 4,096-token completion on each of the
same two engineering cases. Task, context, sampling, time limit, parsers,
judges and total per-case token allowance stay fixed. Run each case once,
preserve both failures and successes, and replay completed results. This
post-panel diagnostic tests budget allocation and does not replace any
original verdict or satisfy the two-seed milestone.

### Diagnostic result

| Case | Generated tokens | Completion | Live acceptance | Regression |
| --- | ---: | --- | --- | --- |
| delayed-retry | 2,969 | stop | Passed | Passed |
| lease-api | 2,353 | stop | No candidate: invalid target | Not evaluated |

Both replies completed and exceeded the previous per-call cap. The queue
repair passed the independent tests, establishing one useful repair under
this configuration. The diagnostic used two calls, 5,322 generated tokens
and 108.2 seconds. It spent fewer tokens per case than the fixed two-attempt
arms, but covers only one seed and one successful task.
[Public report](../../results/deployment-gemma4e4b-single-completion-scaffold-s0.json)
and [diagnostic provenance](../../results/gemma-engineering-single-completion-summary.json).

The API reply explicitly named `worker.py` but opened a `PYTHON` module
block rather than the scaffold protocol's `FILE` block. A separate archived
reply intervention changed only that header's kind and replayed the body
unchanged. The candidate then preserved regression behavior but failed
independent acceptance: an `OSError` raised by acknowledgement was retried,
although the task permits retry only for an `OSError` from `send`.
[Header-only replay](../../results/gemma-engineering-header-replay.json).
The live verdict stays invalid-edit. Fixing the envelope would expose a
behavioral defect rather than turn this into a passing API integration.

The next controlled step is to retain one full-budget completion as the
candidate configuration, repeat the queue result on the second seed, and
test API exception-scope handling using only its public task and manual.
Keep unchanged direct-generation controls and independent judging. A repair
condition using task-derived counterexamples should be a separate arm;
independent-judge output must not enter the model context. The original
two-assignment milestone remains open.

Both live phases used detached host wrappers with cleanup handlers and
independent recovery watchdogs. They exited cleanly and resumed the
collision simulation, with the final resume verified at
`2026-12-20T02:25:49Z`. The PAUSE marker is gone, Mistral is restored, and
the solver is advancing again. Restart uses the supervisor's last validated
periodic checkpoint, so the short post-checkpoint interval is recomputed.
Diagnostic status and logs are retained under
`/tmp/microforge-gemma-single-completion-20261219/`.
