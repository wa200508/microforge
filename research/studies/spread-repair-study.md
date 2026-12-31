# Repairing Spread with measured counterexamples

The executable-rule study found a correct Spread diagnosis from a
formula that still gave incorrect variances. This study asks whether
measured counterexamples help a small model repair the implementation
itself. The original Spread judge scores the completed repair.
[Executable prediction study](rule-predictions.md)

## Comparison

Two authored starting implementations pass the existing public smoke
and regression checks and fail independent acceptance. One calculates
variance around a mean that has already been rounded to binary64.
The other scales very large inputs before centering and can lose their
small differences during that scaling. Each starting implementation
includes the same public task and a diagnostic note. The authored
reference passes all three judge phases.

| Arm | Information supplied to the reviewer |
| --- | --- |
| Source review | Starting module, task, note, and a passing public smoke result |
| Counterexample review | The same packet plus up to two measured failures from the starting module |

The counterexamples report input readings, numerical results or
exceptions, and values calculated using exact rational arithmetic
on the supplied binary64 inputs. The public probe panel and the
failure order are fixed before inference. The runner selects the
first two observed failures. Both arms return a complete `spread.py`
and `NOTE.md` in a constrained response.

Each pair uses the same model, seed, one-call budget, and acceptance
criteria. The model gets up to 2,048 generated tokens and 690 seconds.
The server allows up to 1,024 native reasoning tokens. The screening
criteria are the original smoke, independent acceptance, and regression
checks. Record success in each matched pair, artifact and syntax
failures, inference use, and verification time. The initial
implementations are authored diagnostic inputs. Their results are
recorded with the controls.

The independent judge runs the original scripts. A bridge sends only
the iterable inputs to a Python worker in a network-isolated workspace.
The worker returns a bounded JSON result or exception category. Judge
files stay outside the candidate's workspace. This preserves one-shot
iterable inputs during candidate evaluation.

## Run

The authored controls can run on a CPU without a model. The live
comparison uses Linux bubblewrap for candidate isolation.

```sh
python research/expanded/spread_repair_study.py --check-controls
python research/expanded/spread_repair_study.py --check-controls --isolate

llama-server -m /path/to/qwen3-4b.gguf --alias qwen3-4b --host 127.0.0.1 --port 18082 \
  -ngl 0 -t 2 -c 16384 -np 1 --no-repack --cache-ram 0 --no-cache-prompt \
  --reasoning on --reasoning-format deepseek --reasoning-budget 1024
for variant in rounded_center normalize_large; do
  python research/expanded/spread_repair_study.py --variant "$variant" \
    --state "/private/spread-repair-qwen3-$variant" \
    --profile benchmarks/expanded/profiles/spread-repair-qwen3-4b.json \
    --weights /path/to/qwen3-4b.gguf
done
```

Repeat with the Qwen3.5 weights, `qwen35-4b` alias, and
`spread-repair-qwen35-4b.json` profile in fresh directories.
The journal retains completed candidate responses and the chargeable
record of an interrupted call. The live run reuses completed inference
when its frozen inputs match the journal.

## Judge bridge recheck

While the first model call was running, I added preservation of
`Decimal`, `Fraction`, and `ValueError` subclasses to the judge bridge.
An authored control now verifies that those values and exceptions pass
the original checks in both direct and isolated modes. The frozen live
run uses its original bridge. Every saved candidate is also replayed
through the updated bridge and the four public numerical probes, with
zero additional inference calls. The recheck records any changed
verdict and findings from the larger public probe panel.

```sh
python research/expanded/spread_repair_study.py \
  --previous /private/spread-repair-qwen3-rounded_center
```

## First matched pair

Qwen3 4B failed smoke, acceptance, and regression on both revisions of
the rounded-center implementation. The source reviewer reverted to the
raw-moment formula. The counterexample reviewer switched to an online
update. Its variance accumulator multiplied the old deviation by
the raw reading. The second factor in that update needs the deviation
from the updated mean. The revision consequently failed an ordinary
input and both supplied counterexamples.

The source and counterexample revisions used 1,286 and 1,400 generated
tokens, respectively. The updated bridge reproduced both verdicts.
[Measurements](../expanded/results/spread-repair-cpu.json)

## Completed repair comparison

| Reviewer input | Passed all checks | Judged candidates | Invalid Python | Generated tokens |
| --- | ---: | ---: | ---: | ---: |
| Source and public smoke result | 0/4 | 2 | 2 | 4,884 |
| Source, public smoke result, and counterexamples | 0/4 | 3 | 1 | 5,951 |

The counterexample arm used about 22% more generated tokens. All
eight verdicts matched in the updated bridge recheck, and all five
executed candidates failed at least one of the four public numerical
probes. The two normalized-large Qwen3 revisions failed all four of
those probes.

Each of the three invalid Qwen3.5 Python outputs ended in a standalone
unmatched closing brace. A post-run diagnostic removed only that final
line and reran the tests. One candidate recovered smoke and regression.
All three failed independent acceptance. That leaves a behavioral defect
in each candidate after repairing the syntax. The live results retain
the original outputs and verdicts. [Complete measurements](../expanded/results/spread-repair-cpu.json)

## Plain source and offline library documentation

After the repair results above, a separate capability diagnostic uses
the rounded-center starting candidate and the same measured failures.
It accepts a complete Python module directly and copies its module
docstring into the requested `NOTE.md`. The binder accepts a single
outer Python code fence. Source syntax and the explanation are checked
before grading. The original judge and the wider public probe panel
check each candidate.

Both arms use the same prompt and counterexamples. One also receives
the existing offline Python statistics reference. Only that document
differs between the two fresh arms. The experiment runs once on each
4B checkpoint with the original seed, inference backend, and one-call
limits. Comparisons with the earlier JSON runs involve a separate
representation change and a saved set of attempts. This diagnostic was
designed after observing their failures.

```sh
python research/expanded/spread_knowledge_probe.py --check-controls
python research/expanded/spread_knowledge_probe.py \
  --state /private/spread-plain-qwen3 \
  --profile benchmarks/expanded/profiles/spread-repair-qwen3-4b.json \
  --weights /path/to/qwen3-4b.gguf
```

The first plain-source response began with a standalone `</think>`
line before the code fence. The frozen binder rejected it. The
updated binder removes one such leading line before parsing the
source. The recheck keeps the returned Python text and applies the
same extraction rule to every saved response. It uses no new model
calls and records both verdicts.

```sh
python research/expanded/spread_knowledge_probe.py --previous /private/spread-plain-qwen3
```

After marker removal, both Qwen3 replies produced complete artifacts
and failed all three checks. The reference arm used `math.fsum` for
the sum of squared readings and still subtracted the squared mean.
That preserves the unstable operation identified in the documentation.
The source and reference arms used 1,286 and 1,355 generated tokens.
[Plain-source measurements](../expanded/results/spread-knowledge-cpu.json)

Both Qwen3.5 modules reached the judge without a transport correction.
The reference arm finished within the cap and attempted an online
variance update. It divided every mean update by the full batch size,
so it failed even on ordinary inputs. Neither reference-equipped
reviewer used the population-variance routine described in the note.

| Plain-source arm | Passed all checks after recheck | Public probe panel passed | Generated tokens |
| --- | ---: | ---: | ---: |
| Counterexamples alone | 0/2 | 0/2 | 3,334 |
| Counterexamples plus offline reference | 0/2 | 0/2 | 2,683 |

The saved-response recheck removed the leading marker from both Qwen3
replies. All four candidates reached behavioral verification.
[Complete matched measurements](../expanded/results/spread-knowledge-cpu.json)

### Generation budget check

The Qwen3.5 source-only response reached the 2,048-token cap. A
separate diagnostic reruns each capped response once at 4,096
generated tokens and a 1,080-second deadline. The runner requires
the same prompt, starting state, judge, model profile, and seed.
The backend's native reasoning limit stays at 1,024 tokens. The
original capped verdict remains in the matched comparison.

```sh
python research/expanded/spread_knowledge_probe.py \
  --extend-from /private/spread-plain-qwen35 \
  --state /private/spread-extended-qwen35 \
  --profile benchmarks/expanded/profiles/spread-repair-qwen35-4b.json \
  --weights /path/to/qwen35-4b.gguf
```

The larger run continued the original response verbatim and reached
the 4,096-token cap. The parsed candidate failed smoke, acceptance,
regression, and all four public probes. The original and extended
calls took 270 and 545 seconds, respectively. This shows no repair
within the tested budgets for that prompt. The experiment covers two
4B checkpoints, one seed, and authored starting implementations from
one development fixture. [Measurements](../expanded/results/spread-knowledge-cpu.json)
