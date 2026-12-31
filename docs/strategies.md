# Strategy guide

A strategy is a named workflow profile, not a model architecture. The names
remain stable so existing CLI commands, manifests and replay records work.
The authoritative definitions live in
[`strategies.py`](../src/microforge/strategies.py). Inspect them with:

```sh
microforge --list-strategies
microbench --list-strategies
```

## Choose by the operation you need

| Need | Relevant profiles | What changes |
| --- | --- | --- |
| A conventional small edit | `baseline`, `hybrid` | Exact-text replacement; the second ranks source context |
| Read selected source and write complete files | `scaffold`, `indexed`, `focused`, `observed` | Context selection and optional trusted observations |
| Address a precise existing target | `symbols`, `range-repair`, `structured-edit` | Declaration, line-range, or JSON operation addressing |
| Retain and refine a candidate | `adaptive-symbols`, `range-repair`, `structured-edit` | Subsequent attempts see the current candidate |
| Request backend schema enforcement | `constrained-edit` | Same JSON contract as `structured-edit`, plus decoder constraints |
| Compare retry and planning workflows | `candidates`, `scaffold-candidates`, `planned` | Independent proposals or a planning pass |
| Use deterministic operation helpers | `adaptive`, `declarative`, `indexed-repair` | Extra runtime computation; inspect the declared helper policy |
| Produce a typed report or a regression test first | `structured-report`, `regression-first` | A different artifact workflow with additional input contracts |

`baseline` remains the compatibility default. This table describes behavior;
it does not rank general capability. Published comparisons belong to their
exact task sets, models and budgets. In particular, helper-equipped profiles
can perform work without inference and must be evaluated with that control.

## Complete profile catalogue


| Strategy | Context | Candidate behavior |
| --- | --- | --- |
| `baseline` | Files in path order | Retry against the original snapshot with bounded verifier feedback |
| `hybrid` | Deterministic lexical ranking based on task terms and paths | Same retry and verification logic as baseline |
| `candidates` | Files in path order | Independent seeded proposals against the same snapshot. Return the first verified candidate |
| `scaffold` | Ranked files and initial verifier output | Convert file blocks into a patch and check Python and JSON syntax before execution |
| `indexed` | Ranked source declarations and documentation sections under the same character budget | Use the scaffold editor with source ranges in excerpt headers |
| `focused` | Prioritize excerpts that serve several supplied questions within one character budget | Use the indexed scaffold editor |
| `observed` | Share the context budget between focused retrieval and output from trusted starting-state commands | Use the indexed scaffold editor |
| `structured-report` | Divide the evidence and generated-token budgets across typed JSON sections | Assemble one report and verify the complete file |
| `indexed-repair` | Same prompts and retrieval as `indexed` | Propose a verified Python closure-scope correction when a generated nested counter raises an unbound local error |
| `symbols` | Indexed source excerpts with edits targeted to existing Python declarations | Apply a named edit or module fragment and verify the patched workspace |
| `adaptive-symbols` | Indexed excerpts from the latest valid candidate and its public test failure | Repair selected declarations while retaining earlier changes and sharing the total token budget across attempts |
| `range-repair` | Indexed excerpts with absolute line numbers and prioritized Python traceback locations | Replace, remove, or insert source lines in the visible snapshot, with a shared budget for retries against the latest valid candidate |
| `structured-edit` | Same excerpts as `range-repair` | Validate JSON splice and file creation operations using ordinary decoding |
| `constrained-edit` | Same prompt as `structured-edit` | Request the edit schema from the inference engine and validate the resulting patch |
| `regression-first` | Stage one new Python regression script that fails on the starting snapshot, then repair against it | Use indexed retrieval and preserve the staged script |
| `scaffold-candidates` | Ranked files and initial verifier output | Evaluate independently seeded file-block proposals against the same snapshot |
| `adaptive` | Ranked files and verifier output | Try named predicate extraction and bounded Python guard repairs first. Refine a valid candidate against public test feedback if inference is needed |
| `planned` | Adaptive context plus bounded planning notes | Spend one attempt on a structured plan before editing with the same model |
| `declarative` | Adaptive context and a recipe-specific prompt when applicable | Compile Git workflows, status migrations, ledger debits with dispatch, and SQLite accumulators from bindings. Use adaptive editing on other tasks |


## How profiles are assembled

The registry specifies context (`path`, `ranked`, `indexed`), editor
(`anchored`, `file`, `symbol`, `range`, `json`), and retry policy
(`original`, `independent`, `adaptive`, `retained`). It separately declares
planning, observations, schema constraints and deterministic search.
The main loop consumes these settings; task-specific recipe eligibility and
compilation live in [`recipes.py`](../src/microforge/recipes.py).

The architecture campaign uses names such as `plain`, `briefing`,
`peer_review` and `typed_edits` for complete experimental systems. Those
campaign treatments are a separate catalogue from these CLI profiles.
Their correspondence is documented in the
[campaign design](../research/campaigns/final-architecture.md).

See the [command reference](reference.md) for budgets, parser modes,
observations, report contracts and edit formats. See the
[research map](../research/README.md) for measured evidence.
