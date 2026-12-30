# Project measurement standard

This standard applies to empirical claims throughout MicroForge: model and
workflow comparisons, retrieval, editing, reasoning, verification, agent
populations, communication, adaptation, latency, memory and deployment cost.
It does not require a scaling experiment for an ordinary implementation fix.
Functional checks and authored apparatus controls remain useful in their own
right; they do not measure a model's general capability.

## Separate the observation from the claim

Record what happened at the tested task revisions, checkpoints, seeds and
settings before explaining it. Equal scores at two settings establish that
contrast on those observations. They do not identify a line, plateau,
optimum, equivalence region or a resource threshold. A failed trial does not
locate an impossibility boundary. A successful trial does not establish
reliability on other tasks. Preserve nonmonotonic and negative observations.

Use four distinct statements in each study:

1. **Observation:** the outcome, denominator and cost, with linked evidence
   and the distinction between fresh inference and replay.
2. **Supported interpretation:** the narrow comparison or mechanism the
   design identifies, including nuisance variables that changed.
3. **Open question:** plausible alternatives and claims not established.
4. **Next measurement:** the control, sweep, instrumentation or transfer
   test that distinguishes those alternatives, with a stopping rule.

The [study register](measurement-register.json) applies this structure to
the research directions. Its checker verifies coverage and references;
it cannot certify scientific validity.

## Match the experiment to the question

For a quantitative question, specify the range and enough levels to resolve
the proposed response shape. A log-spaced resource pilot can guide more
resolution around changes and extensions of still-constrained ranges.
Two numerical settings can support a predeclared point contrast; report it
as that contrast, without claiming a response shape or an equivalence region.
Three levels allow more shape inspection than two, but are not themselves
evidence for a scaling law. Report every point and uncertainty. A curve
need not rise monotonically.

For a categorical question, a matched two-arm intervention can be the right
design. Strict versus permissive replay can isolate parser recovery on
identical replies; it cannot establish universal parser neutrality or
change the model's original behavior. Typed versus free-form edits, access
to a manual, and private versus shared notes have no natural numeric
ordering. Do not invent a curve for those labels. Separately sweep relevant
doses, such as catalogue size, evidence quantity or communication frequency.

Freeze a primary contrast and pair task revisions and seed schedules.
Hold other factors fixed when identifying one factor's effect. A bundled
workflow comparison measures the bundle. Compare documented practical
configurations separately from controlled ablations. A larger model from
another family changes more than parameter count. A wider token cap with a
different wall limit is not a pure token-cap intervention.

## Distinguish permission, work and progress

Reserved tokens, generated tokens, final edit text, prompt characters,
logical input tokens, processed input tokens, inference calls, rounds,
registered agents, active agents, backend slots and resident models are
different measurements. A larger allowance does not force its use. A roster
of 100 does not establish 100-agent activity or concurrency. More valid edits
do not necessarily mean more accepted tasks.

For every resource axis, record the configured allowance, actual use,
whether it bound execution, and verified progress. Keep completion-ceiling
curves separate from additional proposals, feedback or longer investigations.
For populations, distinguish fixed total budget from fixed per-agent budget.
For concurrency, distinguish throughput from answer quality. For context,
measure evidence coverage as well as input volume.

## Keep denominators and failure stages visible

Report by task/repository, model, workflow, resource setting and evidence
category. Separate smoke from engineering, diagnosis from complete repair,
fixture variants from new repositories, and individual binding arms from a
combined result. An overall score needs its exact task mixture and weights.

Preserve admission, attempted inference, length stops, empty final replies,
response validity, edit-target validity, candidate execution, public
verification, independent acceptance and regression as separate stages.
A protocol rejection prevents assessment of that proposal's implementation.
Investigate boundaries through labeled archived-response interventions and
keep the original live verdict. Do not count interventions as fresh wins.

Predeclare the primary denominator. A descriptive deadline-bounded queue
reports admission/coverage and completed outcomes; unexecuted rows are not
judged wrong answers. A fixed confirmatory end-to-end assignment can count
unavailable outcomes as primary failures under its declared intention-to-
treat rule. In either case show the reason and stage separately. Never
silently exclude slow, interrupted or unsuccessful work. Report regression
over checked candidates and assigned tasks, marking unrun checks explicitly.

## Uncertainty, selection and generalization

Show task-level and paired outcomes alongside aggregates. Repeating seeds
on seven tasks does not create 35 independent tasks. Account for shared
repositories and variants when estimating uncertainty. Use the
[held-out protocol](evaluation-protocol.md) for confirmatory contrasts and
its sample-size and clustered-uncertainty requirements. Sparse evidence
can remain inconclusive; more seeds cannot substitute for task diversity.

Selecting the best of many models, budgets or workflows on the development
set is selection, not validation. Record alternatives tried, freeze the
selected configuration, and evaluate it on fresh tasks. Screen milestones
are readiness gates, not proof of general capability or population benefit.
Keep each gate's assignment set explicit; changing the pair defines a
different screen. One successful task cannot close a two-task milestone.

Preregister stopping and refinement rules before the next batch. Label
post-result diagnostics, record their changed factors and preserve original
evidence. Adaptive exploration and fixed confirmation have different roles.
Publish all attempted configurations, including falls and failures.

## Verification and full cost

Keep independent acceptance outside selection, prompts and repair feedback.
Public-check-guided selection is deployable; private-judge best-of-N is a
separately labeled oracle diagnostic. Include deterministic and authored
apparatus controls before attributing a neural or collaborative gain.
Passing a finite supplied catalogue does not establish open-ended repair.

Charge unsuccessful attempts, shared setup, prompt processing, generation,
selection, verification, communication and scheduling. Separate measured
costs from reservations and unknown usage. Declare startup, model-switch,
cache warmup, cold/warm and measurement boundaries. Do not infer energy,
full-system memory or throughput from a narrower proxy or one utilization
sample. CPU/GPU runs with different models or budgets are different
operating points, not an acceleration estimate.

## Current coverage and next measurements

| Direction | Current evidence boundary | Next discriminating measurement |
| --- | --- | --- |
| Generation and retries | A few per-call and aggregate settings | Cap sweep, then matched proposal/feedback budgets |
| Model size and family | Checkpoint/configuration operating points | Actual same-family sizes; separate practical cross-family comparisons |
| Context and retrieval | Selected limits and prepared repositories | Coverage versus context with controlled repository-size variants |
| Edit representations | Authored transport and localized live comparisons | Match permissions/visibility; vary edit-site count |
| Parser recovery | Identical-reply replay and small fresh panels | Reply-family and task transfer, preserving ambiguous rejections |
| Population and rounds | Small teams and one 32-worker point | Populations 1–32 and rounds 1–8 under two budget regimes |
| Communication | Private/immediate/delayed trajectories | Notes-per-read and exchange-period sweeps with shared prefixes |
| Adaptive organization | Constrained staffing and management pilots | Policy controls and management-frequency sweeps |
| Causal investigation | A few mechanisms and probe catalogues | Probe-budget/evidence controls across mechanism families |
| Executable predictions | Public and changed-input batteries | Representation controls and input-scale/overflow transfer |
| Repair feedback | One numerical fixture and selected notes | Counterexample quantity/quality controls on more repair families |
| Library choices | Finite supplied sites and catalogues | Catalogue/site complexity, enumeration cost and unsupplied sites |
| Learned tool use | Fixed-weight workflows and cited adaptation proposals | Matched training controls, cross-tool transfer, dose curves, and fresh acceptance after the current campaign's analysis |
| Verification and selection | Archived diagnostics and fresh gates | Held-out false admission/rejection and matched selection budgets |
| Hardware and caching | Different CPU/GPU configurations | Matched loads, concurrency 1/2/4 and cold/warm controls |
| Task generalization | Reused development fixtures and variants | Freeze selection, add independent task groups and confirm held out |
| Reporting | Mixed-scope aggregate found and corrected | Strata, denominators, provenance and failure-stage audits |

For model comparisons, record active and total parameters separately where
they differ. Size bands in the register are planning targets; actual feasible
checkpoints and hardware must be selected and pinned before execution.

## Project-wide next measurements

The register gives concrete grids and controls for tokens, attempts,
reasoning, context, population, rounds, communication, catalogue complexity,
model transfer, verification and deployment. Start with bounded designs
that answer one question, then extend promising or still-constrained
ranges. Do not launch the full Cartesian product or spend unbounded compute
chasing a positive result. Each live campaign retains its own frozen plan,
resource ceiling, progress journal and recovery mechanism.
