# Larger-checkpoint smoke screen and edit-format probe

Development probe on `benchmarks/smoke.json` (6 cases) comparing two larger
local checkpoints with the existing Qwen references, followed by a targeted
probe of why one checkpoint could not produce a valid edit at all.

## Setup

Serving backend: the existing llama.cpp Compose in `~/stacks/ollama/`, OpenAI
compatible endpoint `http://127.0.0.1:11434/v1`, one model slot, 32K context,
all GPU layers. Legacy `cpu-*` filenames and `cpu` evidence tags in this
larger-checkpoint series describe GPU-served inference according to this
setup; they must not be pooled as CPU latency measurements. Original reports
are retained. New GPU reports use `deployment`. Budget follows the earlier
CPU smoke runs: `attempts=1`,
`context_chars=1200`, `output_tokens=512`, `seconds=120`,
`check_seconds=30`, `seed=0`. Results are single-seed development evidence,
not a performance claim.

## Smoke screen

| Model | baseline | hybrid | Regressions |
| --- | ---: | ---: | ---: |
| qwen2.5-coder:1.5b | 1/6 | 1/6 | 1 in each arm |
| qwen3:4b | 4/6 | 4/6 | 0 |
| Mistral-7B-Instruct-v0.3-Q4_K_M | 0/6 | 0/6 | 0 |
| gemma-4-E4B-it | 2/6 | 3/6 | 0 |

Neither larger checkpoint beat the 4B Qwen reference on this suite. gemma's
hybrid arm added one success (`parse`) over baseline, recorded as `unchecked`
because the edit verifier did not run on it.

## Why Mistral scored zero

A traced baseline run (`cpu-mistral7b-baseline.private.json`, gitignored)
captures the raw replies. Every failure is `invalid_edit` with
`Expecting value: line 1 column 1 (char 0)`:

- Replies wrap a valid JSON array in prose and a fence, for example
  `Here is the JSON array ...\n\n```json\n[...]\n```\n\nThis change will ...`.
  `workspace.parse_json` strips a fence only when it encloses the *entire*
  reply, so `json.loads` reads the leading prose at character 0.
- Three cases (`cart`, `labels`, `tally`) emit whole-file Python explanations
  in ` ```python ` fences instead of an edit array; one of them ends with
  `finish_reason=length`.
- One reply uses triple-quoted strings inside the JSON, which is not valid JSON.

The failure is in response formatting, not in the proposed changes: several
replies contain the correct fix inside the fenced block.

## Edit-contract intervention

| Strategy | Mistral 7B | gemma 4B | Notes |
| --- | ---: | ---: | --- |
| `structured-edit` | 0/6 | — | Prompt-level JSON contract; all 6 still fail JSON parsing (`char 1`). |
| `constrained-edit`, 1 attempt | 0/6 | — | Backend `response_format` JSON schema: all 6 replies now parse. |
| `constrained-edit`, 3 attempts | 0/6 | 1/6 | 16 inference calls each; retries do not fix line targeting. |

Backend-constrained decoding removes the wrapper prose entirely. The failure
stage moves from response syntax to edit targeting: `Create requires line 1
and count 0`, `FILE must name a new file once: labels.py`, and `Replacement
must only touch visible lines`. In the one-attempt Mistral run, `clamp`
applied an edit and reached independent acceptance, which rejected it. Extra
attempts with rejection feedback did not convert any additional case.

The constrained configuration scored 1/6 versus hybrid's 3/6 for gemma in
this screen. These workflow settings produced different outcomes; the
comparison does not establish a universal effect of schema constraints.
It helps distinguish formatting failures from targeting failures here.

## Reply-parser probe

Because the traced Mistral replies contain valid JSON inside prose, a
separate probe tested whether a more permissive parser recovers edits that
the committed run discarded. The probe used an isolated copy of `src`, not
the working tree: `workspace.parse_json` was extended to try every fenced
block and then the first balanced JSON array or object before falling back
to parsing the whole reply. The captured replies were replayed through
`microbench --evidence replay`, so both parsers saw byte-identical model
output and no further inference was used.

| Trace | Committed parser | Permissive parser |
| --- | ---: | ---: |
| Mistral 7B baseline (captured 09:09) | 0/6 | 2/6 |
| gemma 4B baseline (fresh trace, 13:30) | 2/6 | 2/6 |

Mistral's `clamp` and `labels` edits pass both acceptance and regression
under the permissive parser. The remaining cases are unrelated to fencing:
`cart`, `event`, and `tally` contain no edit array at all, and `parse` uses
invalid JSON escapes inside its array. The gemma control shows no regression
from the change on replies that already parsed.

This is a single-seed, six-case diagnostic of the harness boundary. It does
not justify changing the default parser silently: prior scores would stop
being comparable. A versioned opt-in mode would preserve both arms.

## Opt-in parser mode and matrix

The probe was implemented as a versioned option rather than a default change.
`--permissive-json` is available on both `microforge` and `microbench`; strict
parsing remains the default. Replay reports record the mode and refuse to
replay a trace under the other one, so both arms stay reproducible. Eight new
unit tests cover fenced prose, multiple fences, unbalanced candidates, and
the unchanged strict path; the full suite passes 97 tests.

The smoke matrix was re-run live with `--permissive-json` and traced. Each
trace was then replayed under both modes to isolate the parser from sampling:

| Model / strategy | Strict replay | Permissive replay | Live permissive |
| --- | ---: | ---: | ---: |
| Mistral 7B baseline | 0/6 | 2/6 | 2/6 |
| Mistral 7B hybrid | 0/6 | 2/6 | 2/6 |
| gemma 4B baseline | 2/6 | 2/6 | 2/6 |
| gemma 4B hybrid | 3/6 | 3/6 | 3/6 |

The two recovered Mistral cases (`clamp`, `labels`) are the ones whose replies
contain a valid edit array inside prose. The other four fail for reasons the
parser cannot fix: three contain no edit array and one uses invalid JSON
escapes. Permissive parsing makes Mistral comparable to its own intentions
but still leaves it below the 4B Qwen reference at 4/6 in this comparison.
No gemma outcome changed in the paired replay. That observation and the
functional checks support retaining an opt-in mode; they do not establish
general neutrality or safety across replies and tasks.

## Multi-seed observations

The permissive matrix was repeated on seeds 1 and 2 with the same budget and
traced replies. These are three measured repetitions of the same six cases:

| Model / strategy | seed 0 | seed 1 | seed 2 |
| --- | ---: | ---: | ---: |
| Mistral 7B baseline | 2/6 | 2/6 | 1/6 |
| Mistral 7B hybrid | 2/6 | 2/6 | 2/6 |
| gemma 4B baseline | 2/6 | 2/6 | 2/6 |
| gemma 4B hybrid | 3/6 | 3/6 | 3/6 |

Mistral hybrid recovers the same two cases on every seed. Baseline recovers
`clamp` on seeds 0 and 1 but not 2, so the recovered set is not fully stable
at this sample size. gemma is identical across all three seeds, reinforcing
that none of these observed gemma verdicts changed under the parser option.
This does not establish equivalence on other replies or repositories. These
are development probes on six cases, not a general performance estimate.

Each trace was also replayed under strict parsing, giving a fully paired
control across all twelve runs:

| Model / strategy | Strict (seeds 0/1/2) | Permissive (seeds 0/1/2) |
| --- | --- | --- |
| Mistral 7B baseline | 0 / 0 / 0 | 2 / 2 / 1 |
| Mistral 7B hybrid | 0 / 0 / 0 | 2 / 2 / 2 |
| gemma 4B baseline | 2 / 2 / 2 | 2 / 2 / 2 |
| gemma 4B hybrid | 3 / 3 / 3 | 3 / 3 / 3 |

The parser effect is consistent in direction for Mistral and absent for
gemma under identical replies, which is the strongest evidence in this probe
that the change recovers lost edits rather than changing model behavior.

## Opt-in block parser and live follow-up

`--permissive-blocks` now covers scaffold-based strategies on both CLIs.
It recovers complete `FILE` and `PYTHON` block sequences surrounded by prose
or code fences, including separate fences around multiple blocks, and
tolerates `<<<END>>>>`. It keeps every block and rejects incomplete blocks,
unknown block markers and ambiguous text between blocks. Existing path,
whole-file visibility, declaration, duplicate-target and syntax checks remain
in force. It does not infer targets from ordinary Python code fences or
repair arbitrary malformed headers. Strict parsing remains the default.

The full offline suite passes 109 tests, including 12 new tests covering
recovery, malformed replies, validation, the agent, both CLIs, journals,
bundles and replay. Benchmark reports now record both `permissive_json` and
`permissive_blocks`; the JSON setting was previously recorded in journal
configuration but accidentally omitted from reports. Replay and resume reject
different parser settings. Reports missing these fields imply strict parsing;
older permissive traces need their known original settings supplied in a
separate, explicitly relabeled copy for controlled parser comparisons.

Four live smoke runs used seed 0, temperature 0.2, the original one-attempt
budget above, both permissive flags, and the existing llama.cpp backend on
the Tesla P100. The competing collision simulation was stopped gracefully for
the entire matrix. Each trace was replayed under both block-parser settings
while keeping permissive JSON enabled and all replies byte-identical.

| Model / strategy | Strict-block replay | Permissive-block replay | Live permissive blocks |
| --- | ---: | ---: | ---: |
| Mistral 7B scaffold | 0/6 | 1/6 | 1/6 |
| Mistral 7B adaptive | 0/6 | 1/6 | 1/6 |
| Mistral 7B indexed-repair | 0/6 | 1/6 | 1/6 |
| gemma E4B scaffold | 4/6 | 4/6 | 4/6 |

Mistral recovers `labels` in every arm. Other replies still contain invalid
headers, lack explicit edit blocks, or propose implementations rejected by
independent judging. gemma's four passing cases remain unchanged in replay.
Each Mistral arm also produced one candidate that failed regression checks;
gemma produced none. These are single-seed, six-case development probes;
they support envelope recovery as an option,
not a general model-performance claim or a change to the default parser.

Public reports are `results/deployment-{mistral7b,gemma4e4b}-*-blocks.json`.
They use deployment evidence because inference ran on the GPU. The
[paired replay record](../../results/permissive-blocks-paired-replay.json) contains
case outcomes and hashes of the original private traces and replies. The
[environment record](../../results/permissive-blocks-environment.json) pins the
source base, runtime fingerprint, model hashes, backend version, image,
hardware and settings. Raw replies and patches remain in gitignored private
reports. The controls deliberately relabel copies of the parser-mode
metadata; the original live traces remain unchanged.

The pause, benchmark matrix and resume ran autonomously through
`/tmp/microforge-permissive-blocks-20261219/runner.py`, with a cleanup handler
and an independent 25-minute recovery watchdog. The solver exited cleanly
after writing its graceful-stop snapshot. The existing supervisor resumed
from validated `checkpoints/collision.0025` at simulation time
`46165.971750743527`, and both runner and watchdog verified restart. The
supervisor uses periodic checkpoints rather than the special stop snapshot,
so the interval after the last checkpoint is recomputed. The pause marker
was removed, the original Mistral model was restored, and no simulation
configuration was changed.

## Reproduce

```sh
.venv/bin/microbench benchmarks/smoke.json --evidence cpu --api openai \
  --endpoint http://127.0.0.1:11434/v1 --model Mistral-7B-Instruct-v0.3-Q4_K_M \
  --strategy baseline --attempts 1 --context-chars 1200 --output-tokens 512 \
  --seconds 120 --check-seconds 30 --seed 0 --progress --trace \
  > research/results/cpu-mistral7b-baseline.private.json
```

Replace `--strategy` with `structured-edit` or `constrained-edit` and
`--attempts` with `3` for the second probe. Add `--permissive-json` to enable
recovered parsing. Traced replies contain private model output and belong in
a gitignored `*.private.json` path; publish a public result by removing the
`replay`, `patch`, `public_failures`, and `judge_logs` case fields.

For the block follow-up, use `--evidence deployment --strategy scaffold
--permissive-json --permissive-blocks --trace` with the same budgets and seed;
substitute `adaptive` or `indexed-repair` for the other Mistral arms. Use
`--evidence replay` with the saved report and matching flags to check
reproducibility without inference. A strict-block intervention must use an
explicitly relabeled copy of the trace metadata rather than the original.

## Result files

`research/results/cpu-{qwen15,qwen4,mistral7b,gemma4e4b}-{baseline,hybrid}.json`,
`cpu-mistral7b-{structured,constrained,constrained-a3}.json`,
`cpu-gemma4e4b-constrained-a3.json`, and the gitignored
`cpu-mistral7b-baseline.private.json`.
