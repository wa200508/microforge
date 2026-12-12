# Engineering challenges

Use this suite for development comparisons after the six-case smoke benchmark.
Each task starts from a separate repository. MicroBench supplies the task and
repository to the agent, applies its proposed patch to a temporary copy, and
runs acceptance and regression checks outside the agent's prompt. The queue and refund
tasks also provide a small public smoke check for repair feedback. Difficulty
bands are author estimates.

| Band | Case | What the agent must do | How it is checked |
| --- | --- | --- | --- |
| 1 | `delayed-retry` | Debug a Python heap queue whose stale entries can run prematurely | Rescheduling, cancellation, reuse, and FIFO ties |
| 1 | `port-buckets` | Port a JavaScript event aggregator to Python | Differential comparison against Node with seeded inputs, negative times, and order-sensitive keys |
| 2 | `earth-models` | Identify spherical and ellipsoidal Earth formulas and trace their use through uncommented code | Structured diagnosis of coordinates, stream routing, chord distances, and equator and pole radii |
| 2 | `access-policy` | Extract a shared visibility rule from two differently written implementations | Existing browse and CSV behavior, including quoting and order, plus substitution of the shared rule |
| 2 | `lease-api` | Migrate a worker to a new lease library version using its local documentation | A separate API implementation checks batch boundaries, handle identity, retries, and stale acknowledgements |
| 2 | `release-history` | Automate a Git backport and tag a stable patch release | Two real temporary histories, checked for ancestry, exact fix content, tag type, preserved refs, and a clean worktree |
| 3 | `sqlite-store` | Adopt Node's `node:sqlite` module behind an existing interface | A real database reopened after writes, bound keys, atomic batches, and stored values |
| 3 | `partial-refunds` | Add a feature across API dispatch, order state, and the ledger | Partial totals, replay, key collision, rejected operations, and preserved inventory and order behavior |
| 3 | `checkpoint-upgrade` | Migrate stored state and preserve a CLI contract across formats | Legacy and new files, read-only calls, duplicate marks, malformed inputs, and simulated replace failure |

Run from the MicroForge root after installing the package. The full suite
requires Python 3.11+, Node 22.13+, and Git 2.28+. The Node and Git checks
run locally over synthetic data. The lease library is supplied in the
fixture. The Git task scores the version history made by the agent's script,
since MicroForge's patch protocol exposes file edits.

```sh
python benchmarks/engineering/check_suite.py
microbench benchmarks/engineering/suite.json --evidence mock
microbench benchmarks/engineering/suite.json --evidence cpu \
  --model qwen2.5-coder:7b --strategy hybrid --context-chars 8000 \
  --attempts 2 --output-tokens 4096 --seconds 180
```

The first command checks that every starting fixture fails acceptance, passes
its regression baseline, and becomes acceptable after its authored reference
edit. Mock runs use those reference edits. CPU model results require a local
inference server and should be reported separately.

This is a development suite. Its manifest includes reference replies for
mock mode, and its judges are inspectable for maintenance. Keep the
`fixtures/<case>` directory as the repository boundary when testing another
agent. For final evaluation, build separate repos and checks from the same
skill categories and keep their reference material outside the agent's reach.
