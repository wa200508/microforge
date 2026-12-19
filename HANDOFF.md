# Handoff: larger-model smoke benchmark runs

## Branch / setup
- Active branch: `larger-model-benchmarks` (based on `main`).
- Project set up with a local venv: `.venv/` (created with `python3 -m venv .venv && .venv/bin/pip install -e .`).
- Unit tests verified passing: `89 tests ... OK` (`.venv/bin/python -m unittest discover -s tests -v`).

## Model server (use this)
- Use the existing llama.cpp Docker Compose at `~/stacks/ollama/docker-compose.yaml` (service `llama-cpp`, image `ghcr.io/ggml-org/llama.cpp:server-cuda`).
- It serves an OpenAI-compatible API on `http://127.0.0.1:11434/v1` (host port 11434 -> container 8080).
- Models currently in `~/stacks/ollama/models/`:
  - `Mistral-7B-Instruct-v0.3-Q4_K_M` (7B Q4_K_M, loaded by default)
  - `gemma-4-E4B-it` (E4B)
- The compose is configured with `--models-max 1 --n-gpu-layers 99 --ctx-size 32768 --jinja`; llama.cpp will swap models on demand.

## What was run (same smoke tests/budget as prior CPU runs)
Prior CPU smoke runs (for comparison): `research/results/cpu-qwen15-baseline.json`, `cpu-qwen15-hybrid.json`, `cpu-qwen4-baseline.json`, `cpu-qwen4-hybrid.json` (model qwen2.5-coder:1.5b / qwen3:4b, attempts=1, context_chars=1200, output_tokens=512, seconds=120, check_seconds=30, seed=0).

Completed this session:
- `research/results/cpu-mistral7b-baseline.json` — Mistral-7B-Instruct-v0.3-Q4_K_M, strategy=baseline, smoke suite: **0/6 successes** (all `exhausted`).

Launched overnight (sequential, detached via `nohup`) by `/tmp/opencode/run_microforge_benchmarks.sh`:
1. `research/results/cpu-mistral7b-hybrid.json` (Mistral-7B, hybrid)
2. `research/results/cpu-gemma4e4b-baseline.json` (gemma-4-E4B-it, baseline)
3. `research/results/cpu-gemma4e4b-hybrid.json` (gemma-4-E4B-it, hybrid)

Same command shape for all:
```sh
.venv/bin/microbench benchmarks/smoke.json --evidence cpu \
  --api openai --endpoint http://127.0.0.1:11434/v1 \
  --model <MODEL> --strategy <baseline|hybrid> \
  --attempts 1 --context-chars 1200 --output-tokens 512 \
  --seconds 120 --check-seconds 30 --seed 0 --progress
```

## Where to check progress/results
- Master log: `/tmp/opencode/microforge-runs/master.log`
- Runner stdout/stderr: `/tmp/opencode/microforge-runs/runner.out`
- Per-run logs: `/tmp/opencode/microforge-runs/mistral7b-hybrid.log`, `/tmp/opencode/microforge-runs/gemma4e4b-baseline.log`, `/tmp/opencode/microforge-runs/gemma4e4b-hybrid.log`
- Result JSONs: `research/results/cpu-mistral7b-hybrid.json`, `research/results/cpu-gemma4e4b-baseline.json`, `research/results/cpu-gemma4e4b-hybrid.json`
- Check if still running: `ps -af | grep microbench` or look for `ALL DONE` in `master.log`.

## Follow-up completed 2026-12-19

Three detached batches finished (`ALL DONE`, all rc=0):
1. `cpu-mistral7b-baseline.private.json` — traced baseline: raw replies show
   prose/fences around otherwise valid JSON, causing the 0/6 parse failures.
2. `cpu-mistral7b-structured.json` / `cpu-mistral7b-constrained.json` —
   prompt-level contract still 0/6; backend JSON schema makes all 6 replies
   parse but fails on line targeting.
3. `cpu-mistral7b-constrained-a3.json` / `cpu-gemma4e4b-constrained-a3.json`
   — retries do not rescue Mistral (0/6, 16 calls) and constrained editing
   hurts gemma (1/6 versus 3/6 hybrid).

Full write-up: `research/larger-smoke-transfer.md`. Runner scripts and logs:
`/tmp/opencode/microforge-runs/followup/` (`master.log`, `retries-master.log`).
Nothing is running now; all processes were launched with `nohup setsid` and
are independent of this terminal.

## Opt-in reply parser (2026-12-19 13:50)

`--permissive-json` is now available on `microforge` and `microbench`.
Default remains strict; replay reports validate the recorded mode. Full suite:
97 tests OK. Four traced matrix runs with the flag are recorded as public
`research/results/cpu-*-permissive.json` files; the private traces are
gitignored. Mistral baseline and hybrid each go 0/6 -> 2/6 under the option,
gemma stays 2/6 baseline and 3/6 hybrid. Logs: `/tmp/opencode/permissive-runs/`.

## Notes / next steps
- Results are written into the working tree but **not committed**.
- If you want to test a truly larger model, add its GGUF to `~/stacks/ollama/models/` (mounted by the compose) and run the same command with `--model <id>`; confirm the model id via `curl http://127.0.0.1:11434/v1/models`.
- The smoke suite is `benchmarks/smoke.json` (6 cases). The larger engineering suite is `benchmarks/engineering/suite.json` (see `benchmarks/engineering/README.md`).
- Keep using the llama.cpp compose in `~/stacks/ollama/` as the serving backend (do not replace it).
