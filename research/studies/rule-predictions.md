# Executable predictions for causal probes

The prediction study showed how a wrong model prediction can undermine
an accurate test. This experiment asks whether a model can express each
proposed mechanism as a small reusable rule. The runtime evaluates the
rule to obtain predictions, selects probes, and eliminates contradicted
hypotheses. [Prediction study](prediction-study.md)

## Comparison

Quarry tests duplicate inventory rows after a process interruption.
Its probes vary batch size and interruption point. Spread tests the
loss of population variance. Its probes vary offset, input separation,
rounding, and overflow. Both use the existing starter implementations.
Each model receives the same hypothetical mechanisms, fields, and three
public probe inputs in both arms.

| Arm | Model output | Assessment |
| --- | --- | --- |
| Direct predictions | A label for each public probe and hypothesis | Prediction accuracy and diagnosis on public inputs |
| Executable rules | One scalar Python expression per hypothesis | The same public assessment, plus replay on five additional inputs per fixture |

The expression interpreter supports named input fields, scalar arguments,
arithmetic, comparisons, boolean operators, conditionals, and round.
It bounds expression and integer sizes and evaluates an explicit syntax
tree. The runner records syntax rejection, invalid computed outcomes,
unknown predictions, and incorrect concrete predictions separately.

The two arms use one inference call each at the same seed, token cap,
and wall-clock limit. They use the same two-probe selector. Transfer
inputs are fixed before inference and withheld from both prompts.
The saved rules predict them with zero additional model calls. Reference
predictions and the observed fixture behavior assess the predictions
and the selected diagnosis independently. A rule should improve
supported diagnoses or reduce incorrect predictions under comparable
resources, and preserve useful predictions on additional inputs.
A partial rule, a wrong diagnosis and abstention are reported explicitly.

This screen uses two existing development fixtures and one seed on each
of Qwen3 4B and Qwen3.5 4B. It measures the ability to express supplied
mechanisms. The authored control checks all 48 prediction cells across
public and transfer inputs and executes all 16 probes on the existing
fixtures. It also checks rejection of unsupported expressions and
invalid arithmetic.

## Run

```sh
python research/expanded/rule_prediction_study.py --check-controls

llama-server -m /path/to/qwen3-4b.gguf --alias qwen3-4b --host 127.0.0.1 --port 18082 \
  -ngl 0 -t 2 -c 16384 -np 1 --no-repack --cache-ram 0 --no-cache-prompt \
  --reasoning on --reasoning-format deepseek --reasoning-budget 768
for case in quarry spread; do
  python research/expanded/rule_prediction_study.py --case "$case" \
    --state "/private/rule-predictions-qwen3-$case" \
    --profile benchmarks/expanded/profiles/rule-prediction-qwen3-4b.json \
    --weights /path/to/qwen3-4b.gguf
done
```

Repeat with the Qwen3.5 GGUF, server alias `qwen35-4b`, and profile
`rule-prediction-qwen35-4b.json`. Use separate state directories.
Each call reserves up to 1,536 generated tokens and 540 seconds. The
runner reuses completed calls and probes when resumed. An interrupted
request keeps its dispatch record and unknown final usage.

## Qwen3 4B on Quarry

All three expressions compiled. Their results depended only on batch
size, even though two expressions used a conditional. Each conditional
returned the same value in both branches. The rule for unconditional
insertion doubled the batch at every interruption point. For an
interruption before commit, the first insert rolls back and the repeat
adds the rows once. Both representations gave the wrong prediction for
that hypothesis and eliminated the correct diagnosis after the probe.
The remaining rules predicted identical outcomes. The direct table left
one of those hypotheses unspecified. The selector could find no probe
guaranteed to eliminate a remaining explanation.

The rules scored 6/9 on the public inputs and 10/15 on the changed inputs.
The direct table scored 5/9, with two wrong predictions and two
unknowns. The rules made three wrong predictions on the public
inputs. They carried the same transaction error to the next batch
size. [Measurements](../expanded/results/rule-predictions-cpu.json)

## Original comparison across both checkpoints

| Arm | Prediction matches | Wrong predictions | Unknown predictions on specified outcomes | Correct diagnoses | Wrong diagnoses | No diagnosis |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Direct predictions, public inputs | 21/36 | 13 | 2 | 0/4 | 2 | 2 |
| Rules, public inputs | 10/36 | 7 | 19 | 0/4 | 1 | 3 |
| Rules, changed inputs | 17/60 | 12 | 31 | 0/4 | 1 | 3 |

The public arms used 3,474 generated tokens for direct predictions and
3,157 for rules. Prediction and decoding took 478 and 431 seconds,
respectively. Rule replay on changed inputs reused the four saved
completions. Observed process high-water RSS was 4.73 GiB for Qwen3 and
3.40 GiB for Qwen3.5.

Both models submitted three compilable Quarry rules. Qwen3.5 repeated
the mistaken prediction that an interruption before commit preserves
the first insert under unconditional reapplication. The selector chose
the receipt-dependent diagnosis after observing a single set of rows
on repeat. That test result is compatible with all three reference
hypotheses.

On Spread, Qwen3.5 submitted two arithmetic expressions that the
interpreter rejected and one that returned a boolean where a label was
required. Qwen3 had three syntax rejections. None of the original
Spread rule predictions reached the selector as concrete valid
outcomes. [Complete comparison data](../expanded/results/rule-predictions-cpu.json)

## Numerical interface diagnostic

The initial Qwen3 Spread run returned arithmetic expressions using
squares, two-argument rounding, and maximum. The interpreter rejected
all three. Some expressions also returned a number where the original
interface expected a label. This follow-up measures the effect of
allowing ordinary arithmetic and deriving the label from the numeric
variance.

The diagnostic first reruns the saved expressions through the numerical
interface. It then requests fresh numeric expressions on both checkpoints
with the same hypotheses, public inputs, seed, and resource cap. Each
new rule also runs on the same five withheld inputs. The numerical
interface supports literal squaring, bounded rounding precision, absolute
value, and two-argument minimum and maximum. It reports numeric
exceptions and invalid variance separately from parse errors.

This diagnostic was added after observing the Qwen3 Spread result. The
replay applies the new interpreter and numeric projection to the saved
formulas with zero model calls. The fresh runs also change the prompt.
On Qwen3, the replay compiled all three formulas and recovered six of nine
public predictions and twelve of fifteen changed-input predictions.
The public diagnosis was wrong. One changed input triggered overflow
when evaluating an explicit square.

```sh
python research/expanded/numeric_rule_diagnostic.py --check-controls
python research/expanded/numeric_rule_diagnostic.py \
  --previous /private/rule-predictions-qwen3-spread \
  --state /private/saved-numeric-qwen3
python research/expanded/numeric_rule_diagnostic.py \
  --state /private/fresh-numeric-qwen3 \
  --profile benchmarks/expanded/profiles/rule-prediction-qwen3-4b.json \
  --weights /path/to/qwen3-4b.gguf
```

Use the commit recorded in the main results to rerun the original
comparison. The numerical diagnostic has its own interpreter and runner
digests in its measurements.

### Numerical outcomes

| Checkpoint and input | Public matches | Changed-input matches | Public diagnosis | Changed-input diagnosis | New generated tokens |
| --- | ---: | ---: | --- | --- | ---: |
| Qwen3, saved expressions | 6/9 | 12/15 | Wrong | No diagnosis | 0 |
| Qwen3, fresh numeric expressions | 9/9 | 12/15 | Correct | Correct | 883 |
| Qwen3.5, saved expressions | 6/9 | 9/15 | No diagnosis | No diagnosis | 0 |
| Qwen3.5, fresh numeric expressions | 6/9 | 9/15 | No diagnosis | No diagnosis | 868 |

Fresh Qwen3 rules selected tests that independently distinguish
raw-moment cancellation on both input groups. The rule for the
raw-moment hypothesis used the square of the difference between the
readings where the mechanism requires the mean of their squares.
Its prediction was zero on the small-scale rounding ties and the
moderate offset case. The existing implementation measured 0.25
on both. A further test caused overflow in an explicit square.
The public score measures zero versus positive variance. A correct
diagnosis and perfect public label score leave room for numerical
errors in the generated expression.

Qwen3.5 produced a boolean equality expression for the rounding
hypothesis in both runs. The evaluator could score the other two
mechanisms, with one overflow on changed inputs. The boolean result
left the rounding hypothesis open, so the solver withheld a
diagnosis. Both checkpoints show where the expression interface
affected the result, and neither produced three reliable formulas on
the full numerical battery. [Numerical measurements](../expanded/results/rule-predictions-numeric.json)
