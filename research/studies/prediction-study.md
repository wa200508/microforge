# Predicting what a test can distinguish

The causal collaboration study found that both 4B checkpoints treated
the same Quarry probe as decisive even though both explanations
predicted its outcome. Qwen3.5 also retained a hypothesis that the
observations ruled out on Lendline. This study asks the model to commit
to a prediction for every hypothesis and probe before receiving any
observations. The runtime then selects useful tests and tracks which
hypotheses survive. [Causal collaboration study](causal-collaboration.md)

The panel uses Lendline's transaction boundary and Quarry's duplicate
import from the previous study. It also uses Spread, an existing
numerical stability fixture, to test the same procedure with
cancellation in population variance. The public packets contain
candidate explanations and test inputs. The Spread packet supplies the
observable behavior and numerical mechanisms as the diagnosis exercise.
It uses the existing implementation for every test.

## Comparison

| Arm | Procedure |
| --- | --- |
| One prediction table | One reviewer predicts each combination. The runtime selects probes and eliminates hypotheses whose predictions disagree with measured outcomes. |
| Model judgment | The same predictions and observations go to a second inference call for a diagnosis or abstention. |
| Independent agreement | A second virtual agent evaluates the hypotheses before seeing observations or the first table. The runtime uses entries both agents agree on and treats disagreements as unknown. |

The runtime chooses the probe that eliminates the largest number of
remaining hypotheses in the least favorable possible outcome, with a
limit of two probes. Unknown predictions remain possible. A single
remaining hypothesis needs a matching prediction to earn a provisional
diagnosis. The scorer uses explicit reference implications and the
independent answer after the decisions are recorded. It counts accurate
predictions, incorrect concrete predictions, declined predictions,
wrong diagnoses, abstentions, and correct diagnoses that only one
hypothesis can explain under the observed probes.

The two-call arms each have two opportunities for up to 1,024
generated tokens and 420 seconds per call. The server allows up to 512
native reasoning tokens per call. The test covers one seed on Qwen3 4B
and Qwen3.5 4B. A second agent needs to improve the number of correct
diagnoses supported by distinguishing evidence within comparable
resources. Record any increase in abstention and any incorrect claims
that agreement still admits. This is a development diagnosis panel.
The authored controls measure whether the apparatus can distinguish
the reference hypotheses and how it responds to incorrect shared
predictions and unknown outcomes.

## Run

```sh
python research/expanded/prediction_study.py --check-controls

llama-server -m /path/to/qwen3-4b.gguf --alias qwen3-4b --host 127.0.0.1 --port 18082 \
  -ngl 0 -t 2 -c 16384 -np 1 --no-repack --cache-ram 0 --no-cache-prompt \
  --reasoning on --reasoning-format deepseek --reasoning-budget 512
for case in lendline quarry spread; do
  python research/expanded/prediction_study.py --case "$case" \
    --state "/private/predictions-qwen3-$case" \
    --profile benchmarks/expanded/profiles/causal-qwen3-4b.json \
    --weights /path/to/qwen3-4b.gguf
done
```

Repeat with the Qwen3.5 GGUF, server alias `qwen35-4b`,
`benchmarks/expanded/profiles/causal-qwen35-4b.json`, and fresh state
directories. The runner retains completed calls and measurements and
marks an interrupted call as cancelled on resume. Its outstanding
token usage remains unknown when the backend supplied no final count.

## Qwen3 4B on Lendline

Each prediction table matched four of six reference entries. Agreement
preserved three correct entries and one incorrect entry, with two
entries left unknown. Both agents predicted that a late rejected
event would leave a durable receipt under the import-wide transaction
hypothesis. That hypothesis predicts rollback.

The predeclared probe produced rollback. The runtime applied the
agreed predictions and eliminated the correct hypothesis. The final
model judgment also selected the incorrect CLI-wide transaction.
The measured outcome is compatible with either transaction boundary.
The publication probe would distinguish them, and the runtime stopped
after the first probe because the predicted consequences gave it a
single candidate. [Measurements](../expanded/results/prediction-study-cpu.json)

## Coverage audit

After the first result, I checked how the stopping rule affected the
incorrect diagnosis. The coverage audit holds the saved prediction
tables fixed, measures every declared probe, and applies each observed
outcome. It runs zero new inference calls and leaves the live outcomes
as recorded.

On the first Lendline case, the publication test ruled out the only
remaining candidate. Both tables ended with every hypothesis ruled out.
The extra test exposed an inconsistency in the predictions. Correcting
the predictions would still be necessary to recover the right diagnosis.

```sh
python research/expanded/prediction_coverage_audit.py /private/predictions-qwen3-lendline
```

## Qwen3 4B panel

| Arm | Correct | Incorrect | No diagnosis | Generated tokens |
| --- | ---: | ---: | ---: | ---: |
| One prediction table | 0 | 2 | 1 | 1,780 |
| Model judgment | 0 | 1 | 2 | 3,363 |
| Independent agreement | 0 | 1 | 2 | 3,564 |

On Quarry, the independent investigator returned unknown for all
eight determinate consequences. Agreement declined to select a probe.
The single prediction table chose two probes and supported the wrong
diagnosis. The model that read those observations abstained.

On Spread, the first reviewer predicted positive variance for all
nine combinations of test and hypothesis. The investigator gave three
concrete zero predictions, two of which matched the reference
implications. No entries agreed. All three arms declined to diagnose
the mechanism. Running the full battery ruled out every hypothesis
under the first table. The agreed table left all hypotheses possible.
[Coverage audit results](../expanded/results/prediction-study-coverage.json)

## Complete CPU panel

| Arm | Correct and supported | Incorrect | No diagnosis | Logical input tokens | Generated tokens |
| --- | ---: | ---: | ---: | ---: | ---: |
| One prediction table | 1/6 | 3 | 2 | 2,349 | 3,613 |
| Model judgment | 0/6 | 2 | 4 | 5,257 | 6,780 |
| Independent agreement | 1/6 | 1 | 4 | 4,872 | 7,228 |

The totals charge each arm for the initial predictions it uses.
Inference and decoding took 730, 1,406, and 1,465 seconds by arm,
respectively. All model calls returned with a normal stop. The observed
llama.cpp process high-water RSS was 4.75 GiB for Qwen3 and 3.46 GiB for
Qwen3.5. [Complete measurements](../expanded/results/prediction-study-cpu.json)

Qwen3.5's first Lendline table gave five correct predictions and left
one unknown. The runtime observed rollback on the late event and
durable receipts after failed publication. Together the probes
distinguished the correct import-wide transaction. The first table
cost 584 generated tokens. Agreement also reached the supported
diagnosis at 1,168 tokens. The model judgment abstained after reading
the same first table and both observations.

Qwen3.5's first Quarry table used a pre-commit interruption to select
the receipt-dependent explanation. All three reference hypotheses
predict one set of rows after that test. Agreement withheld a
diagnosis. On Spread, neither checkpoint's first table identified a
probe that guaranteed eliminating a hypothesis. The experiment
yielded one supported diagnosis on Lendline and zero on both Quarry
and Spread.

Across 48 prediction cells, agreement reduced incorrect concrete
predictions from 19 to 3 and increased unknown entries on determinate
predictions from 4 to 33. It retained 12 exact matches, compared with 25
for the first table. The second agent prevented two wrong diagnoses
through abstention. It added no correct diagnoses in this panel.

The full-coverage audit turned all three wrong single-table diagnoses
into contradictions. On Qwen3.5 Spread, it also turned an abstention
into a wrong diagnosis. The first table predicted zero variance near
zero under the raw-moment explanation, so the measured positive
variance appeared to rule it out. Its unknown predictions for the
rounding explanation insulated that explanation from two contradictory
tests. Probe coverage exposes some prediction errors, while reasoning
from faulty predictions can still defeat even exhaustive testing on
this panel. [Coverage audit results](../expanded/results/prediction-study-coverage.json)

The prediction policy and reference implications were fixed before
inference. The full-coverage audit was added after the first outcome
and applied to all six saved runs. The results cover supplied
hypotheses, three development fixtures, and one seed per checkpoint.
