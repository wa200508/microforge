# Larger-checkpoint smoke screen and edit-format probe

Development probe on `benchmarks/smoke.json` (6 cases) comparing two larger
local checkpoints with the existing Qwen references, followed by a targeted
probe of why one checkpoint could not produce a valid edit at all.

## Setup

Serving backend: the existing llama.cpp Compose in `~/stacks/ollama/`, OpenAI
compatible endpoint `http://127.0.0.1:11434/v1`, one model slot, 32K context,
all GPU layers. Budget follows the earlier CPU smoke runs: `attempts=1`,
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

The same intervention hurts gemma (1/6 versus 3/6 with hybrid), so a shared
edit schema is not a neutral default. It is useful here as a diagnostic that
separates formatting failures from targeting failures.

## Reproduce

```sh
.venv/bin/microbench benchmarks/smoke.json --evidence cpu --api openai \
  --endpoint http://127.0.0.1:11434/v1 --model Mistral-7B-Instruct-v0.3-Q4_K_M \
  --strategy baseline --attempts 1 --context-chars 1200 --output-tokens 512 \
  --seconds 120 --check-seconds 30 --seed 0 --progress --trace \
  > research/results/cpu-mistral7b-baseline.private.json
```

Replace `--strategy` with `structured-edit` or `constrained-edit` and
`--attempts` with `3` for the second probe. Traced replies contain private
model output and belong in a gitignored `*.private.json` path.

## Result files

`research/results/cpu-{qwen15,qwen4,mistral7b,gemma4e4b}-{baseline,hybrid}.json`,
`cpu-mistral7b-{structured,constrained,constrained-a3}.json`,
`cpu-gemma4e4b-constrained-a3.json`, and the gitignored
`cpu-mistral7b-baseline.private.json`.
