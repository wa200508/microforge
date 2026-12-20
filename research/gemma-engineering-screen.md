# Gemma engineering capability screen

This branch follows main at `c087288` after the block-parser experiment.
Main's [call-binding study](call-binding-study.md) shows that valid, compiled
proposals can still select the wrong library operation. Its
[Spread repair study](spread-repair-study.md) found that additional output
and offline documentation did not rescue the tested Qwen configurations.
The [32-agent peer-memory comparison](swarm-peers.md) improved one report
from 11 to 12 correct citations under immediate sharing, but no arm passed
full independent acceptance. Those findings make a matched individual
capability screen a useful next step for this branch's local checkpoint.

Gemma passed four of six smoke cases in the block-parser experiment under
both strict and permissive replay. One remaining response hit the 512-token
cap and another named an invalid target. This screen gives it more room and
asks whether success transfers to debugging and documented API integration.

## Frozen comparison

- Checkpoint: existing `gemma-4-E4B-it` Q4_K_M; hash and endpoint are pinned
  in [the profile](../benchmarks/expanded/profiles/gemma-engineering-deployment.json).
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

The frozen panel is pending. Publication will include all five reports,
case-level outcomes, costs, failures and the milestone verdict.

## Post-panel budget-allocation diagnostic

After both seed-0 workflows and the seed-1 baseline produced no candidates,
their recorded calls all ended at the 2,048-token per-attempt cap. Most final
reply texts were empty; one contained an incomplete edit. The agent splits
the 4,096-token case allowance across its two attempts. This observation
motivates a separate diagnostic after the full fixed panel has finished.

The [diagnostic profile](../benchmarks/expanded/profiles/gemma-engineering-single-completion.json)
changes scaffold seed 0 to one full 4,096-token completion on each of the
same two engineering cases. Task, context, sampling, time limit, parsers,
judges and total per-case token allowance stay fixed. Run each case once,
preserve both failures and successes, and replay completed results. This
post-panel diagnostic tests budget allocation and does not replace any
original verdict or satisfy the two-seed milestone.
