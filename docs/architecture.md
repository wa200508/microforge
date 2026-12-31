# Implementation map

## Installed agent

The `microforge` and `microbench` commands enter `src/microforge/cli.py`.
The package has no third-party runtime dependencies. Its main layers are:

```mermaid
flowchart TD
    Input[CLI or benchmark manifest] --> Profile[Immutable strategy profile]
    Profile --> Evidence[Context and public observations]
    Evidence --> Model[Model completion]
    Evidence --> Helper[Optional deterministic proposal]
    Model --> Edits[Recipe or edit compilation]
    Edits --> Checks[Target checks and candidate verification]
    Helper --> Checks
    Checks --> Artifacts[Patch, measurements and replay]
    Checks -->|bounded retry| Evidence
```

| Area | Code |
| --- | --- |
| Profile definitions | [`strategies.py`](../src/microforge/strategies.py) |
| Shared bounded execution loop | [`agent.py`](../src/microforge/agent.py) |
| Deterministic recipe eligibility and prompts | [`recipes.py`](../src/microforge/recipes.py) |
| Source selection and observations | [`retrieval.py`](../src/microforge/retrieval.py), [`observations.py`](../src/microforge/observations.py) |
| Edit contracts | [`scaffold.py`](../src/microforge/scaffold.py), [`symbol_edits.py`](../src/microforge/symbol_edits.py), [`range_edits.py`](../src/microforge/range_edits.py), [`structured_edits.py`](../src/microforge/structured_edits.py) |
| Model transport and accounting | [`backend.py`](../src/microforge/backend.py), [`journal.py`](../src/microforge/journal.py) |
| Snapshot, execution and emitted patches | [`workspace.py`](../src/microforge/workspace.py) |
| Evaluation and portable replay | [`bench.py`](../src/microforge/bench.py), [`bundle.py`](../src/microforge/bundle.py) |

Budget, Run and run remain available from `microforge.agent`. Existing
strategy names and defaults are unchanged. The registry makes their
composition explicit; it does not expose arbitrary unvalidated combinations.
Domain recipe compilers are experimental capabilities, with distinct
deterministic-only controls, rather than evidence of neural competence.

## Research tooling

`research` is a checkout-only package. The current campaign uses qualified
imports from [`research.runtime`](../research/runtime/README.md) for shared
execution and recovery, plus its own scheduling, accounting, serving and
publication code. Historical experiments have compatibility adapters to the
shared primitives. The experimental SQLite kernel and organization
controller remain separate from the normal CLI execution flow.

Research narratives live under `studies`, current designs under `plans`,
campaign specifications under `campaigns`, and dated work under `archive`.
Historical result files and executable entry points retain their paths.
The [research map](../research/README.md) is the entry point for status and
evidence; it distinguishes scripted controls from fresh inference.

## Execution state

Working checkouts, model caches, private traces and live batch state are
external to Git. A launched campaign runs a frozen committed checkout with
its own input hashes and environment. Editing this working branch must not
alter that checkout. Reports and notifications follow verified resource
restoration. See [operations](operations.md).
