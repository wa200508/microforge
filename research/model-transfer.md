# Model transfer and early results

MicroForge's early model choice is an empirical question. A 4B checkpoint
is a resource reference. An 8B checkpoint is a candidate for the normal
local workflow if it completes more useful work within the owner's
memory and latency budget.

## What the experiments established

| Approach | What worked | Where it broke down |
| --- | --- | --- |
| Verified deterministic operations | The generic mutation search repaired the delayed queue and passed its independent checks with zero model calls. | It needs a candidate generator that covers the operation and a verifier that distinguishes correct behavior. |
| Repository indexing and retrieval | MicroForge indexed repositories exceeding 100,000 lines and narrowed the source presented to the model. | In Lendline, both structural ranking and model selection missed two of 13 required citations, in different places. Retrieval alone did not reconstruct the architecture. |
| Constrained instructions and checked references | A compact selection produced an executable staffing plan. Constrained edits passed one of two localized repairs, compared with zero of two for unconstrained structured replies. | The other constrained edit selected the wrong line. Snapshot-scoped IDs made references resolvable while leaving the model responsible for choosing the right one. |
| Investigation and supervision | Role permissions, evidence transfer, fallback, and duplicate verification suppression operated as designed. | The analyst blamed a predicate the public failure never executed. Providing the correct rule in prose identified the right condition but did not produce a passing repair. Extra calls raised cost without an acceptance gain in this pilot. |

The queue, staffing, and causal experiments use development evidence from
one task and one checkpoint. They identify failure stages and explain why
specific interventions did or did not help in that setting. The overhead
and behavioral findings need a cross-model comparison before informing
default settings. [Organization experiments](adaptive-organization.md) · [Edit representation experiments](architecture-interventions.md)

Historical Qwen3.5 4B runs passed all nine engineering cases on two seeds
after repeated work on that suite. Those results remain useful regression
evidence for the toolchain. The larger development tasks and this matched
transfer panel probe different capabilities and settings. [Original engineering results](engineering-cycle/README.md)

## Matched transfer panel

The panel uses the existing Python translation, refactor, and documented
API integration tasks. Indexed repair uses the existing section retrieval
and localized editing tools. The selected fixtures have no public test
command, so both arms can retry rejected edits and their accepted edits go
to the independent judge. This comparison measures retrieval and editing as
a bundle. Task snapshots, independent judges, budgets, and sampling are
shared. All three repositories fit in the context budget. Earlier
large-repository experiments cover retrieval at scale. The study compares
Qwen3 4B with Phi-4-mini 3.8B across model families, and Qwen3 4B with
Qwen3 8B within a family. All three use Q4_K_M.
[Frozen plan](../benchmarks/expanded/profiles/engineering-transfer-cpu.json)

Judge outcomes come first. Record whether failures occurred before an edit
applied, in public verification, in independent acceptance, or during a
regression check. Compare logical and actually processed input tokens,
generated tokens, and latency with unsuccessful attempts included. A
one-seed, three-task panel is a development probe. Promote general
mechanisms after observing that they help across tasks and checkpoints.
The larger held-out protocol remains the basis for any comparative
performance claim. [Held-out protocol](evaluation-protocol.md)

## First matched CPU results

| Model | Workflow | Reached independent judging | Passed | Output tokens | Total seconds |
| --- | --- | ---: | ---: | ---: | ---: |
| Qwen3 4B | Baseline | 3/3 | 0/3 | 1,712 | 301 |
| Qwen3 4B | Indexed repair | 1/3 | 0/3 | 1,052 | 227 |
| Phi-4-mini 3.8B | Baseline | 0/3 | 0/3 | 2,058 | 307 |
| Phi-4-mini 3.8B | Indexed repair | 0/3 | 0/3 | 807 | 163 |
| Qwen3 8B | Baseline | 2/3 | 0/3 | 926 | 325 |
| Qwen3 8B | Indexed repair | 1/3 | 0/3 | 940 | 343 |

Eleven of the 18 runs stopped at edit validation. Indexed repair repeatedly
rejected its edit-block envelope across both model families. Baseline
rejections included missing anchors, a function name used as a filename,
and a leading slash where the editor required a repository-relative path.
The seven cases that reached independent acceptance all failed it. That
locates the failures in the workflow and leaves the underlying behavioral
causes of the rejected patches unresolved. Both kinds of failure matter
when selecting a model and a common edit interface.

Qwen3 8B completed the panel on this 8 GiB CPU environment. The server
process peaked at 5.42 GiB RSS. The two smaller checkpoints peaked at
3.03 and 2.97 GiB. In the baseline arm, Qwen3 8B generated fewer tokens
than either smaller checkpoint and finished in a similar amount of time.
The panel gives us a viable 8B deployment point. Acceptance was tied
across all arms, so model selection needs broader testing.

Calibration stopped a repacking-enabled 4B run after one response and an
in-flight request. The result file retains its returned usage and the
unmeasured request. All six comparison arms ran with repacking disabled.
The timing totals exclude startup and download. Peak RSS measures the
server process. The report includes case-level outcomes, checkpoint hashes,
and logical and processed token counts. [CPU transfer results](expanded/results/engineering-transfer-cpu.json)

## Reproduce

Start one local server per profile using its pinned GGUF. The quantized
Phi-4-mini model is based on Microsoft's MIT-licensed release. The Qwen3
checkpoints use Apache 2.0. The plan lists hashes and repository revisions
for the GGUFs. [Phi-4-mini](https://huggingface.co/microsoft/Phi-4-mini-instruct) · [Qwen3 4B](https://huggingface.co/Qwen/Qwen3-4B-GGUF) · [Qwen3 8B](https://huggingface.co/Qwen/Qwen3-8B-GGUF)

```sh
llama-server -m /path/to/model.gguf --alias qwen3-4b --port 18082 \
  -ngl 0 -t 2 -c 4096 -np 1 --reasoning off --cache-ram 0 --no-cache-prompt --no-repack

python research/expanded/run_matrix.py freeze \
  benchmarks/expanded/profiles/engineering-transfer-cpu.json /private/qwen3-4b.lock.json \
  --profile qwen3-4b --weights /path/to/model.gguf
python research/expanded/run_matrix.py run /private/qwen3-4b.lock.json \
  benchmarks/engineering/suite.json /private/qwen3-4b-results
```

Repeat with the `phi-4-mini` and `qwen3-8b` profile names, corresponding
server aliases, and fresh lock and result paths. Each model uses the same
runtime revision and development manifest. Completed cases are journaled
and reused when restarting an interrupted arm.
