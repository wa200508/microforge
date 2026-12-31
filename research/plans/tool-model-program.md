# Research program: models that learn to use tools

Design date: 2026-12-30. Status: **planned, blocked on analysis of the current
campaign**. This document authorizes no immediate GPU work and does not
extend the running queue or its simulation pause. The next thrust is the
relationship between tool capabilities, their representations, and models
trained to use them.

This is the controlling follow-up to the
[December 28 extension](tool-training-extension.md). Its experiment IDs,
allocations, and gates supersede that document's preliminary numbered run
sequence; do not queue both. The earlier literature, data-format discussion,
and nine-suite OxCoder challenge inventory remain applicable.

The machine-readable [program](../tool_model_program/plan.json) records the
dependency order, workload ceilings, and unresolved prerequisites. Its
[checker](../tool_model_program/check_plan.py) validates the design and can
check the current-campaign analysis barrier. It is **not a scheduler,
training implementation, or GPU launcher**. A planned stage becomes an
executable batch only after its tasks, artifacts, software, costs, and
recovery controls have been frozen.

## Objective and hypotheses

Build a deployable small-model system that performs useful work reliably
through tools. For the hardware-constrained track, provisionally assume a
strict maximum of 8.0 billion resident parameters, ordinary digital CPU/RAM,
and one resident inference checkpoint. Keep the broader project's qualified
30–32B tool-equipped agent as an external quality reference. Analog
acceleration is a later hardware question; the current GPU measurements
cannot establish analog performance.

The current Qwen3 “8B” artifact stores about **8.19B** scalar parameters.
It is a continuity reference, not automatically eligible under a literal
8.0B ceiling. Likewise, OxCoder-9B is an external positive-control candidate,
not a deployable candidate in the strict track. Audit exact architecture,
parameter accounting, mapping overhead, supported operations, and precision
before choosing the deployment checkpoint. Report adapters, sidecars, host
state, and physical device requirements separately.
[Local tensor audit](../studies/model-structure-and-compression.md)

The program tests six hypotheses; none is an assumed conclusion:

| Hypothesis | Observation that would support it | Observation that would change direction |
| --- | --- | --- |
| H1: interface familiarity is limiting performance | Tool-specific training improves independently accepted outcomes over generic coding training at matched exposure; benefits interact with the trained interface | Only syntax improves, or generic coding training explains the gain |
| H2: representations can reduce model work | Equivalent information/actions yield better quality–cost trade-offs with structured input or output, before or after training | Compact output shifts cost into prompts or creates targeting errors |
| H3: external operations can replace difficult internal work | General operations improve unseen tasks after charging their execution and subtracting deterministic-only competence | Success depends on task-specific recipes or disappears outside their coverage |
| H4: training teaches reusable tool competence | Gains survive new repositories, APIs, names, compositions, and recoverable failures | Gains remain confined to known bindings or templates |
| H5: cheap inference is useful when selection is reliable | Additional attempts or revisions improve independently judged outcomes on a measured resource frontier | Candidates repeat errors, public checks select wrong patches, or added verification dominates cost |
| H6: the useful behavior survives hardware mapping | The deployed checkpoint retains quality under measured analog conditions and improves whole-system time/energy | Noise, context handling, conversion, or digital work erases the benefit |

The primary scientific contrast is **matched tool training versus generic
coding SFT for one selected tool profile**, replicated across training
seeds and training doses. The primary deployment contrast remains the
selected small system versus a qualified larger reference under the
[held-out evaluation protocol](../evaluation-protocol.md). Protocol correctness,
function-calling scores, and engineering task success are separate endpoints.

## G0: finish and analyze the current campaign first

Completion alone does not open the next GPU queue. Restore the original
server, verify the actual simulation solver is running, publish the sanitized
results, and complete these analyses before preparing the next live batch:

1. **Coverage and failures:** reconcile every assignment, terminal error,
   partial journal, budget stop, context rejection, and missing measurement.
   Preserve the frozen source/model identities and all scheduled denominators.
2. **Paired quality and cost:** compare methods on identical task/seed/budget
   cells. Report successes by task family, model, and workflow, with both
   total costs and independently accepted outcomes. Aggregate runtime must
   not stand in for an acceleration comparison across different models.
3. **Resource response curves:** analyze configured caps and actual use;
   distinguish additional attempts from longer completions. Show all three
   existing budget levels, uncertainty, nonmonotonicity, and unresolved ranges.
4. **Peer memory controls:** distinguish N=1 controls from genuine peer
   exposure, logical population from active inference, and private/shared
   memory. Check whether peers contributed new correct information.
5. **Causal findings audit:** inspect review probes, false or invalid probes,
   independent acceptance, regressions, duplicate proposals, and apparent
   rescues. An oracle union of successful approaches is not a deployable
   selector; public-test pass is not hidden-judge success.
6. **Limitations and next decisions:** classify dominant bottlenecks; state
   which findings justify carrying a tool forward, which directions are
   deferred, what data is excluded from training, and what remains unknown.

Produce an analysis report and a private analysis receipt binding its hash
to the final plan, summary, and publication commit. The receipt's structured
sections document those decisions. The checker verifies completion,
restoration, identities, and report coverage; it cannot certify the
scientific judgment. No user approval ceremony is added: this is an evidence
dependency. An automatically generated summary or completion email alone
does not satisfy it.

The active campaign's already observed development cases are selection and
diagnostic evidence. They cannot become a fresh test of this program.

## Tools: capabilities and interfaces

Organize the inventory by what work a tool does, independently of whether
its call or result is text, JSON, or a named operation.

| Family | Initial operations | Existing starting point | New work required |
| --- | --- | --- | --- |
| Navigation and retrieval | List, search, read ranges, retrieve documentation or symbols | `retrieval.py`, `symbol_edits.py` | Versioned callable API, coverage/truncation records |
| Structured observations | Extract selected command values, source patterns, execution facts with provenance | `observations.py`, `source_facts.py` | Distinguish observation from inference; evidence-equivalent renderers |
| Precise edits | Create files; replace exact spans or named declarations; snapshot-bound expression changes | `range_edits.py`, `structured_edits.py`, expression pilot | Unified action contract, stale-target/recovery behavior |
| Declarative operations | Predicate extraction, state-transition operations, transactional accumulation, workflow compilation | `refactor.py` and existing recipe compilers | Broader reusable semantics; CLI/function equivalents; out-of-coverage tasks |
| Structured artifacts | Assemble typed reports and bind observed values to fields | `reporting.py` | Trainable multi-turn contract; independently grounded report grading |
| Execution and feedback | Run scripts/tests/queries, inspect diagnostics, reproduce failures | Existing verification, observation and probe runners | Uniform public-feedback API and isolated independent grading |

These modules are components and prototypes, not six already standardized
model-callable APIs. Inventory each operation's inputs, return schema,
permissions, deterministic work, language coverage, errors, and state effects.
Calculators, SQL queries, and small programs extend the execution family;
add them in isolated fixtures, not through live personal or external services.

Use four practical profiles: **A** ordinary shell/file tools; **B** typed
search/read/span-edit/test tools; **C** structural navigation, evidence, and
symbol operations; **D** declarative operations and report assembly with an
explicit ordinary-tool fallback. Profiles are workflow bundles. Compare
their practical outcomes, but do not call every difference a pure encoding
effect. A more powerful helper changes the available computation.

Two controls isolate mechanisms. First, lossless text/JSON renderers expose
the same source, identifiers, ordering, omissions, and truncation. Text/JSON
edit encodings compile to identical snapshot/path/span/text actions. Second,
expose the same high-level helper through a command-line interface and a
typed call. Compare helper availability separately from its invocation
syntax. Hold accessible files, public tests, sandbox permissions, tool
budgets, and final grading fixed within each causal contrast.

## Data, checkpoints, and training

Maintain separate manifests for training, calibration/feasibility,
development selection, dose experiments, transfer, public challenges, and
final held-out evaluation. Split by repository, task family, generator
template, and API semantics before collecting episodes. Renamed versions
and generated variants stay in the same overlap group. Deduplicate against
all previous MicroForge cases and public benchmark test material.

Start with a candidate pool of at least **1,000 executable, verified training
episodes across 60 task families**, with a provenance audit before use.
This is a collection target, not an assertion that such a dataset exists.
Cover coding repairs, multi-file changes, documented API integration,
structured-data queries, evidence-grounded reports, and stateful workflows.
Use separate executable implementations and withheld API combinations to
test semantics. Keep tasks requiring no action, insufficient information,
and recovery from genuine errors. A provisional balanced curriculum targets
70% straightforward successes, 20% successful recovery, and 10% correct
no-call/abstention episodes; freeze the realized mix and its limitations.

Generate corresponding trajectories under each profile from the same
underlying task pool with a qualified teacher. Verify the final artifact
independently; retain visible intermediate mistakes and successful recovery.
Do not relabel failed final traces as correct demonstrations. Record teacher
selection, rejection rate, generation cost, and any scripted assistance.
Training and test references remain outside the tool environment.

Toolformer motivates learning API decisions; ToolACE motivates diverse,
verified tool-use data; API-Bank separates training dialogues from runnable
tool evaluation. These precedents do not establish our coding outcome.
Public ToolACE data is a candidate supplement, subject to revision/license,
teacher provenance, overlap, and executable-semantics audits; synthetic
dialogues are not automatically verified environment trajectories.
[Toolformer](https://arxiv.org/abs/2302.04761) ·
[ToolACE paper](https://arxiv.org/abs/2409.00920) ·
[ToolACE data](https://huggingface.co/datasets/Team-ACE/ToolACE) ·
[API-Bank](https://arxiv.org/abs/2304.08244)

Every episode records tool/schema versions, task and starting-state hashes,
native messages and linked calls/results, snapshots, public feedback,
separately stored independent verdicts, and costs. Check token-level masks:
train assistant actions and final outputs, not environment/user text or
hidden answers. Render the actual model template; verify call boundaries,
stop tokens, padding, packing, and truncation. Private chain-of-thought is
not required. The TRL format supports conversations with tool calls/results
and a tools column; compatibility still needs a local control.
[TRL SFT](https://huggingface.co/docs/trl/main/en/sft_trainer)

Choose one eligible starting checkpoint after qualification, one native
template, and fixed adapter settings for the core experiment. Use LoRA or
QLoRA only after actual training feasibility is measured; a GGUF inference
file is not the training base. Profile short optimizer runs, finite gradients,
loss masks, checkpoint round trips, peak memory, sequence length, and
precision/kernel support on the P100. Freeze the chosen learning rate,
rank, target modules, optimizer, sequence handling, and data order before
the main comparisons. No BF16 or fused-kernel support is assumed.

Training rows are: frozen definitions/manual; prompt demonstrations;
generic coding SFT; syntax-only SFT; SFT-A/B/C/D; and mixed A/B/C/D SFT.
There are nine evaluation rows and seven trained rows. Generic SFT uses
the same task/solution pool through a neutral coding interface. Syntax-only
training uses valid authored protocol exercises without the task-solving
content; it is a diagnostic control, not semantically matched instruction.
Audit operation and data overlap in both controls. Manuals remain present
in every row, and demonstration tokens are charged.

Primary dose targets are **0, 0.125M, 0.5M, 2M, and 8M assistant loss-bearing
tokens**. Save at complete training-step boundaries and report actual
exposure. Use nested, deterministic exposure schedules from one fixed task
pool. Track full processed tokens, unique tasks, repetitions, steps, compute,
and elapsed time. Equal tokens do not guarantee equal task counts or FLOPs;
include a matched-episode sensitivity analysis. Mixed training has less
exposure per profile at equal total budget: report both the fixed-total
comparison and the 8M mixed/2M specialist point contrast that approximately
matches per-profile exposure, without calling it compute-matched.

## Experiments and execution order

Counts below are ceilings before exact eligible reuse. They are development
allocations, not power calculations. Every live stage requires G0 plus its
dependencies, an executable implementation, a frozen manifest, and a
resource/recovery receipt. Stages are serial on the shared accelerator.

| ID | Experiment and controls | Planned allocation | Decision/output |
| --- | --- | --- | --- |
| G1 | Episode recorder/replayer, split and evidence/action controls; no-op, malformed/stale edit, wrong-but-valid artifact, hidden-answer exclusion, deterministic and accepted-reference controls | Authored CPU checks and dataset audit | A trustworthy data path; no model-capability claim |
| G2 | Qualify one eligible deployment candidate, continuity candidate, and larger positive control in a documented ordinary harness; profile training/export separately | 3 checkpoints × 6 fixed assignments × 2 seeds = **36 trials** | Select a starting checkpoint; mark unavailable configurations blocked |
| E1 | Input text/JSON × output text/JSON with identical information/actions and frozen weights | 4 cells × 24 tasks × 3 inference seeds = **288** | Isolate representation effects before adaptation |
| E2 | Practical A/B/C/D profiles with fixed weights and declared fallback | 4 profiles × 24 tasks × 3 seeds = **288** | Identify capability/coverage and cost differences; reuse as matching E3 frozen row |
| E3 | All nine adaptation rows evaluated on all four profiles, at 2M training tokens and one training seed | **7 training jobs; 2,592 evaluation trials** | Choose one profile and specialist/mixed candidates for replication; pilot estimates remain exploratory |
| E4 | Generic, selected specialist, and mixed SFT at four nonzero doses; fresh dose panel with a frozen zero-dose control | 3 curricula × 4 doses × 3 training seeds = **36 jobs**; (36 checkpoints + 1 frozen control) × 24 tasks × 3 inference seeds = **2,664 trials** | Resolve learning response shape and training variance at one primary profile |
| E5 | Repeat the representation factorial with frozen, generic, and SFT-B checkpoints; add a tool-free condition for each | (12 factorial cells + 3 tool-free controls) × 24 tasks × 3 seeds = **1,080** | Estimate representation × adaptation interaction and tool-free retention |
| E6 | Fresh transfer assignments with new repositories, tool semantics/compositions, naming, failures and no-call cases | 96 task families × 10 checkpoint instances × 2 inference seeds = **1,920** | Transfer beyond selected interfaces and training examples |
| E7 | Helper absent/present × CLI/typed invocation × frozen/tuned model on new covered and uncovered tasks; deterministic-only helper control separately | 2 × 2 × 2 × 12 tasks × 3 seeds = **288** | Separate external algorithmic work, learned selection, and interface familiarity |
| E8 | Single attempt, evidence-guided self-repair, independent proposals, fresh reviewer at equal total generation allowance and common deadline | 4 policies × 3 budgets × 24 tasks × 3 seeds = **864** | Determine where an extra attempt or reviewer earns its cost after tool training |
| E9 | N=1/2/4/8 proposals under fixed-total and fixed-per-proposal budgets; public-check selector, independent final judge, separate oracle diagnostic | 4 N levels × 2 regimes × 24 tasks × 3 seeds = **576** | Measure coverage, selection mistakes, duplicate errors, and quality–cost frontier |
| E10 | Conditional curriculum/diversity branch: success-only, balanced recovery/no-call, and execution-verified error-correction; 4/16/64 API semantics at equal training tokens | Up to **27 training jobs; 1,944 evaluations** | Follow a diagnosed data bottleneck; not part of the first omnibus |
| E11 | Conditional hardware branch: matched ordinary continuation versus hardware-aware continuation, calibrated perturbations and programming variation | **6 continuation jobs; up to 1,440 evaluations**, subject to device profile | Separate digital quality, emulated robustness, and actual hardware performance |
| E12 | Native external challenges with selected small checkpoint, untuned parent, qualified larger reference | Native task counts/repetitions frozen per suite | Public task/harness transfer; no omnibus average |
| E13 | Final frozen small-versus-large comparison | Sample size determined by paired discordance, clustering, and ≥80% power | Confirmatory noninferiority only if the existing protocol is satisfied |
| E14 | Conditional same-family size transfer | Up to **9 training jobs; 864 evaluations** across three audited eligible sizes | Determine whether learned tooling transfers to smaller deployments; architecture changes disclosed |

### Panels and interpretation

The 24-task pilot comprises four assignments in each of six task strata:
localized repair, multi-file change, documented API integration, data query,
grounded report, and stateful workflow, from at least 12 independent
repository/task families. Report each stratum separately. Coding success is
the primary project endpoint; do not average unrelated task types into a
single capability number. The dose panel uses 24 new tasks, disjoint from
pilot selection. A working positive control qualifies the harness; a weaker
starting model may remain an explicitly labeled adaptation/rescue arm.

E6 uses 96 new task families, balanced over four profiles and eight shift
strata: fresh repository/data; tool renaming/order; genuinely new tool
semantics; unseen compositions; stale/failed calls; irrelevant/distractor
tools; correct no-call/abstention; and unsupported-operation/fallback cases.
Each family has one preregistered profile/shift assignment. Every checkpoint
sees identical assignments. This supports paired checkpoint contrasts within
strata, not a pure tool-profile comparison across different tasks. The ten
instances are the frozen parent plus three training seeds each for generic,
specialist, and mixed curricula. No transfer feedback is used for tuning.
Choose one common training dose for those three curricula before E6; report
per-curriculum practical optimum comparisons separately. E5 uses the
predeclared pilot training seed and 2M-token generic/SFT-B checkpoints for
its diagnostic factorial, not the best seed selected after evaluation.
E5's adaptation interaction is conditional on that seed; E4 separately
replicates the selected primary profile's dose comparison.

E5's three tool-free controls receive identical bounded starting evidence
and must emit the same final artifact without active inspection or execution.
They measure whole-workflow benefit and retention after training; their
information acquisition is deliberately more restricted than an interactive
agent's, so they are not a pure serialization contrast. Deterministic-only
operation controls in G1/E7 separately expose work the tools already solve.

E7 has six helper-covered and six out-of-coverage assignments. On absent-
helper arms both surfaces retain the same low-level powers; on present-
helper arms the CLI and typed wrapper execute the same implementation.
Compare the helper's deterministic scripted use separately. Existing narrow
recipes are development controls; new API bindings, changed state machines,
and new repository families test generality. Correct abstention/fallback is
scored explicitly, and helper misuse can regress a previously solved task.

E8 sweeps aggregate generation budgets of 4K, 16K, and 64K, with per-call
limits, history policy, feedback access, and deadlines frozen separately.
E9 uses fixed-total 16K versus fixed 4K per proposal. Record actual
consumption and which bound terminated work. Candidate count is an
allocation intervention; it is not evidence that the model acquired more
parameters. Hold shared model weights resident; logical agents do not imply
parallel execution. Any gain from choosing a policy after inspection is
development selection, requiring fresh evaluation.

The E9 selector can use only public feedback and a frozen tie-breaker.
Independent acceptance evaluates the chosen artifact afterwards. Report
oracle coverage, public-selector accuracy/false acceptance, and real final
success separately. Reviewers must provide actionable evidence; their
agreement with the writer cannot substitute for testing. Charge both roles
and compare with the same allowance for one agent's self-repair.

### Hardware branch

E11 is conditional on a supported architecture and a calibrated device
profile. Train ordinary and hardware-aware continuations at the same
additional 0.5M-token exposure, using three training seeds. A proposed
quality grid is two treatments × three seeds × four measured-noise scale
levels (0, 0.5, 1, 2) × five programming/device seeds × 12 tasks. This is
1,440 assignments at one inference seed, measuring distinct sources of
variation. Report the pre-continuation digital checkpoint separately.

Include weight-programming error, drift/read noise, finite precision,
conversion, saturation, and unsupported-operation fallbacks only when
grounded in the target device. Uncalibrated perturbations are sensitivity
experiments, not forecasts for an unspecified chip. IBM AIHWKIT is a
candidate emulator; compatibility and calibrated mappings must be checked,
not presumed. Analog attention/cache behavior also depends on the device.
[AIHWKIT](https://github.com/IBM/aihwkit) ·
[Hardware-aware training](https://www.nature.com/articles/s41467-023-40770-4) ·
[Analog attention research](https://www.nature.com/articles/s43588-025-00854-1)

For actual hardware, measure whole-system wall time, energy, weight/state
residency, host-device traffic, prefill/decode, cache footprint, tool time,
verification, idle/cold/warm behavior, programming/calibration, and failures.
Emulated accuracy, projected latency, and measured joules belong in separate
columns. An arithmetic 1×/2×/4×/8×/16× inference-speed sensitivity analysis
can use measured runtime fractions; it does not create new quality evidence
or replace a closed-loop hardware run. If no analog device is available,
the software program can finish and the hardware claim remains untested.

## External evaluation and final success criteria

Add BFCL's versioned function-calling/agentic diagnostics to the nine suites
already inventoried in the extension. Use its official dataset/harness;
do not train on evaluation examples or silently substitute an obsolete
mirror. High BFCL performance is evidence about that protocol, not proof of
repository repair. [Official BFCL](https://gorilla.cs.berkeley.edu/leaderboard.html)

Start native end-to-end transfer with SWE-bench Verified, versioned public
SWE-bench Pro, and Terminal-Bench 2.1. Then evaluate NL2Repo and MCP-Atlas;
retain GPQA Diamond, HLE with/without tools, BrowseComp, and the confirmed
ClawEval mapping as retention/broader-transfer tracks. Freeze dataset,
harness, image, solver, judge, modalities, context, resource settings, and
allowed tools for each. Missing access means a blocked suite or labeled
subset. No score is presented as an OxCoder reproduction without the
necessary comparable protocol. The selected checkpoint's native challenge
tools and the MicroForge tool-profile experiments remain separate tracks.

For E13, select and freeze one practical small system before final tasks
are revealed. Compare with a genuinely useful, qualified 30–32B reference.
Use the existing five percentage point absolute noninferiority margin and
one-sided 95% paired cluster confidence bound, with at least 80% power.
Estimate paired discordance and repository clustering on separate
development data; compute the required sample size before collecting final
outcomes. No sufficiently independent/powered task set means an exploratory
result, not a declaration of parity. A weak reference's low score does not
establish useful performance.

## Analysis, stopping, and reporting

Use independently accepted final artifacts as the primary outcome within
each task stratum. Keep protocol validity, target validity, tool effects,
public-check success, hidden acceptance, regression, correct abstention,
timeouts, and infrastructure failures as distinct stages. For the frozen
assigned comparison, unavailable final outcomes count as failures while
coverage and cause are also reported. Resume identities bind to the exact
task/model/tool/template/code/budget hashes; reuse is permitted only for an
identical assignment. Never erase failed attempts when a retry succeeds.

Report paired outcomes and task-family cluster uncertainty, retaining
training-seed and inference-seed variation. Seeds and variants do not create
independent repositories. E3 selects configurations; E4 describes dose
response; E6 tests frozen transfer; E13 is the confirmatory project claim.
Predeclare primary contrasts and adjust confirmatory secondary comparisons
with Holm's method. Cross-profile matrices and dose fits are descriptive
unless adequately powered; do not impose monotonicity or infer a plateau
from a few equal points.

Before E4, choose the primary profile by E3 independently accepted outcomes,
with a frozen cost tie-breaker. Carry generic, specialist, and mixed rows
even when the pilot gain is absent: the dose question remains open. If all
arms fail to execute meaningful actions, pause for apparatus/supplied-
diagnosis controls, report the failed pilot, and version the repaired study.
Do not silently replace tasks, checkpoints, or budgets. A tested negative
range is useful evidence; increasing its upper bound is a new budgeted
study, not an automatic loop until something works.

After E4 and E6, report a training benefit when accepted outcomes improve
with uncertainty and costs shown. Promote a practical configuration only
after a fresh transfer check shows an accepted repair in at least two new
task families with clean regressions; that is a readiness screen, not proof
of generalization. A confidence interval spanning meaningful benefit and
harm stays inconclusive. Improved syntax alone does not justify escalating
to a large agent population or claiming the project objective is met.

Measure total training and deployment cost, including teacher generation,
rejected examples, failed trials, prompt processing, tools, verification,
scheduling, exports, startup, and hardware programming. With valid metering,
report total energy divided by independently accepted tasks and success
throughput, alongside unconditional quality. Zero successes makes that
energy ratio undefined, not zero. GPU utilization or token counts cannot
supply missing energy measurements. Compare quality–cost Pareto frontiers
and break-even deployment volume for training cost; do not optimize raw
tokens per second at the expense of correctness.

Release an experiment card for every ID: hypothesis, frozen assignment
manifest, contrasts, expected stage checks, resource ceilings, complete
outcomes/failure ledger, uncertainty, and decision. Publish sanitized
reports, model/tool revisions, executable commands, eligible adapters and
data provenance. Keep gated challenge text, hidden answers, private traces,
credentials, email addresses, and mail configuration outside Git.

## Scheduling, resource accounting, and unattended recovery

The initial core ceiling G2–E9 is **43 training jobs and 10,596 evaluation
assignments**, before exact-match reuse. This excludes corpus generation,
CPU controls, native challenge tasks, powered final evaluation, and optional
curriculum/hardware/size branches. It is a research backlog, not a request
to reserve the GPU for an unknown number of weeks. Actual time is unknown
until G2 profiles training and inference on the selected checkpoint.

After profiling, estimate each stage from its assignment types, sequence
lengths, measured runtimes, and high-runtime sensitivity bounds. Publish
expected GPU-hours, teacher costs, storage, and maximum wall time. Allocate
resources stage by stage. Set a finite wall/token/step ceiling before launch;
if it cannot cover a stage, freeze a labeled partial development design or
leave that stage blocked. Do not shrink an intended confirmatory sample
and retain the claim. Optional branches require the bottleneck recorded in
G0/E3/E4/E6, a finite amended manifest, and their own measured budget.

The ordering is G0 → G1/G2 → E1/E2 → E3 → E4 → E5/E6/E7 → E8/E9 → E12 → E13.
Dependencies in the program also allow independent CPU preparation. E10,
E11, and E14 are conditional branches; do not append them to an omnibus
automatically. Future software/hardware integration must not stall a
finished negative or positive software result.

For every GPU stage, the durable executable must own the entire lifecycle:

1. Validate the analysis receipt and all stage-specific freeze/feasibility
   receipts, acquire an exclusive GPU lease, and arm independent recovery.
2. Establish ownership of the simulation pause, checkpoint safely, and
   verify the actual solver stopped before modifying serving resources.
3. Run a frozen resumable queue, recording progress and budgets after every
   atomic unit. Bound infrastructure retries; preserve interrupted usage.
4. On success, failure, timeout, parent death, or reboot, terminate owned
   workers, restore the original server, release only the owned pause, and
   verify actual solver progress. Never override a foreign pause or a
   legitimate HALTED/COMPLETE state.
5. Publish the sanitized stage result and use the existing Thea mail method
   from private configuration to notify after verified restoration. Keep
   delivery idempotent and retry it independently. Publication/SMTP failure
   must never delay simulation restoration.

Restore the simulation between separately gated stages and while CPU
analysis or data work proceeds. A continuously paused multi-stage queue is
allowed only for a finite, fully frozen allocation; unresolved gates release
the GPU. The current final-campaign lifecycle is a reference implementation,
not a drop-in training runner. Extend it only with authored failure-path
controls and a successful live recovery drill after G0.

### Immediate deliverables and barrier check

Now: commit the design, inventory, dependency plan, and authored checker
controls. No new inference, training, pause, timer, or completion email is
created by this planning task. After G0: implement the episode recorder and
split manifests, qualify/profile the checkpoint, freeze the first pilot,
then install its autonomous lifecycle.

The [analysis receipt template](../tool_model_program/analysis-receipt.template.json)
starts in a deliberately incomplete state. Fill a private copy from the
final artifacts and completed analysis; do not manufacture a completion
receipt or commit private result paths/configuration. Report headings must
match the six G0 analysis topics so coverage can be checked mechanically.

```sh
python research/tool_model_program/check_plan.py --check-controls
python research/tool_model_program/check_plan.py \
  --campaign-state /private/current-campaign \
  --analysis-receipt /private/current-campaign/tool-model-analysis-receipt.json
```

The second command exits nonzero until the current campaign is closed,
restored, published, and linked to its analysis. Passing that barrier alone
still does not launch a job or satisfy the later data, hardware, and
executable-runner prerequisites.
