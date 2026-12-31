# Live peer memory at 32 agents

This development experiment asks whether virtual agents improve a shared
architectural report by picking up one another's work. It uses the
existing Lendline source catalogue, public workloads, report contract,
and independent judge. All arms start from the same deterministic
report. The agents are responsible for 13 source citations. The public
workload supplies the other report fields.

## Comparison

Workers share one objective. Each starts with a source question from a
seeded schedule that covers the full catalogue at a population of 32.
The initial questions are leads. On later turns workers can stay with
their question or pick a new one. Each turn can publish one short
hypothesis or abstain, cite a note it used or disputed, choose a next
topic, and request invocation evidence from the existing public trace.
The next turn sees the worker's own preceding note and its requested
observation. Observed invocations and inferred responsibilities are
distinct. The notes remain hypotheses during the run.

| Mode | Peer access |
| --- | --- |
| Private | Each worker sees its own preceding note. |
| Immediate | The worker sees up to three distinct peer proposals for the current topic, including proposals from the current round. |
| Intermittent | Same retrieval and bound. Peer proposals become visible in the next round. |

Workers receive bounded excerpts for their current topic and identify
other proposed citations by stable note IDs. The scheduler dispatches
turns serially. SQLite retains the original responses, validated notes,
and inference accounting. Final selection admits a unique alternative
when it passes the existing public invocation gate. When two or more
alternatives pass, the deterministic report retains its initial choice
for that role. Every mode uses the same rule without voting or another
model call. Independent acceptance and regression run after selection.

The first matched live comparison uses 32 agents with two turns each,
192 generated tokens and 90 seconds reserved per turn, one inference
slot, and seed 29. Qwen3.5 4B runs in regular generation mode. The two
arms have the same reservations. Processed input and generated output
are measured separately because visibility changes prompts and responses.
Each arm begins on a fresh server. Reuse of prompt prefixes inside its
one inference slot is enabled and reported separately from logical
prompt size. This is a two-turn comprehension experiment with supplied
source candidates and one checkpoint. It measures peer interaction at
scale under this workload and budget. A population curve and transfer
to open-ended engineering tasks require further comparisons.

## Results

| Peer visibility | Correct source roles | Distinct proposals | Peer citations | Processed input tokens | Generated tokens | Inference and decoding |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Private | 11/13 | 21 | 0 | 29,185 | 4,565 | 1,063 s |
| Immediate | 12/13 | 15 | 51 | 43,222 | 4,748 | 1,421 s |
| Delayed, paired first round | 11/13 | 19 | 32 | 32,727 | 4,733 | 1,157 s |

All 32 workers in each arm completed both turns. Public verification and
regression passed in all three arms. None passed full independent
acceptance. The campaign used 160 unique live inference calls. The
delayed row includes its 32 shared first-round calls for comparison,
while the campaign total charges them once. The full campaign processed
96,891 input tokens and generated 11,741 tokens, including all failed
reports. The one-slot server peaked between 3.15 and 3.24 GiB RSS.
[CPU results and per-turn records](../expanded/results/swarm-peers-cpu.json)

The deterministic report started at 11 correct roles. The first worker
found the correct ordering citation before receiving peer notes. All
three reports kept that correction. Immediate sharing preserved the
correct extension registry. Both other reports replaced it with an
invoked handler accepted by the public selector and rejected by the
independent judge. Immediate sharing used 48% more processed input than
private memory and yielded fewer distinct proposals. Two immediate
workers corrected their own earlier choice while citing a peer. One of
those workers made the same correction in the private arm.

Across all three arms, the projection-writing proposals pointed to the
CLI caller. The catalogue included two accepted declarations in the
output module, and the public selector would have admitted either as a
unique alternative. No agent returned to that topic in the second
round. The common miss suggests testing whether agents can identify an
unresolved part of the report and commission a competing investigation.
The prefix scores in the result file track progress within the fixed
32-agent roster. Dedicated runs at multiple sizes are needed for a
population curve.

## Paired test of delayed visibility

The private and intermittent modes expose the same context in their
first round because neither delivers peer notes during that round. To
test the effect of opening access after independent exploration, branch
from the private first-round journal and run a fresh intermittent second
round. This comparison holds the original proposals and observations
fixed. The branch copies the 32 finalized attempts, their stored notes,
and the frozen public evidence. Its second-round attempts are fresh.
Resource reports give the full per-arm costs and identify the prefix
shared by the two arms so it is charged once across the campaign.

The delayed second round changed eight of 32 selections. Four changed
from incorrect to correct and four from correct to incorrect. The two
final reports had identical citations. Delayed access processed 24,484
tokens in the second round versus 20,942 with continued private access.
The delayed second round restarted the server and had a cold inference
slot. All 32 delayed workers cited a peer note. All eight changed
selections concerned intake or normalization. These paired observations
come from one task, one seed, one checkpoint, and one second-round
trajectory per arm.

The primary selector considers all published alternatives, including
earlier choices from workers who subsequently revise. An offline
diagnostic retained the latest note per worker and topic and used the
same public selector and independent judge. Every report kept the same
citations. This diagnostic was specified after the first two arms and
uses archived live proposals with zero new inference.

## Reproduce

Run the scripted visibility, dispatch, and resume checks without weights.

```sh
python research/expanded/swarm_peers.py --check-controls
python research/expanded/swarm_peer_branch.py --check-controls
```

For each live mode start a fresh local server with the pinned GGUF.

```sh
llama-server -m /path/to/qwen35-4b.gguf --alias qwen35-4b --host 127.0.0.1 --port 18082 \
  -ngl 0 -t 2 -c 4096 -np 1 --no-repack --cache-ram 0 --cache-prompt --reasoning off
python research/expanded/swarm_peers.py --mode immediate --population 32 --rounds 2 \
  --state /private/swarm-immediate-32 --weights /path/to/qwen35-4b.gguf \
  --profile benchmarks/expanded/profiles/swarm-peers-qwen35-4b.json
```

Repeat with `--mode private` and a separate state directory. Use
`--mode intermittent` for the visibility-timing arm and a separate
directory for each population, seed, or budget. To stage the paired
intermittent branch before running that arm, use the private journal.

```sh
python research/expanded/swarm_peer_branch.py /private/swarm-private-32 /private/swarm-delayed-32
```

Restarting a run
reconstructs its previous contexts from saved responses and retains any
interrupted inference attempt in the journal. The process must have
exclusive access to the state directory while it runs.
