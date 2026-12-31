# Correcting hypotheses with executable evidence

This development experiment compares one reviewer with a reviewer that
hands a causal investigation to another virtual agent using the same
resident model. It concerns bounded diagnosis on two existing fixtures.

Lendline asks which boundary determines whether a failed import leaves
durable receipts. Its probes compare failure on a late event with failure
after the batch has reached projection publication. Quarry asks what
causes duplicate inventory rows on repeat after process interruption.
Its probes compare repeats after stops before commit, after commit, and
after making the receipt visible. All commands execute in disposable
copies of the trusted fixtures. The runner chooses among declared probes
using the model's selected probe identifier.

The model receives a symptom, several candidate explanations, selected
entry-point source, and a catalogue of public probes. The initial
reviewer chooses a hypothesis, a rival, and predictions for each before
the runtime produces the observation. The same initial packet seeds all
three arms. Each arm gets an investigation turn and a final decision
turn. The two evidence arms may request a second, different probe.

| Arm | Investigation | Final decision |
| --- | --- | --- |
| Source-only control | The reviewer considers the initial proposal and public source. | The reviewer sees both proposals and source. |
| Single with evidence | The reviewer sees its initial proposal and the requested observation. | The reviewer sees both proposals and observed outcomes. |
| Independent investigator | A second agent sees the requested observation and both rival predictions with the initial preference withheld. | The original reviewer sees both proposals and observed outcomes. |

Both evidence arms begin with the same requested observation. They
have the same opportunity to gather additional evidence. Record any
difference in the probes they actually request. Each call allows 1,024
generated tokens and 420 seconds. The CPU server allows up to 512 native
reasoning tokens per call. The shared initial request uses base seed 29.
The investigation and decision use seeds 30 and 31 for every arm.

Score the final choices independently after all arms have run. Record
the original choice, incorrect-to-correct and correct-to-incorrect
transitions, the probes requested, whether observations distinguished
the predicted outcomes, and whether the final decision credits the
matching prediction. A corrective result requires an initially wrong
choice, a distinguishing observation, a correct evidence-based revision,
and a control that retains the error. Correct initial guesses test
retention and leave the primary correction question open. A swarm
advantage in this screen requires a correct, grounded revision where
the evidence-equipped single reviewer fails. A positive diagnosis result
would still require testing on full engineering tasks under the
collaborative-advantage milestone.

The investigator can assign an incorrect prediction to a hypothesis.
Matching the model's prediction therefore measures internal consistency.
A separate semantic audit compares observations with the actual
implications of the written hypotheses. For example, an error on a late
event predicts rollback under either a CLI-wide transaction or a
transaction covering just the import. A failed publication distinguishes
those explanations. The audit records unspecified predictions as
unknown and is applied only to saved runs. It supplies no information to
participating agents during inference.

## Run

```sh
llama-server -m /path/to/qwen3-4b.gguf --alias qwen3-4b --port 18082 \
  -ngl 0 -t 2 -c 16384 -np 1 --no-repack --cache-ram 0 --no-cache-prompt \
  --reasoning on --reasoning-format deepseek --reasoning-budget 512
for case in lendline quarry; do
  python research/expanded/causal_collaboration.py --case "$case" \
    --state "/private/causal-live-$case" \
    --profile benchmarks/expanded/profiles/causal-qwen3-4b.json \
    --weights /path/to/qwen3-4b.gguf
done
```

For checkpoint transfer, repeat the two cases with the Qwen3.5 4B
profile, the `qwen35-4b` server alias, and a separate directory for
each run. Use `python research/expanded/causal_prediction_audit.py
/private/causal-live-lendline/report.json` to check a finished report.

To validate probe execution and the handoff independently, run the same
script with `--check-probes`, a fresh state directory, and no model
arguments. Authored scripted replies exercise the incorrect-to-correct
path. Live cases run with fresh inference and independent scoring. The
runtime persists dispatches, hypotheses, and observed fixture behavior
locally. A resumed run reuses completed phases and treats an interrupted
dispatch as a cancelled attempt with unknown usage.

## Qwen3 4B Lendline result

The initial reviewer chose a transaction covering import and projection.
It predicted that a late rejected event would leave committed receipts
under that hypothesis, although that hypothesis predicts rollback. All
three arms selected the import-only transaction after reconsidering.
The source-only control reached it from the available source and two
additional inference calls.

| Arm | Initial choice corrected | Evidence cited | Generated tokens after the shared proposal |
| --- | --- | --- | ---: |
| Source-only control | Yes | Source | 1,092 |
| Single with evidence | Yes | Failed publication | 1,093 |
| Independent investigator | Yes | Failed publication | 1,095 |

The shared proposal used 567 generated tokens. Both evidence arms requested
the publication probe after the initial probe failed to distinguish the
two candidate boundaries. Both made the same reversed predictions about
publication failure. Their final choices and citations were consistent
with the observed outcomes. The source-only control also corrected the
error, leaving the contribution of evidence and collaboration
unresolved. [Live and scripted measurements](../expanded/results/causal-collaboration-cpu.json)

## Qwen3 4B Quarry result

The initial reviewer correctly attributed duplicate imports to an
unconditional database insert. The evidence-equipped single reviewer
retained that diagnosis. The source-only and independent-investigator
arms both switched to the incorrect claim that a visible receipt
prevents duplicate imports.

Both evidence arms requested the same second probe and observed that
stopping after commit but before publication produces duplicate rows on
repeat. That observation is consistent with both surviving hypotheses.
The independent investigator predicted duplication for only one of
them, and the final reviewer used the matching outcome to endorse
that hypothesis. A repeat after publication would distinguish them,
and neither arm requested it. This separates reaching the correct
answer from selecting evidence that can establish the explanation.

The shared proposal used 568 generated tokens. The source-only,
single-with-evidence, and independent-investigator arms used 1,091,
1,080, and 1,097 additional generated tokens, respectively. This
checkpoint produced a tie on Lendline and a worse Quarry diagnosis
with the investigator under comparable inference costs.

## Cross-check with Qwen3.5 4B

| Checkpoint | Fixture | Initial diagnosis | Source-only | Single with evidence | Independent investigator |
| --- | --- | --- | --- | --- | --- |
| Qwen3 4B | Lendline | Incorrect | Correct | Correct | Correct |
| Qwen3 4B | Quarry | Correct | Incorrect | Correct | Incorrect |
| Qwen3.5 4B | Lendline | Incorrect | Incorrect | Incorrect | Incorrect |
| Qwen3.5 4B | Quarry | Correct | Incorrect | Correct | Incorrect |

The Qwen3.5 Quarry run reproduced the failure to distinguish the two
remaining hypotheses. Both evidence arms tried the same pre-publication
stop. The investigator favored the receipt-dependent explanation, and
the final reviewer followed it. Across all four matched comparisons,
the two evidence arms requested the same second probe.

On Lendline, Qwen3.5 initially proposed that each event commits
independently. It correctly predicted that a late error would preserve
the earlier event under that explanation. The late-error test showed
that the event was discarded. Both evidence arms also ran the
failed-publication test, so the two observations together supported
only the import-wide transaction. All three arms selected the original
explanation. The investigator arm cited the publication probe, which
alone was compatible with the selected explanation.

| Arm | Correct diagnoses | Logical input tokens | Generated tokens | Inference and decode time |
| --- | ---: | ---: | ---: | ---: |
| Source-only | 1/4 | 5,469 | 6,661 | 894 s |
| Single with evidence | 3/4 | 5,956 | 6,652 | 904 s |
| Independent investigator | 1/4 | 5,909 | 6,607 | 901 s |

The totals charge each arm for the same initial proposal as it would
pay in a standalone run. Each arm made two additional inference calls
per case. Model loading, probe execution and offline scoring are
outside the inference totals. Observed peak llama.cpp process RSS was
4.75 GiB for Qwen3 and 3.47 GiB for Qwen3.5.

The evidence-equipped single reviewer retained the correct Quarry
diagnosis on both checkpoints, even though neither arm ran the probe
that would rule out the receipt-dependent explanation. The investigator
added no correct diagnoses over that reviewer in this screen. The
evidence-based revisions on Qwen3 Lendline coincided with a source-only
correction. The criterion requiring a grounded correction and an
incorrect source-only control was unmet. This comparison uses two
development fixtures and one seed per checkpoint, with supplied
hypotheses and publicly specified probes. The semantic audit was
added after inspecting the first proposal and applied to the saved
reports. [Complete measurements](../expanded/results/causal-collaboration-cpu.json)
