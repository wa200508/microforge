# Architecture interventions

MicroForge separates selecting a change, expressing it, and executing it.
The model chooses relevant requirements, source, and an implementation.
The decoding backend and runtime can share responsibility for expressing
that choice. The deterministic editor applies a validated operation to a
snapshot and the verifier measures behavior.

## Constrained decoding

`structured-edit` and `constrained-edit` use the same prompt, source
retrieval, snapshot checks, and edit compiler. The second arm also sends
the edit schema to the backend. The initial operation set is a line
splice and a complete new file. The envelope, visible target, source
syntax, public verification, and independent judging are distinct checks.
The attempt trace records `finish_reason`, validation duration, and the
stage of a rejected edit. A complete valid edit may select the wrong
target or fail a behavioral check. Generation can stop at a token limit
before the envelope closes.

The pinned llama.cpp build `b13146-ade310008` used the native
`response_format.json_schema` request. In a live probe, a prompt asked for
the bare word `forbidden`. Ordinary decoding returned that word and
schema decoding returned the sole allowed value in a closed JSON object.
The Ollama adapter sends the same schema through the native chat `format`
field. Request serialization is tested for both adapters. Ollama v0.13.5
was checked against its source, with live Ollama performance unmeasured.
[Ollama API types](https://github.com/ollama/ollama/blob/v0.13.5/api/types.go)

On two localized 4B CPU repairs at 512 generated tokens per case,
constrained editing passed one of two and unconstrained structured editing
passed zero of two. Relay was the live success. Yard used a valid splice
on the wrong line and failed its public behavior check. Each arm consumed
4,727 logical input tokens. The backend reported 4,353 versus 4,540
actually processed input tokens and 129 versus 598 generated tokens, in
constrained and unconstrained order. These results come from one seed on
a development fixture pair. The backend's elapsed generation time includes
decoding and sampling, so this run cannot isolate the cost of the grammar.
Memory and energy were unmeasured.
[Matched CPU comparison](../expanded/results/edit-decoding-cpu.json)

## Failure classification

Keep the observed stage of failure separate from its proposed cause.
Several causes can produce the same verifier failure. A diagnostic
intervention contributes evidence for a cause and has its own run record.

| Classification | Evidence to record |
| --- | --- |
| Insufficient relevant context | Required source or specification was absent from the excerpts. Repeat with independently selected evidence to test the effect. |
| Incorrect requirements interpretation | The candidate implements a contradictory reading of a supplied requirement. Supply a clarified contract in a diagnostic arm. |
| Incorrect algorithm selection | The expressed algorithm conflicts with an invariant or complexity requirement. Compare a control supplied with the algorithm and no implementation. |
| Incorrect architectural decomposition | The assigned dependency graph or component contracts leave an integration requirement unowned or contradictory. Compare with supplied decomposition. |
| Missing technical knowledge | A documented API or language fact is missing or misapplied. Compare against the same task with the relevant reference surfaced. |
| Invalid response syntax | An otherwise finished reply fails JSON parsing. A replay with corrected framing tests whether the enclosed operation was sufficient. |
| Invalid edit target | A complete operation names an absent, hidden, conflicting, or stale location. A well-formed address may also be behaviorally wrong, as in Yard. |
| Incomplete generation | The emitted representation ends before it closes. A server length stop establishes token-limit exhaustion. |
| Time-limit exhaustion | The runtime deadline or backend request timeout expires. Record returned usage if available. |
| Incorrect implementation | A candidate violates a concrete behavior or syntax requirement. Attach the reproducing check and identify the changed code. |
| Public verification failure | The staged candidate fails its public command. Preserve the diagnostic used for a retry. |
| Independent acceptance failure | The final candidate fails the independent acceptance judge. |
| Regression failure | The final candidate breaks a behavior covered by the independent regression judge. |
| Integration failure | Individually staged components fail to compose into a valid artifact. Record the binding, conflict, or integration check that failed. |
| Agent communication failure | A dependent agent receives a malformed, missing, contradictory, or stale finding. Record its producer and snapshot revision. |
| Infrastructure interruption | A process or environment restarts without a durable completion record. Record the last returned counts, lower bounds, and unknown usage separately. |

## Reproduction and recovery

Use the pinned runtime and profiles with the existing staged fixtures.
The same single-request Yard profile runs the original task at 4,096 and
1,024 tokens with identical prompt input and a generous wall limit. The
runner accepts per-arm `output_tokens` overrides and keeps distinct
journals for each budget. A one-seed sweep identifies an observed success
or failure at those caps. Estimating a minimum reliable budget requires
repeated seeds and successful runs.

The original Yard task hit both the 1,024 and 4,096 token limits. The
shorter response was an exact prefix of the longer. Each began by
requesting creation of the already existing Yard module. Neither response
closed its JSON text field or reached independent verification. The larger
budget extended the same unsuccessful proposal. The later request reused
prompt state, so elapsed times include different prompt-cache costs.
[Yard budget sweep](../expanded/results/yard-decoding-budget-cpu.json)

```sh
python research/expanded/stage_localized_faults.py /private/path/localized
python research/expanded/run_matrix.py freeze benchmarks/expanded/profiles/edit-decoding-cpu.json \
  /private/path/decoding.lock.private.json --weights /path/to/weights.gguf
python research/expanded/run_matrix.py run /private/path/decoding.lock.private.json \
  /private/path/localized/localized-faults.json /private/path/decoding
```

The benchmark can also write an inference ledger with `--inference-journal`.
The ledger records a reservation before each request and returned usage
before the case finishes. A reservation with no returned usage establishes
that an inference request was attempted. Its token usage remains unknown.
When a case is retried, the matrix runner reports abandoned requests and
their known token usage separately from the restored case results. In the
virtual kernel, opt-in SQLite dispatch journaling commits returned usage
with the agent's terminal state. Reopening the database retains completed
outputs and reservations from interrupted calls.

## Distributed comprehension

The Lendline experiment evaluates five specialists and a synthesis agent.
Each specialist sees a focused source slice and produces typed claims.
Intake, transactions, and state divide the source roles. The transaction
and state roles both investigate dispatch, allowing disagreement to be
observed. The other specialists describe application purpose and
transaction boundaries. The synthesis agent receives typed findings
without the source slices. The execution scenario is bound directly from
commands. The same independent judge evaluates deterministic aggregation,
the synthesis output, and a single-agent structured-report control.

The control and swarm use the same total generated-token allowance,
structured output mechanism, and independent checks. They differ in
source partitioning, prompt organization, scheduling, and the synthesis
step. The comparison measures those systems together. The experiment
records whether cited definitions exist and appeared in the agent's
excerpts. SQLite stores those records and the exact snapshot digest with
the claim. A claim remains a hypothesis until an independent judge
validates a report containing that claim.

All six logical agents ran in the authored mock. Deterministic aggregation
and synthesis passed both independent checks. The run used one backend
with serial dispatch. [Authored swarm control](../expanded/results/lendline-swarm-mock.json)

In the first live comparison the single-agent report passed its public
shape check and failed independent acceptance. Four of five specialists
completed their responses. Two gave different answers for the dispatch
role. The boundary specialist reached its 350-token limit inside a JSON
string. Its missing section prevented aggregation and synthesis from
producing a complete report. The persisted run contains the four usable
outputs and the failed call's resource accounting.
[Live comprehension comparison](../expanded/results/lendline-swarm-cpu.json)

A diagnostic continuation copied the four completed findings and the
execution trace into a new study. It constrained boundary values to the
choices in the public brief. The new specialist completed with 54 output
tokens, and synthesis completed with 320. Both the aggregated and
synthesized reports passed public verification and regression. They failed
independent acceptance with the same two incorrect execution boundaries
and six unsupported source roles. The recovery used two new model calls.
The original 619 generated tokens remain in its full resource account.
[Boundary continuation](../expanded/results/lendline-boundary-continuation-cpu.json)

```sh
python research/expanded/swarm_lendline.py
python research/expanded/swarm_lendline.py --profile benchmarks/expanded/profiles/lendline-swarm-cpu.json \
  --weights /path/to/weights.gguf --state /private/path/lendline-swarm
python research/expanded/swarm_lendline.py --profile benchmarks/expanded/profiles/lendline-swarm-cpu.json \
  --weights /path/to/weights.gguf --state /private/path/lendline-boundaries \
  --continue-boundaries /private/path/lendline-swarm
```

## Semantic editing

The expression pilot exposes Python call, arithmetic, and comparison
nodes from visible source. Each identifier is bound to an exact snapshot
and source span. The decoder can choose only IDs in the catalogue. The
runtime compiles the proposed expression and preserves bytes outside the
target span. The pilot supports one expression replacement per call.
Existing line-splice and full-file strategies cover wider changes. The
catalogue consumes extra input, so measure both input and output costs.

The authored Yard and Relay repairs passed public, acceptance, and
regression checks. Both controls rejected applying a catalogue against a
changed snapshot. The author chooses the target in this control, which
uses zero model calls. [Authored expression controls](../expanded/results/semantic-expressions-authored.json)

The 4B expression pilot also passed Relay live in 40 output tokens. On
Yard it selected a different catalogued expression and failed the public
check. The two cases used 70 generated and 6,317 logical input tokens,
compared with 129 generated and 4,727 logical input tokens for constrained
line splices. Both strategies passed the same one of two cases. The
expression catalogue changed the prompt and target permissions, so this
is a comparison of complete pilot configurations. The compact replies
reduced output usage and increased total token usage on this pair.
[Live expression pilot](../expanded/results/semantic-expressions-cpu.json)

```sh
python research/expanded/semantic_edit_probe.py /private/path/localized/localized-faults.json
python research/expanded/semantic_edit_probe.py /private/path/localized/localized-faults.json \
  --profile benchmarks/expanded/profiles/lendline-swarm-cpu.json --weights /path/to/weights.gguf
```

- Zero's checked graph patches use node IDs and graph hashes. The
  experiment applies the snapshot-identity principle to existing Python
  source. [Zero](https://github.com/vercel-labs/zerolang/blob/7e1a64d27cc37671df31c6370890bce86f5135e1/README.md)
- ilo treats source generation and diagnostic feedback as separate token
  costs. MicroForge measures both prompt and output usage across candidate
  failures. [ilo](https://github.com/ilo-lang/ilo/blob/d3562422114a5824f96ccd474f64391b79ff4674/README.md)
- Edict uses a typed JSON AST and structured contract errors. MicroForge
  starts with a small typed edit interface over existing file formats.
  [Edict](https://github.com/Sowiedu/Edict/blob/f6b6864cb44077a2549038f3737d2520e7ad2bc9/README.md)
- MoonBit exposes JSON compiler diagnostics and test failures. The useful
  pattern is to preserve typed failure information before building the
  next prompt. [MoonBit CLI](https://github.com/moonbitlang/moonbit-docs/blob/aee08a4f94b97430b89aa09afc393db79e1954e9/next/toolchain/moon/commands.md)

## Supplied function bodies

The body-edit pilot supplies one existing `path:function` target and asks
for a JSON body string. The runtime checks the starting snapshot, keeps
the original signature and surrounding source, and compiles the result.
Yard and Rill both passed the independent checks with authored bodies.
The pinned tokenizer counted 635 tokens for Yard's authored JSON reply and
108 for Rill's. These counts require no model generation.
The live Yard experiment uses two 2,048-token requests on the original
task. Both receive the same target and public evidence. One also receives
a language-neutral sparse-event outline.
[Authored controls](../expanded/results/evidence-authored-controls.json)

Both live requests used their full 2,048-token caps inside an unclosed
body string. Each began a second `simulate` declaration even though
the runtime supplied the signature. Neither candidate reached public or
independent judging. The authored reply establishes that the wire format
can carry a passing implementation within the cap. The outline changed
the generated text and yielded the same unfinished outcome.
[Live Yard comparison](../expanded/results/yard-function-body-cpu.json)

```sh
python research/expanded/evidence_controls.py
python research/expanded/declaration_edit_probe.py benchmarks/expanded/yard-simulation.json yard.py:simulate \
  --profile benchmarks/expanded/profiles/declaration-body-cpu.json --weights /path/to/weights.gguf \
  --outline research/expanded/references/discrete-event-simulation.md --output /private/path/yard-bodies
```

## Evidence for Lendline citations

Isolated public CLI probes distinguish equivalent and changed replays,
batch rollback, persistence after a failed projection, and the order of
hold release and borrowing. The declared CLI module also has a simple
Python main guard that identifies the local entry function. These checks
replaced five boundaries and the entry citation in the saved synthesis.
The resulting report passed the public check and regression. Five source
citations still failed independent acceptance.

For the remaining 13 citation roles, an eight-choice lexical catalogue
omitted accepted references for normalization and dispatch. Adding two
local AST patterns put at least one accepted candidate in every list. The
patterns describe a direct return of a locally declared class and a call
made through the local result of a lookup. Role correctness remains a
separate judgment. The two patterns were tested after inspecting the
lexical misses in this development task.
Acceptable first choices rose from 9/13 to 11/13 with the AST patterns.
Both deterministic first-choice reports failed independent acceptance.
[Observed-boundary control](../expanded/results/lendline-observed-boundaries.json)

The follow-up 4B citation selection also returned 11 of 13 accepted source
roles, using 200 output tokens and 3,080 logical input tokens. Its errors
were normalization and projection writing. Structural rank one missed
ordering and projection writing. Both yielded reports that passed public
and regression checks and failed independent acceptance. The extra call
changed which citations were wrong at the same source-role score.
[Live citation selection](../expanded/results/lendline-structural-citations-cpu.json)

```sh
python research/expanded/lendline_evidence_probe.py --previous /private/path/lendline-boundaries \
  --output /private/path/lendline-observed
python research/expanded/lendline_evidence_probe.py --previous /private/path/lendline-boundaries \
  --output /private/path/lendline-citations --profile benchmarks/expanded/profiles/lendline-swarm-cpu.json \
  --weights /path/to/weights.gguf
```
