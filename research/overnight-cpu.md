# Overnight CPU campaign

This development experiment compares private and immediate peer sharing
with 8, 16, and 32 virtual workers on Lendline. Every arm reserves 64
turns at 512 tokens per turn. Round counts are 8, 4, and 2 respectively.
Changing the population at a fixed total number of turns also changes
how often each worker can revisit its findings. Compare sharing modes
within a population first. The 32-worker pair repeats at a second seed,
with arm order reversed. Both 4B checkpoints use the same settings and
independent judge. The run may end before all planned arms finish.

A separate repair panel tests Qwen3.5-4B with native reasoning enabled
and disabled. The delayed retry repair runs at 2,048 and 8,192 output
tokens. Checkpoint upgrade and Lease API each receive 8,192. Read stop
reason, parse stage, edit application, and independent acceptance
separately. Length alone establishes a completion boundary. A passing
longer reply that extends the capped reply under the same request and
seed establishes the stronger truncation diagnosis.

The two CPU checkpoints are pinned in the referenced benchmark profiles.
Only one server and one inference slot are active at a time. A larger
checkpoint is outside this CPU campaign. There are no GPU, energy, or
held-out results.

Run from a clean checkout with the pinned server and weights available.

```sh
PYTHONPATH=src python research/overnight_cpu.py \
  --state /path/to/private-run --server /path/to/llama-server \
  --weights-dir /path/to/weights --hours 7.5
```

The weights directory must contain `qwen35-4b.gguf` and `qwen3-4b.gguf`.
The runner verifies both hashes and freezes the revision, model profiles,
seed, and schedule in its run directory. It writes an atomic
`summary.json` after each completed arm. In-flight peer turns remain in
their SQLite journal. A time-window interruption keeps its returned and
unreturned attempts separate. The same command in the same frozen
checkout resumes unfinished work. Read status without inference with
`--summarize --state /path/to/private-run`.

Compare independent acceptance, gains over the deterministic citation
floor, number of reviewed topics, peer-linked changes, and actual tokens.
Registered workers, admitted notes, and independently accepted additions
measure different things. Keep missing and interrupted arms in the
schedule report.
