# Binding standard-library calls

The Spread repair study found that models kept attempting unstable
arithmetic even with library documentation in context. This study
narrows the implementation task to selecting documented functions and
binding their inputs. The runtime places each call into an existing
expression site, adds collision-free imports, and verifies the result.
[Spread repair study](spread-repair-study.md)

## Comparison

Each reviewer receives the task, the affected functions, and a catalogue
of permitted calls and positional arguments. Spread starts from the
authored rounded-center implementation. Relay starts from the existing
plugin reference with the authored shallow-copy fault. The latter
tests whether a plugin can mutate nested caller-owned options. The
original fixtures and independent judges supply the behavioral checks.

| Arm | Operation |
| --- | --- |
| Call expressions | The model writes one Python call expression per declared site. |
| Typed call bindings | The model selects a routine and its positional argument names for each site. |
| Public-test enumeration | Conventional code enumerates the same calls and takes the first candidate that passes public checks. |

The two model encodings share the same call permissions and compiler.
Both use a schema-constrained JSON envelope. The expression arm leaves
the string contents open, while the typed arm also constrains routine
and argument names to enumerated choices. The compiler checks arity and
argument position, validates each request against the registered snapshot,
requires a unique target expression inside its declared function, and
preserves the surrounding source. The reviewer works within supplied
expression sites and routine catalogues. The Spread diagnostic note
comes from the authored starting candidate.

All arms use the existing smoke check and an additional public check.
Spread uses the exact-rational numerical probes from the repair study.
Relay uses the documented public plugin lifecycle examples. The
enumerator uses only these public checks to select a candidate. The
independent acceptance and regression commands score the selected
patch afterward.

The authored controls first confirm that each starting candidate fails
public and independent acceptance while preserving regression behavior.
They then verify an authored binding and exercise stale-snapshot and
unlisted-call rejection. The enumeration control found passing patches
after 17 Spread candidates and three Relay candidates. Those controls
use zero model calls.

The fresh arms compare one inference call at the same seed and limits
on each of Qwen3 4B and Qwen3.5 4B. Outcome measures are independent
acceptance, regression, protocol errors, generated and processed
tokens, verification attempts, and time. A single successful model
proposal saves candidate checks relative to enumeration. The comparison
also accounts for the cost of producing that proposal. This is a
development experiment on supplied sites and finite catalogues.

## Run

```sh
python research/expanded/call_binding_study.py --check-controls

llama-server -m /path/to/qwen3-4b.gguf --alias qwen3-4b --host 127.0.0.1 --port 18082 \
  -ngl 0 -t 2 -c 16384 -np 1 --no-repack --cache-ram 0 --no-cache-prompt \
  --reasoning on --reasoning-format deepseek --reasoning-budget 512
for case in spread relay; do
  python research/expanded/call_binding_study.py --case "$case" \
    --state "/private/call-binding-qwen3-$case" \
    --profile benchmarks/expanded/profiles/causal-qwen3-4b.json \
    --weights /path/to/qwen3-4b.gguf
done
```

Repeat using the Qwen3.5 weights, `qwen35-4b` alias and
`causal-qwen35-4b.json` profile in fresh directories. Each live arm
reserves 1,024 generated tokens and 420 seconds. A resumed journal
keeps an interrupted call and reuses completed proposals.

## Fresh CPU results

| Checkpoint | Fixture | Call expression | Typed binding |
| --- | --- | --- | --- |
| Qwen3 4B | Spread | Failed | Failed |
| Qwen3 4B | Relay | Failed | Passed |
| Qwen3.5 4B | Spread | Passed | Failed |
| Qwen3.5 4B | Relay | Passed | Passed |

All eight live responses completed within their budgets and compiled.
The four passing proposals passed public verification and independent
acceptance. All eight retained regression behavior. Every failure
involved a valid call whose behavior failed the public and independent
checks.

On Spread both Qwen3 replies and the typed Qwen3.5 reply selected
`statistics.pvariance(values, mean)`. Supplying the rounded center
reproduced the numerical fault. For the public case at `2**52` with
offsets `[0, 0, 1]`, that call returned `1/3`. The exact value is `2/9`.
The Qwen3.5 expression reply selected `statistics.pvariance(values)`
alongside `statistics.mean(values)` and passed all checks.

On Relay the Qwen3 expression reply selected `copy.copy(options)` and
failed the nested-state checks. The other three proposals selected
`copy.deepcopy(options)` and passed all checks. Each successful Relay
proposal saved two candidate checks. The successful Spread proposal
saved 16. Inference and decoding took 66–100 seconds per call on this
host, including the time spent on the unsuccessful proposals.

| Live format | Generated tokens | Processed input tokens | Inference and decoding | Verification |
| --- | ---: | ---: | ---: | ---: |
| Call expressions | 2,024 | 3,369 | 331.2 s | 2.57 s |
| Typed calls | 2,088 | 3,337 | 344.6 s | 2.47 s |

Each row totals four requests, with model startup excluded. Logical and
processed input token counts matched for every request. Model-server
peak resident memory was 4.75 GiB on Qwen3 and 3.46 GiB on Qwen3.5.
Public-test enumeration and the independent checks passed both fixtures
in 2.25 seconds total, with zero inference. Each live format passed
two of four attempts, with wins on different model and fixture pairs.

An exhaustive diagnostic across the predeclared options found one
passing binding among 18 on Spread and one among three on Relay. For
each case the diagnostic enumerated `case.bindings.plans()`, applied
each binding, and independently judged the public survivors. This
comparison covers one seed, two development fixtures, and two Qwen-family
checkpoints. Supplying the edit sites and candidate routines made the
search space small enough to verify directly. The live results show that
both representations can express a correct selection and that valid
operations still require behavioral verification. Exact
profiles, timings, and check outcomes are in the
[CPU results](../expanded/results/call-binding-cpu.json).

These are outcomes at supplied sites and catalogue sizes, not a curve of
library-selection capability. The [study register](../measurement-register.json)
proposes catalogue-size and binding-site sweeps, full-cost enumeration
controls and transfer to unsupplied sites under the
[project standard](../measurement-policy.md).
