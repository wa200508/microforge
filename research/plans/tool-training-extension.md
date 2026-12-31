# Tool training and challenge evaluation extension

Status: research design, 2026-12-28. No training or new inference batch has
been launched by this extension. The existing final campaign retains its
frozen queue, simulation recovery, and completion notification.

The [December 30 research program](tool-model-program.md) now controls
the next experiments, dependency gates, broader tool inventory, and resource
allocations. Its schedule supersedes the preliminary numbered sequence
below; do not launch both grids. In particular, the strict 8B deployment
track treats 9B checkpoints as external controls.

The objective is still a useful system built around a model of at most 12B
parameters that approaches a strong, tool-equipped 30–32B reference. This
extension tests whether learning an interface makes a small model more
capable, which interfaces are worth learning, and whether the resulting
checkpoint transfers beyond MicroForge. It complements the
[workflow survey](../studies/architecture-research-survey.md) and
[structural compression review](../studies/model-structure-and-compression.md).
Adapting a small model can advance the objective without compressing a
larger model's tensors. LoRA itself does not reduce the base model's size.

## What the current evidence leaves open

Our comparisons have mainly changed prompts, context, edit formats, and
agent organization around fixed weights. An unsuccessful unfamiliar
interface is therefore not a clean test of that interface after training.
Conversely, familiarity is not the only property that matters: access to
the right evidence, edit authority, recovery behavior, and verification can
change what a system can accomplish. Existing interfaces in
[retrieval.py](../../src/microforge/retrieval.py),
[range_edits.py](../../src/microforge/range_edits.py), and
[structured_edits.py](../../src/microforge/structured_edits.py) are components
to investigate, not already validated training environments.

Three precedents motivate a controlled test. Toolformer trains decisions
about calling APIs and incorporating their results; its result is not a
repository-repair demonstration. SWE-agent varies the agent's interface,
showing that interface design can matter with fixed weights. SWEAGILE
investigates software-agent post-training and bounded reasoning history.
Together they motivate testing both the interface and adaptation, rather
than assuming either one explains our failures.
[Toolformer](https://arxiv.org/abs/2302.04761) ·
[SWE-agent, interface ablations](https://arxiv.org/html/2405.15793#S5.SS1) ·
[SWEAGILE](https://arxiv.org/html/2604.11716)

Do not interpret “untrained on our tools” as “incapable of using new tools.”
Instruction models may already generalize from schemas and demonstrations;
their prior tool exposure is often incompletely documented. Measure
additional adaptation relative to the exact starting checkpoint. A frozen
instruct checkpoint is not an untrained model.

## Separate information, actions, and learned familiarity

Start with three tool sets. Each gets versioned definitions, explicit
failure responses, bounded results, and access to the same public tests.

| Tool set | Input tools and observations | Output tools and actions | Question |
| --- | --- | --- | --- |
| A: ordinary coding tools | File listing, text search, file reads, shell output | Ordinary file edits and shell commands | Does a familiar general interface remain the strongest practical baseline? |
| B: typed repository tools | Bounded search and line reads with paths, spans, and snapshot identifiers | Exact span edits, file creation, public test execution | Does a small explicit action vocabulary improve reliable execution after adaptation? |
| C: structural repository tools | Symbol catalogue, symbol/source lookup, scoped diagnostics | Snapshot-bound symbol or span edits with syntax feedback | Does structure reduce navigation and editing work enough to justify learning it? |

These are **workflow bundles**. A shell and a restricted symbol editor do
not have identical affordances. Record language coverage, unsupported
actions, fallback access, and information each tool exposes. If a tool
performs semantic synthesis or directly solves a task, classify that as
additional algorithmic assistance and run the same apparatus without fresh
model inference. Do not silently credit a deterministic solution to the
model. Preserve an ordinary-tool fallback as a separately declared arm.

Before comparing bundles, isolate representation in B using a 2 × 2
experiment: text versus JSON observations, crossed with textual versus
JSON serialization of the **same exact edit operations**. Both edit
serializations compile to the same snapshot/path/span/text operations;
neither gets implicit localization or repair. Both observation forms expose
the same source, order, identifiers, omissions, and truncation boundary.
Round-trip controls establish equality of evidence and actions. This is
not a unified-diff-versus-symbol comparison. Report token lengths rather
than padding away a representation's real token cost.

Test output constraints separately: schema-constrained decoding can improve
syntax without improving the proposed edit. In the main adaptation
comparison, hold constraint policy fixed across training arms; a secondary
constrained/unconstrained contrast retains both protocol validity and task
acceptance outcomes. The native chat template and tool-call parser are
part of the interface, not incidental formatting.
[Transformers tool-use conventions](https://huggingface.co/docs/transformers/main/en/chat_extras)

## Training and transfer matrix

Use one starting checkpoint and one frozen inference policy for the first
matrix. Every row is evaluated on **all three** tool sets, not only the one
it trained on.

| Adaptation row | New weight training | Evaluate with A / B / C |
| --- | --- | --- |
| Frozen checkpoint | None; definitions and concise manual only | All three |
| Prompt adaptation | None; equal-count, disjoint worked demonstrations | All three |
| Generic coding SFT | Coding trajectories using a neutral interface outside A/B/C | All three |
| SFT-A | Tool-use trajectories in A | All three |
| SFT-B | Corresponding task distribution in B | All three |
| SFT-C | Corresponding task distribution in C | All three |
| Mixed SFT | Balanced A/B/C trajectory mixture | All three |

The neutral-interface row is an active control for additional coding
training, not a guarantee of zero overlap with the tested tools. Define it
before collecting data; audit its operation overlap. Use the same training
tasks, teacher policy, acceptance criteria, adapter settings, and data
quality filters for the trained rows. Keep manuals present in every arm.
Budget the demonstration tokens as input, and report their preparation cost.

The matched diagonal gain over generic SFT estimates the benefit of the
specific training treatment. Off-diagonal outcomes show its transfer or
cost. Compare the same trained model's gain over generic SFT on its own
tool set with that gain on another set to inspect specificity. This
interaction remains conditional on the chosen starting model and tools;
it does not recover unknown pretraining exposure.

Add a frozen transfer panel with renamed tools, reordered schemas, unseen
repositories, new API combinations, and recoverable tool failures. Renaming
alone tests robustness to names, not new semantics. Include tasks requiring
no tool call and tasks where plausible-looking tool output is insufficient
to justify an edit. Count unnecessary calls, ignored errors, stale-target
edits, successful recovery, and independent acceptance. A higher valid-call
rate without better accepted repairs is a protocol gain only.

## Data and training procedure

Collect executable episodes, not just final patches. Each record needs:

- Dataset/split identifier; repository, starting revision, task provenance,
  license, and overlap-group identifier; teacher/checkpoint revision and seed.
- Tool-set version and schema hash; native messages with assistant
  `tool_calls`, linked tool results, snapshot identifiers, errors, and final
  artifact. Store the teacher's visible actions and outputs; private
  chain-of-thought is not a training-data requirement.
- Public feedback visible during the episode, separately stored independent
  verdict, execution costs, and whether the trace is fresh, scripted, or
  replayed. Independent answers and hidden tests never enter model context.

Train on assistant actions and final responses; mask user and environment
text. Inspect token-level loss masks and the actual rendered template,
including tool calls and turn endings. TRL's SFT interface accepts messages
containing calls/results and a `tools` column; assistant-only masking still
requires verification with the selected template. Truncation must not leave
orphaned calls, remove the decisive action, or expose a hidden verdict.
[TRL tool-calling SFT and masking](https://huggingface.co/docs/trl/main/en/sft_trainer)

Build the corpus from license-cleared, separate training tasks. Obtain
accepted teacher trajectories under the target tool set, including genuine
error recovery and no-call examples. A successful trajectory can contain
earlier mistakes; do not turn an unsuccessful final trace into a positive
demonstration. Archived MicroForge failures can supply diagnostic cases,
not automatic gold actions. If public traces are added, audit provenance,
redistribution terms, teacher permission, and benchmark overlap first.

Split by repository and underlying task family before collecting examples.
Deduplicate issues, patches, near duplicates, and generated variants across
training, calibration, development, transfer, and final evaluation. Hold
teacher generation and selection away from final tasks. Record remaining
unknown contamination in the starting model or external training corpus.
Public challenge results are useful external checks, not proof of unseen
generalization. Keep owner-held tasks for the final project claim.

Begin with supervised adapters. Compare training doses of **0, 0.5M, 2M,
and 8M loss-bearing assistant tokens** on a fixed, versioned task pool.
Track unique episodes, repetitions, full processed tokens, optimizer steps,
wall time, peak memory, and teacher-generation cost. Token matching does
not simultaneously match FLOPs or episode count when interfaces differ;
report those differences, plus a separate matched-episode sensitivity
analysis. Use deterministic shuffles and nested exposure schedules per
training seed. Freeze learning rate, rank, target modules, and stopping
policy before the dose comparison.

LoRA freezes original weights and learns small updates; QLoRA additionally
uses a quantized training base. These make an adapter pilot plausible, but
do not prove feasibility on our Pascal P100 or make an inference GGUF a
training checkpoint. Profile the selected architecture, precision, kernels,
sequence length, and optimizer on the actual hardware before allocating a
batch. Do not assume BF16 or a modern fused training kernel works here.
[PEFT LoRA](https://huggingface.co/docs/peft/main/en/conceptual_guides/lora) ·
[QLoRA](https://arxiv.org/abs/2305.14314)

Only consider execution-reward training after supervised adaptation gives
useful repairs and reward controls pass. Keep final evaluation judges out
of rollout feedback. Compare any later SFT-plus-RL treatment against an
equal-resource SFT continuation. A syntactically valid call or a public
test pass alone is not sufficient reward evidence for a correct repair.

## Challenges from the OxCoder-9B page

The requested page is **OrionLLM/OxCoder-9B**, inspected at revision
`07ba04e2149bace1b43c66448471a70378a7a708`. Its metadata identifies
Qwen3.5-9B as its parent, and its narrative describes agent-trajectory
distillation. This is a candidate positive control for the extension, not
evidence that our training recipe already works. The card reports five-run
averages and acknowledges differences between some comparison settings.
It does not isolate the effect of tool-specific training.
[Pinned model card](https://huggingface.co/OrionLLM/OxCoder-9B/blob/07ba04e2149bace1b43c66448471a70378a7a708/README.md)

The following nine suites preserve the card's challenge coverage. Rows with
two modes require separate scores; do not average them into an omnibus
“model intelligence” number. Priority is our proposed execution order.

| Challenge on the card | Role in this extension | Protocol and feasibility requirement |
| --- | --- | --- |
| SWE-bench Verified | Core: real issue repair and regression | Pin task revision, solver harness, and clean independent patch grading. [Official harness](https://www.swebench.com/SWE-bench/) |
| SWE-bench Pro | Core: harder software engineering transfer | State public/private and exact version. Current upstream distinguishes V1/V2; an unversioned score is ambiguous. [Official release](https://github.com/scaleapi/SWE-bench_Pro-os) |
| Terminal-Bench 2.1, Terminus-2 and Claude Code | Core: terminal execution and harness transfer | Preserve two harness rows. Pin Harbor/task images and resources; a 2.0 result is not a 2.1 reproduction. [Official 2.1 repository](https://github.com/harbor-framework/terminal-bench-2-1) |
| NL2Repo | Next: repository construction rather than repair | Use the original NL2RepoBench runner and report native grading plus fully solved repositories. Audit that generated work cannot access reference implementations. [Original benchmark](https://github.com/multimodal-art-projection/NL2RepoBench) |
| MCP-Atlas | Next: compositional use of unfamiliar tools | Pin server/tool inventory, judge, and task coverage. Missing credentials make a subset, not a full score. [Official harness](https://github.com/scaleapi/mcp-atlas) |
| GPQA Diamond | Regression: scientific reasoning | Pin Diamond selection and answer protocol. Respect gated-data terms; keep questions and answers out of public artifacts. [Dataset and terms](https://huggingface.co/datasets/Idavidrein/gpqa) |
| HLE, without and with tools | Later: reasoning retention and tool benefit | Record two modes, modalities, judge, and exact tools. Text-only selection must be labeled. [Official evaluation](https://github.com/centerforaisafety/hle) |
| BrowseComp | Later: browsing transfer | Requires an actual browsing agent, documented search access, and reference grading; live-web variation must be recorded. [Reference implementation](https://github.com/openai/simple-evals) |
| ClawEval | Later: broader autonomous-agent transfer | Candidate mapping is Claw-Eval; confirm the card's exact task subset and metric before score comparison. This suite covers services, multimodal interaction, and dialogue, not just coding. [Original project](https://github.com/claw-eval/claw-eval) · [Paper](https://arxiv.org/abs/2604.06132) |

Use **two evaluation tracks**. Native challenge runs retain the benchmark's
tools, environment, scoring, and declared solver harness; they measure the
checkpoint in that system. MicroForge runs compare A/B/C under our frozen
experimental harness and independent judges; they measure the model/tool
combination. A modified challenge tool set is a labeled adaptation, not an
official-score reproduction. Do not force terminal or service environments
through a multiple-choice evaluation library.

Before comparison with the card, resolve its exact benchmark revisions,
task selections, resource settings, and judges. If unavailable, publish our
reproducible protocol with a comparability limitation rather than claiming
reproduction. Smaller local context limits and different quantization can
also change outcomes. Native large-context and resource-matched settings
belong in separate tables.

An artifact's report must identify base and adapter hashes, merged-weight
hash if used, tokenizer/template, export tool and revision, quantization,
server build, inference configuration, benchmark and image digests, task
manifest, seeds, judge, and actual costs. Recheck task quality before and
after merge/export/quantization to the deployment format. Report inference
quality, memory, and latency alongside training cost. A reduction in
trainable parameters is not an inference-memory measurement.

Hugging Face provides model-associated evaluation result records, while
Lighteval can help run compatible model tasks and retain per-example
details. Use official environment runners for agent challenges. Prepare
local result bundles and a model card; optional Hub publication is a
separate release step. Public bundles exclude gated questions, hidden
answers, private traces, credentials, and notification configuration.
[Hub evaluation results](https://huggingface.co/docs/hub/en/eval-results) ·
[Lighteval](https://huggingface.co/docs/lighteval/main/index)

## Finite sequence and decision gates

These are proposed pilot allocations, not a launched or fully pinned run
manifest. Before execution, resolve tasks, licenses, hardware feasibility,
versions, cost ceilings, and the primary contrast. The task counts below
support development decisions; they are not a powered noninferiority test.

1. **Build the data path and controls.** Record/replay versioned tool
   episodes, validate loss masks, split/overlap manifests, and round-trip
   observation/action adapters. An unchanged/no-op solution, stale target,
   invalid action, and valid-but-wrong patch must get distinct expected
   outcomes. Demonstrate both accepted and rejected independent grading.
2. **Qualify checkpoints.** Nominate Qwen3.5-9B, OxCoder-9B, and a strong
   30–32B reference on six predeclared development repairs and two paired
   inference seeds: 36 assigned trials in a documented ordinary harness.
   Audit the hybrid Qwen3.5 model separately from deployed dense Qwen3.
   Retain the existing readiness gate: two fixed distinct assignments must
   each pass on both seeds with clean regressions. A checkpoint that cannot
   be deployed is blocked, not an observed capability failure. Freeze one
   small starting checkpoint after this screen; do not substitute a passing
   pair after inspecting results.
   Require a working positive control to qualify the harness. A weaker
   starting checkpoint that executes tools but fails repairs can remain an
   explicit adaptation/rescue arm; zero-shot repair success is not a
   prerequisite for investigating whether training can teach it. If the
   positive control cannot function, diagnose the harness before the grid.
3. **Separate interface effects.** Run the B representation factorial on
   12 development tasks from at least six repositories and three inference
   seeds: 144 assigned trials with fixed weights. Establish evidence/action
   equivalence before interpreting representation effects.
4. **Run the adaptation pilot.** At 2M assistant tokens, train generic,
   A, B, C, and mixed rows using one training seed: five training jobs.
   Evaluate all seven matrix rows on A/B/C, the same 12 tasks, and three
   inference seeds: 756 assigned trials. Pilot differences are exploratory;
   one training seed does not establish reproducibility. Select a
   specialist or mixed treatment by independent acceptance, using a
   predeclared cost tie-breaker, not valid-call rate.
5. **Resolve dose and reproducibility.** Compare that selected treatment
   with generic SFT at 0.5M, 2M, and 8M tokens on three training seeds:
   18 checkpoint jobs, reusing identical eligible pilot checkpoints. Keep
   the zero-training controls. Evaluate each checkpoint on all three tool
   sets, 12 tasks, and three inference seeds: 1,944 trained-checkpoint trials.
   Report every dose and actual exposure. If the largest dose is still
   improving, the tested range is unresolved; propose a separately budgeted
   extension. If none improve, report a bounded negative result, not that
   training or small models cannot work. Do not extend automatically until
   a favorable score appears.
6. **Freeze and evaluate externally.** Run the selected deployable
   checkpoint, its untuned parent, and qualified larger reference on the
   core challenge slate, then the remaining feasible suites. Disclose
   subsets and blocked suites. Benchmark repetition counts follow the
   pinned native protocol; inference repeats are not best-of-k patch
   selection. Record pass@1, mean repeated performance, and pass@k only when
   its actual selection procedure is implemented.

Use paired task outcomes and uncertainty clustered by repository or task
family, retaining variation across training and inference seeds. Analyze
generalization on a fresh transfer panel after development selection. The
project's final comparison still follows the
[held-out evaluation protocol](../evaluation-protocol.md): independently
accepted repairs, a five percentage point noninferiority margin, powered
owner-held tasks, and a one-sided 95% paired cluster confidence bound.
Public benchmark scores are additional evidence, not a replacement.

The first implementation deliverable is the episode recorder/replayer and
split manifest, followed by a native-harness checkpoint qualification.
Training is conditional on those controls and a measured hardware profile.
Any later unattended GPU batch must own pause/test/resume in a durable
script with independent recovery and completion notification, following
the current campaign's operating practice. This research document does not
modify that campaign or acquire the GPU.
