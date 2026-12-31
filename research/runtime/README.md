# Shared research runtime

Import these modules from a source checkout as `research.runtime.*`.
Importing the package starts no process, inference request, or recovery.

| Module | Responsibility |
| --- | --- |
| `jsonio` | Atomic JSON writes and byte/file identities |
| `native_tools` | Recorded, resumable native-tool episodes and assertion probes |
| `isolation` | Default bubblewrap commands and independent judge execution |
| `processes` | Bounded commands and PID-start-identity-aware cleanup |
| `simulation` | Exclusive pause ownership and solver-verified restoration |
| `local` | Local integration paths; no recipient or credential values |

Native episodes accept an explicit command runner, and judging accepts an
explicit sandbox factory. The final campaign injects its pinned Docker
adapter. This avoids process-global sandbox replacement and dependencies
on an older experiment merely to obtain an execution loop.

The historical counterexample/reference modules re-export the old call
signatures through compatibility adapters. Older campaign implementations
are retained for reproduction; their frozen revisions are the authority
for historical measurements.

Simulation and process controls are Linux/operator integrations. Exercise
them with mocks and temporary ownership markers before any live control.
A future GPU queue also needs the independently running guard and live
recovery drill described in the [operations guide](../../docs/operations.md).
