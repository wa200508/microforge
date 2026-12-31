# Executable counterexample handoffs

A second agent earns its place by producing a reproducible counterexample
that helps the engineer ship a verified repair. This experiment compares
independent review with self-review on the same initial candidate. Both
use the same conventional shell tool, editable checkout, local model, and
independent judge. The task is a working code change.

## Comparison

1. A common engineer inspects the repository and implements an initial
   candidate. Charge this draft to both comparison arms.
2. The original engineer reviews its candidate in one arm. The other
   arm gives a separate reviewer the task and identical candidate, with
   a fresh context. It can inspect the code and run distinguishing tests.
3. Both reviewers work in private copies. The only admissible handoff is
   a Python assertion script that fails in a clean copy of the draft.
   The engineer sees its actual failure output. Review changes to the
   application do not enter the revision workspace.
4. The original engineer's conversation and candidate seed both revisions.
   Rerun the same admitted script on the revision. Independently judge the
   draft and both final candidates with the pre-existing acceptance and
   regression commands. The judge files are inaccessible to the model.

The shared draft reserves 8,192 generated tokens and 10 calls. Each arm
reserves 3,000 tokens and six calls for review and 6,400 tokens and nine
calls for revision. A completion can use the phase's entire remaining
allowance. Deadlines also match within each phase. The
journal stores prompt, uncached prompt, and generated token measurements
where the server returns them. The shell runs in a restricted Linux
workspace using bubblewrap. The candidate workspace and transcript of
each finished phase allow restarting the same trial.

In the initial Quarry transport pilot at revision `36125bf`, the draft
hit a 4,096-token ceiling partway through a file-writing tool call. The
backend returned an incomplete argument that it then rejected when
the harness carried it forward in chat history. The abort and returned
usage are retained as a transport failure. The next trial starts from the
same fixture with the corrected harness and larger completion allowance.
Malformed calls are now recorded privately and kept out of later requests.

Advance this approach if peer review rescues a failed draft and beats
self-review on two repositories without regression. A rescued repair
with a failing-then-passing probe is a mechanism signal. To establish
whether the probe caused the rescue, repeat the revision from the same
draft with the probe withheld. An admitted probe or successful public
smoke check alone carries no credit for an independently solved task.

## Repositories

| Case | Change | Provenance |
| --- | --- | --- |
| Quarry | Recover SQLite imports and receipt publication across interrupted stages | [Development manifest](../../benchmarks/expanded/quarry-recovery.json) |
| Relay | Implement the plugin lifecycle and integrate it with the existing CLI | [Development manifest](../../benchmarks/expanded/relay-plugins.json) |
| attrs | Repair recursive conversion of weak-reference proxies | [Upstream issue and change](https://github.com/python-attrs/attrs/pull/1678) |
| Click | Add invocation-scoped context settings alongside terminal color behavior | [Upstream issue and change](https://github.com/pallets/click/pull/3896) |

The two upstream cases use pinned package sources, tests, and documentation
with the project's license. They use dependency-free adaptations of the
maintainers' tests as independent judges. The stock source fails each
acceptance check and passes regression. The corresponding upstream reference
passes both. Only the starting snapshot and the ordinary regression smoke
test are visible to the model. The public upstream tasks are architecture
validation, with formal held-out evaluation reserved for an owner-controlled
suite. [Upstream notices](../transfer/NOTICE)

## Run

Use Linux with bubblewrap, Python 3.11 or later, and a local llama.cpp
endpoint providing OpenAI-style function calls. Use a single model and
slot for a run. For example, start a quantized checkpoint with native
tool calling and reasoning enabled.

```sh
llama-server -m /path/to/model.gguf --alias local-coder \
  --host 127.0.0.1 --port 18094 -ngl 0 -t 2 -c 16384 -np 1 \
  --no-repack --cache-ram 0 --jinja --reasoning on \
  --reasoning-format deepseek --reasoning-budget 512
```

Provide a profile with `model`, `weight_sha256`, `temperature`, and
`endpoint`, plus the exact checkpoint, quantization, and backend details.
Use the same seed and a fresh state directory for each checkpoint. Keep
these directories private because they contain code and model traces.

```sh
python research/transfer/stage.py /private/transfer --archives /private/archives
PYTHONPATH=src python research/expanded/counterexample_relay.py \
  --state /private/results --profile /private/model.json \
  --weights /path/to/model.gguf --seed 29 \
  /private/transfer/attrs/manifest.json /private/transfer/click/manifest.json
```

## Deterministic repository briefing

The first attrs draft consumed its ten calls on repository inspection,
generated 675 tokens, and changed no files. The existing section index
retrieved the relevant asdict declaration from the same snapshot without
inference. This motivated an exploratory comparison that gives the model
up to 6,000 characters of ranked source before its first tool call. The
same model, shell, task, seed, draft budgets, and independent judge apply.
Use `research/expanded/briefed_repair.py` with the same arguments as the
handoff runner and a separate state directory. Compare the briefed result
to the original draft, including all prompt processing and tool calls.

The first self-review probe printed failures and exited successfully, so
the gate withheld it. A separate diagnostic ran it against the upstream
fix. It printed failures there too, including a disagreement with the
specified conversion of proxied collection elements. The self revision
then used nine calls and again left the application unchanged. Its
public and regression checks passed and independent acceptance failed.

The fresh peer used its six review calls without producing a probe.
Without an admitted handoff, both revisions started with the same
request, seed, and completion cap. The backend returned different first
tool replies. Neither revision changed any repository files. Both passed
public smoke and regression, and both failed independent acceptance. The
fresh review used 1,554 processed input tokens versus 8,475 in the
history-retaining review. The eventual revision also consumed resources.
With the common draft charged to both arms, the totals were 16,757
processed input and 1,626 generated tokens for peer review, and 19,547
processed input and 3,281 generated tokens for self-review. Neither arm
produced an independently usable patch. [First live result](../expanded/results/counterexample-relay-attrs-cpu.json)

The briefing arm was moved ahead of the remaining tasks because the
unassisted drafts and revisions spent their tool calls on inspection.

The first briefing run retrieved the relevant implementation file before
the first call. The model spent all ten tool calls inspecting code and
again left the application unchanged. Public smoke and regression passed
and acceptance failed. Including the briefing, it processed 6,636 input
tokens versus 5,441 for the unassisted draft and generated 823 versus
675. This single trial showed earlier navigation to the right file with
no improvement in the independently judged result.
[Briefing result](../expanded/results/briefed-repair-attrs-cpu.json)

The capability comparison gave the 4B and 8B checkpoints the same
ordinary shell tools, 24 tool turns, 8,192 generated tokens, and 3,000
seconds per task. Run `briefed_repair.py --chars 0 --max-calls 24
--seconds 3000` on both upstream manifests with separate states.

Both models failed independent acceptance on attrs and Click. The 4B
Click trial ended when a request exceeded the server context. The 8B
attrs trial exhausted its generation allowance after writing two virtual
environment metadata files. The 8B Click trial stopped normally with the
source unchanged. The completed Click briefing trial also failed
acceptance after ten inspection calls. [CPU results](../expanded/results/upstream-shell-capability-cpu.json) · [External comparisons](architecture-research-survey.md)
