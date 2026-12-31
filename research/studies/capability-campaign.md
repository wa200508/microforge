# Capability before efficiency

The first campaign screens established local models with ordinary coding
tools. It also tests the existing invocation gate with fresh model proposals.
Tune resource use after identifying configurations that pass independent
checks. Preserve failed, interrupted, scripted, and deterministic outcomes
with their own evidence categories.

## Readiness screens and stopping points

These milestones govern which experiment to attempt next. They do not
establish a universal capability, population law or resource optimum.
Freeze each gate's task set and contrasts before inference; selecting a
different passing pair after a broad screen defines a new hypothesis.
Apply the [measurement standard](../measurement-policy.md) and the
[study register](../measurement-register.json) to resource ranges, uncertainty,
failure stages and independent transfer beyond a gate.

| Milestone | Evidence needed to advance |
| --- | --- |
| A. Individual competence | One permissive local configuration passes two predeclared distinct engineering assignments with clean regressions on two paired seeds. Use the initial screen to select a configuration, then freeze it for repetition. |
| B. Verified neural contribution | A fresh candidate passes a full independent judge where the deterministic control fails. For a partial contribution, record the exact verified facts gained and any lost. |
| C. Collaborative advantage | The swarm improves full-task outcomes over a live single model under the same evidence gate and aggregate budget, and repeats that advantage on a second repository. |
| D. Corrective intelligence | A recorded investigation distinguishes competing predictions and causes an initially wrong finding to be revised to a verified one. Include a control without the investigation. |
| E. Adaptive organization | A predeclared reassignment or restructuring improves independently judged completion or resource use over a fixed organization on the same task. |
| F. Generalization | Freeze the candidate system and reproduce improvements on independently selected or owner-held tasks. |
| G. Economic viability | Retain the measured correctness improvement while meeting a declared deployment memory and latency envelope. Meter energy where the hardware exposes it. |

The first-seed screen uses Lease v2 for API integration, the existing
Lendline expiry fault for executable debugging, and Lendline architecture
for the matched citation controls. The expiry task has previously been
used during development. These runs provide development evidence. The
screen ends after one scheduled outcome per arm. Repeat promising
configurations before generalization. Defer active collaboration and
population scaling until the capability screen yields a useful live
contribution. Preserve current organization infrastructure for subsequent
tests. Negative outcomes can narrow the hypotheses that justify further work.

## Permissive reference

Pi v1.10.0 provides repository reading, ordinary file edits, and shell
execution. The runner uses a disposable checkout within bubblewrap, a
fresh environment, and a private network namespace shared with the local
model server. Independent checks run in separate disposable workspaces
with the judge assets mounted after the agent exits. Pi's JSON event log
records tool use and backend usage. The model receives its normal Pi
system prompt, the public task, and a shared instruction to leave the work
in the repository. Its output uses conventional tools and natural-language
messages. The final candidate and trace stay in the private run directory.

The local CPU screen uses 16,384 context tokens, up to 4,096 tokens per
completion, and 900 seconds of interactive work per case. It includes
Qwen3 4B with native reasoning enabled and Qwen2.5-Coder 7B Instruct with
its ordinary instruct configuration. This is a capability screen of useful
configurations. An ablation that isolates reasoning mode would keep the
checkpoint and test budgets fixed and change only that setting.

The authored transport control checks that Pi sends all four tool
definitions, receives structured replies, writes a file, and runs a shell
check inside the same workspace isolation. The Lease v2 judge control
rejects the stock implementation and accepts the existing authored repair.
These controls establish apparatus behavior with no model inference.

```sh
python research/expanded/check_reference_tools.py --pi /path/to/pi/pi
```

Classify the first evidenced failure stage before attributing a cause. A
completed prose reply with no tool calls establishes that repository
inspection and editing did not occur. It leaves diagnosis of the model,
prompt and template interaction open. A valid tool action rejected by the
runtime belongs in the execution category. Judge a written candidate
independently, and use a matched trial with a supplied diagnosis to isolate
implementation when the autonomous trial has a plausible causal failure.

```sh
python research/expanded/permissive_reference.py --manifest benchmarks/engineering/suite.json \
  --case lease-api --state /private/coder7-lease \
  --profile benchmarks/expanded/profiles/pi-reference-qwen25-coder-7b.json \
  --pi /path/to/pi/pi --server /path/to/llama-server --weights /path/to/model.gguf
```

Use the Pi Linux archive from its pinned release. Its SHA-256 is
`9d3ab63c88f9974b74526b206592f50b2ef6e5858a5016d174a0234b28a6bd82`.
The profile pins the inference checkpoint and the runner records the
observed harness and server executable hashes. [Pi v1.10.0](https://github.com/earendil-works/pi/releases/tag/v1.10.0)

### First-seed CPU results

| Model | Assignment | Live tool calls | Generated tokens | Agent time | Independent acceptance | Regression |
| --- | --- | ---: | ---: | ---: | --- | --- |
| Qwen2.5-Coder 7B | Lease v2, prompt pilot | 0 | 352 | 135 s | Failed | Passed |
| Qwen2.5-Coder 7B | Lease v2, explicit workspace objective | 0 | 433 | 158 s | Failed | Passed |
| Qwen2.5-Coder 7B | Lendline expiry | 0 | 229 | 97 s | Failed | Passed |
| Qwen3 4B | Lease v2, explicit workspace objective | 2 | 1,965 | 408 s | Failed | Passed |
| Qwen3 4B | Lendline architecture | 7 | ≥3,198 | 904 s | Failed | Passed |

The 7B configuration stopped normally on each assignment without
invoking tools. The authored transport control wrote and checked a file
with the same harness. Native tool-call behavior for the 7B checkpoint
remains a prerequisite for assessing its repair capability through Pi.
The 4B model issued valid read and edit calls. Its Lease candidate used
an undocumented `acquire_lease` method and omitted the documented
`ack` and `retry` calls. The tool trace shows a source read and no read
of the supplied API manual. The recorded results separate interaction
and specification use from independent acceptance.

On Lendline, the 4B model read the brief and the package initializer,
wrote a malformed JSON report, and subsequently attempted to locate the
example inputs. Three guessed directories failed before a general
repository listing succeeded. The agent then hit the 900-second
interactive limit in a later completion. Public and independent checks
both rejected the saved report. The token count combines 2,586 tokens
reported by Pi for completed turns and a lower bound of 612 from the
backend log for the interrupted turn. Milestone A remains open.
[Reference screen data](../expanded/results/capability-screen-reference-cpu.json)

## Fresh invocation-gate comparison

The invocation gate and declared public workload are frozen at the code
used in the retrospective audit. The live comparison gives a single
reviewer and a three-specialist swarm a fresh generation budget of 4,096
tokens each. It enables native reasoning and allows up to 960 seconds
per arm. Both receive the same public evidence. Each proposal set is judged
as emitted and again after the same invocation gate. The report retains
the full original proposal costs and shared observation cost. The
deterministic report uses the same scaffold and independent judge. Pi
provides the more permissive whole-assignment comparison.
The fresh citation comparison includes Qwen3 4B and Qwen3 8B. The 8B arm
retests the checkpoint whose saved proposals passed the retrospective
audit.

```sh
llama-server -m /path/to/model.gguf --alias qwen3-4b --port 18082 \
  -ngl 0 -t 2 -c 16384 -np 1 --no-repack --cache-ram 0 --no-cache-prompt \
  --reasoning on --reasoning-format deepseek --reasoning-budget 768
python research/expanded/swarm_citations.py --mode live --state /private/fresh-invocation \
  --profile benchmarks/expanded/profiles/swarm-capability-qwen3-4b.json \
  --weights /path/to/model.gguf --output-tokens 4096 --seconds 960 --invocation-gate
```

Repeat with the `qwen3-8b` alias and matching profile for the larger
checkpoint. Use a separate state directory for each configuration.

### Fresh CPU results

| Proposal source | Raw roles correct | Gated roles correct | Gated independent acceptance | Calls | Input tokens | Generated tokens | Proposal time |
| --- | ---: | ---: | --- | ---: | ---: | ---: | ---: |
| Deterministic floor | 11/13 | — | Failed | 0 | 0 | 0 | Shared setup |
| Qwen3 4B single reviewer | 10/13 | 13/13 | Passed | 1 | 3,490 | 803 | 287 s |
| Qwen3 4B three specialists | 11/13 | 13/13 | Passed | 3 | 4,859 | 2,008 | 451 s |
| Qwen3 8B single reviewer | 8/13 | 12/13 | Failed | 1 | 3,490 | 862 | 432 s |
| Qwen3 8B three specialists with adjudication | 9/13 | 12/13 | Failed | 4 | 5,048 | 3,002 | 932 s |

All four live arms proposed the correct ordering and projection-write
references and displaced correct floor references. On the 4B runs, the
gate retained both corrections and every correct floor role.
On the 8B runs, the gate retained both corrections and admitted a wrong
replacement in each arm. The single reviewer cited the invoked
`catalog.new_item` handler as the event extension point. The extension
point is the handler registry `workflow.OPERATIONS`. The swarm cited
`cli.apply` for the batch boundary. This function owns the projection
publication path recorded by the trace. The batch boundary is
`workflow.apply_batch`. Every raw and gated report passed public and
regression checks. Independent acceptance detected the role errors.

Both 8B arms finished within the limits. Its adjudicator resolved the
`dispatch` disagreement in 124 seconds with 579 generated tokens.
The swarm's raw score stayed at 9/13 after adjudication. In both model
runs, logical and processed input totals matched with prompt caching
disabled. Shared setup took about two seconds and the fresh trace and
gate took about one second on each checkpoint. The table accounts for
original proposal costs. Observed llama.cpp process high-water RSS
was 4.73 GiB for 4B and 7.13 GiB for 8B.

The 4B configuration satisfies milestone B on this development fixture.
For each checkpoint, the gated swarm and single reviewer received the
same score. The swarm used more inference and time in both cases.
Milestone C remains open. Both checkpoints were evaluated on the same
fixture at base seed 29. The fresh 8B result differs from the earlier
successful review of archived 8B proposals. The old inference settings
and the new ones differ, so this comparison cannot isolate an effect
of additional reasoning or generation budget.
[Fresh gate measurements](../expanded/results/capability-screen-fresh-gate-cpu.json)

### Follow-up diagnostics on fixed proposals

Holding the fresh 4B proposals fixed, a gate that admitted any proposal
seen in the trace scored 11/13 for both arms. Requiring distinct execution
raised both to 12/13. Requiring a distinct invocation or effect path from
an invoked declaration raised both to 13/13. Both arms had cited the
`Envelope` class for normalization. Its class body ran during module
loading, so an execution-only rule admitted the citation. The invocation
rule retained `document`, which transforms the event data.
The two 8B arms each improved from 11/13 with distinct execution to 12/13
with the invocation rule. This test separates the trace signal from the
model's proposal quality by holding candidate selections fixed.
[Gate ablation](../expanded/results/capability-screen-gate-diagnostics.json)

To reproduce the diagnostic, pass the saved run directory to
`swarm_evidence_review.py --previous` and use a fresh `--state` directory.
For the single-reviewer arm, copy its saved report as `swarm.private.json`
alongside a copy of the inputs and floor reports in a separate directory.
Copy the recorded `invocation.private.json` to `trace.private.json` in the
new state directory to reuse the exact observations.

Two authored interventions tested the corrected claims on the stock
fixture. Changing the ordering key supplied by `policy.queue_order`
changed the request assigned to the only copy. Removing
`report.queue_view` left that assignment intact. Disabling
`output.write` suppressed projection publication while preserving the
import and its summary. Disabling `cli.show` suppressed the summary
and preserved publication. These controls test the observable effects
of the cited functions in the public scenario. Milestone D still needs
a model-driven investigation that uses new evidence to revise a wrong
claim. [Causal control results](../expanded/results/lendline-causal-control.json)

```sh
python research/expanded/lendline_causal_control.py
```
