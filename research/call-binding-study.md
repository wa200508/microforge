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

## First checkpoint

Qwen3 4B completed all four requests and every proposal compiled.
On Spread both formats selected `statistics.pvariance(values, mean)`.
Supplying the rounded center reproduces the numerical error that the
routine can avoid when called with `values` alone. Both proposals failed
public and independent acceptance while passing regression.

On Relay the expression proposal selected `copy.copy(options)` and
failed the nested-state checks. The typed proposal selected
`copy.deepcopy(options)` and passed all checks, saving two candidate
checks relative to enumeration. That call took about 100 seconds of
inference and decoding on this host. The deterministic public search
and acceptance and regression checks took about 1.2 seconds in total.

An exhaustive diagnostic across the predeclared options found one
passing binding among 18 on Spread and one among three on Relay. For
each case the diagnostic enumerated `case.bindings.plans()`, applied
each binding, and independently judged the public survivors. Qwen3.5
results are pending in the [CPU results](expanded/results/call-binding-cpu.json).
