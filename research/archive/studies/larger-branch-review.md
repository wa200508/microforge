# What the larger-checkpoint branch changes on main

Reviewed the completed `larger-model-benchmarks` results at `45fffd9`
and the subsequent campaign plan at `ed268c3`. Its overnight queue
completed 310 entries, comprising 298 case trials and 12 two-arm
library-binding studies. These Gemma E4B and Mistral 7B runs used a
Tesla P100 through llama.cpp. Some earlier reports have `cpu` tags
despite GPU inference. Classify them using their documented backend
and hardware. [Overnight audit](https://github.com/wa200508/microforge/blob/45fffd92f11d4e3015cd5039e69ed00e7f74bbae/research/results/overnight-measurement-audit.json)

## Findings and changes on main

| Branch observation | Implication for small-model research |
| --- | --- |
| Mistral went from 0/6 to 2/6 on identical-reply JSON replay when the parser recovered edits wrapped in prose. Constrained decoding made all six replies parse in a separate arm that passed 0/6. | Measure envelope parsing, valid edit targets, and independently accepted behavior separately. Compare parser options on identical replies. [Smoke and parser studies](https://github.com/wa200508/microforge/blob/45fffd92f11d4e3015cd5039e69ed00e7f74bbae/research/larger-smoke-transfer.md) |
| In the original Gemma engineering panel, 15/16 calls reached the 2,048-token per-attempt limit and 12 returned empty final text. At the same 4,096-token task allowance, one full completion passed the queue repair. The API reply had an invalid block kind, and header-only replay exposed an exception-scope defect that failed acceptance. | Compare a full call with a split budget at the same total allowance and wall limit. Charge generation with empty final text and preserve the original live verdict alongside replay. [Original panel and diagnostic](https://github.com/wa200508/microforge/blob/45fffd92f11d4e3015cd5039e69ed00e7f74bbae/research/gemma-engineering-screen.md) |
| Gemma baseline passed the same 8/35 engineering task/seed pairs at 4,096 and 8,192. Those wins were on two of seven tasks. The cap stopped two replies at 4,096 and none at 8,192. Scaffold moved from 4/35 to 5/35. The two cap settings also changed the task deadline. | Set the per-call cap from completion evidence. Test added proposals or public-feedback rounds separately. The tested contrast leaves the shape of the response curve open. [Budget study](https://github.com/wa200508/microforge/blob/45fffd92f11d4e3015cd5039e69ed00e7f74bbae/research/token-budget-curves.md) |
| Gemma baseline passed 30/30 smoke trials across five seeds, with 8/35 per cap in engineering. Gemma's expression and typed binding arms each passed Spread 3/5 and Relay 5/5. Mistral passed 0/4 across those cases and encodings. | Use engineering acceptance to screen capability before adding coordination. Keep finite, supplied call catalogues as separate diagnostics with a deterministic search control. [Per-trial deployment records](https://github.com/wa200508/microforge/blob/45fffd92f11d4e3015cd5039e69ed00e7f74bbae/research/results/overnight-measurement-audit.json) |

These are cross-family development observations at different operating
points. The branch leaves model-size effects, CPU/GPU speedup with matched
conditions, and 30–32B-class parity open.

The later branch tip records the launch of a queue covering completion
caps, context, additional proposals and feedback, and agent populations.
Its proposal series fixes the per-call ceiling and adds calls. The
CPU pilot below instead divides a fixed total allowance. The two designs
answer different allocation questions. The launch contains no newly
published verdicts. [Daytime design](https://github.com/wa200508/microforge/blob/ed268c333e38fcaf88400cffdf320cb27db9482a/research/daytime-omnibus.md)

## Matched CPU allocation pilot

The [frozen plan](../../../benchmarks/expanded/profiles/small-model-allocation-cpu.json)
uses Qwen3.5 4B, the baseline editor, and seed 29 on `delayed-retry` and
`lease-api`. It compares one attempt with 4,096 tokens against two
attempts of up to 2,048 each at the same total token and 900-second task
limits. Native reasoning uses the same 1,536-token reasoning cap per
call. The retry arm can receive ordinary edit rejection or public test
feedback. The API assignment has no public verifier. Both arms use the
same strict parser and independent judges. This is an allocation and
retry-policy contrast on a single checkpoint and seed.

MicroBench uses separate journals for the two allocations. Record the
cap, generated tokens, final reply length, validity, and independent
verdict. The [swarm plan](../../studies/swarm-scaling.md) now calls for a well-budgeted
single-agent control before attributing effects to coordination.

```sh
llama-server -m /path/to/qwen35-4b.gguf --alias qwen35-4b --host 127.0.0.1 --port 18082 \
  -ngl 0 -t 2 -c 16384 -np 1 --no-repack --cache-ram 0 --no-cache-prompt \
  --reasoning on --reasoning-format deepseek --reasoning-budget 1536
python research/expanded/run_matrix.py freeze benchmarks/expanded/profiles/small-model-allocation-cpu.json \
  /private/small-model-allocation.lock.json --weights /path/to/qwen35-4b.gguf
python research/expanded/run_matrix.py run /private/small-model-allocation.lock.json \
  benchmarks/engineering/suite.json /private/small-model-allocation
```

Restart the final command with the same inputs to reuse completed cases.

### CPU results

| Allocation | Queue repair | Lease API | Generated tokens across both tasks | Inference calls |
| --- | --- | --- | ---: | ---: |
| One attempt up to 4,096 | Passed at 2,072 tokens | Failed acceptance at 1,885 tokens | 3,957 | 2 |
| Two attempts up to 2,048 each | Both capped, no candidate reached the judge | Failed acceptance at 1,885 tokens | 5,981 | 3 |

Both split-budget queue replies ended inside a JSON string. The first
was a byte prefix of the passing full-budget reply. The cap directly
prevented that proposal from reaching the judge, and the retry exhausted
the same-sized allocation. The API produced byte-identical final replies
under both settings. Because the edit applied and there was no public
verifier, the split arm had no feedback that would trigger another attempt.
Both API candidates passed regression and failed independent acceptance.
All four original outcomes reproduced from the archived replies with
zero fresh inference. [CPU records](../../expanded/results/small-model-allocation-cpu.json)

The API candidate tried to convert the supplied lease provider into a
list. An offline diagnostic changed only that conversion and pool
construction, reusing the provider supplied by the caller. The unchanged
exception handler then mishandled an acknowledgement `OSError`, the same
semantic failure the Gemma diagnostic exposed. The adjusted candidate
still failed acceptance. That suggests a useful public-feedback arm
based on which operation raised an exception. Its checks should come
from the public specification and keep the independent judge separate.

Use the full allocation as the direct control for the next comparison on
these tasks. This one-seed result identifies truncation on the queue and
a separate contract error on the API. A per-completion sweep at equal
deadlines and a separate proposal or repair-round sweep are needed to
estimate broader resource effects. No runtime default changed.
