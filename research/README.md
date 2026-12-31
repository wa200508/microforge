# Research map

The objective is useful small-model performance through tools, training,
and measured allocation of computation. Begin with the current sequence:

| Status | Work | Authoritative description |
| --- | --- | --- |
| Current campaign; inspect private state for live progress | Finite architecture and peer-memory comparison | [Campaign design](campaigns/final-architecture.md) · [Operations](../docs/operations.md) |
| Required before the next live batch | Reconcile outcomes, costs, resource curves and causal findings | [G0 analysis requirements](plans/tool-model-program.md#g0-finish-and-analyze-the-current-campaign-first) |
| Next research phase; not launched | Tool interfaces, learned familiarity, external computation and transfer | [Controlling research plan](plans/tool-model-program.md) · [Dependency manifest](tool_model_program/plan.json) |
| Background proposal; allocations superseded | Initial tool-training extension and benchmark inventory | [December 28 extension](plans/tool-training-extension.md) |

The repository contains experiment definitions and sanitized evidence.
Live workspaces, progress, private traces, model caches and mail configuration
remain outside Git. A static document cannot establish that a process is
currently running.

## Read by subject

| Subject | Entry points |
| --- | --- |
| Model internals and compression | [Tensor/serving audit](studies/model-structure-and-compression.md) · [Workflow survey](studies/architecture-research-survey.md) |
| Interfaces and deterministic tools | [Architecture interventions](studies/architecture-interventions.md) · [Engineering cycle](studies/engineering-cycle.md) · [Library choices](studies/call-binding-study.md) |
| Collaboration and memory | [Swarm scaling](studies/swarm-scaling.md) · [Citations](studies/swarm-citations.md) · [Peer memory](studies/swarm-peers.md) · [Adaptive organization](studies/adaptive-organization.md) |
| Evidence, prediction and repair | [Counterexample handoffs](studies/counterexample-relay.md) · [Causal diagnosis](studies/causal-collaboration.md) · [Predictions](studies/prediction-study.md) · [Executable rules](studies/rule-predictions.md) · [Numerical repair](studies/spread-repair-study.md) |
| Capability and transfer | [Readiness screens](studies/capability-campaign.md) · [Model transfer](studies/model-transfer.md) · [Generalization fixtures](studies/generalization-fixtures.md) |
| Earlier campaigns and measurements | [Archive](archive/README.md) · [Sanitized result files](results/) |

## Standards and implementation

- [Measurement standard](measurement-policy.md): observations, controls,
  curves, uncertainty, failure stages and complete costs.
- [Held-out protocol](evaluation-protocol.md): the final quality comparison.
- [Study register](measurement-register.json): evidence and proposed next
  measurements. This is not a live run queue.
- [`runtime/`](runtime/README.md): shared state, native tool execution,
  isolation, process identity and simulation ownership.
- [`final_campaign/`](final_campaign/): current campaign implementation.
- [`tool_model_program/`](tool_model_program/): next-phase design checks;
  it is not a training runner or scheduler.
- [`expanded/`](expanded/README.md), [`engineering-cycle/`](engineering-cycle/README.md),
  and [`overnight/`](overnight/README.md): retained experiment commands and
  assets. Their narratives are indexed above or archived.

Run `python tools/check.py --suite docs` for links and register coverage, or
`python tools/check.py --suite research` for authored research controls.
Those controls test apparatus and do not generate live-model results.
