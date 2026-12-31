# Adaptive organization and management cost

The first milestone adds an organization controller over MicroForge's
serial virtual kernel. A trial uses one resident model. The controller
persists the organization, dispatch reservations, and blackboard history
in SQLite. Each assignment names its supervisor, objective, dependencies,
output address, role, token allotment, and scopes. The executive's authority
comes from the operator settings. Role templates describe responsibilities
and the namespace and kind of artifact each role may publish.

## What the controller does

- Apply typed assignment and lifecycle changes in one transaction. A plan
  revision must match the saved revision. The controller rejects dependency
  and supervision cycles, conflicting ownership, unavailable dependency
  artifacts, widened grants, and excessive department or global budgets.
- Build each prompt from requested blackboard records and completed
  dependency outputs. Access checks precede retrieval, and the prompt
  budget limits the selected records. Each record carries an author,
  digest, status, and provenance. Managerial prompts can receive the
  objective and a verification failure without receiving the repository.
- Let a worker continue after routine output rejection. Escalate repeated
  behavioral failures with the same verification fingerprint, requests for
  evidence, or conflicting findings. A typed request cites the digest of a
  current authorized record. A cooldown requires more observed
  outcomes before another escalation. Verification can mark an assignment
  complete and make its dependency output available.
- Record a supervisor's decision, then validate any resulting change.
  The experimental supervisor can commission a focused analyst whose
  finding becomes a dependency of the original engineer. Suspension and
  retirement preserve output history. Groups can be split or merged by
  revising their assignments, dependency edges, and scoped grants together.
- Keep the dispatch reservation even if a process stops before a result.
  Accounting joins each reservation with the kernel's journal. Returned
  token counts remain separate from usage that the backend never reported.

Blackboard paths and artifact destinations are enforced by the controller.
The repair adapter permits one existing file and executes the trusted
benchmark checks in MicroForge's staged workspace. The single controller
passes typed inputs to infer-only agents. Filesystem tool delegation,
multi-controller scheduling, automated phase transitions, and learned
staffing policies remain later integrations.

The operator can reopen the plan and blackboard with their original scope
and quota. The experiment runner reuses completed arms. Its partial-arm
database preserves the last plan and call accounting for inspection.

## Research decisions

EvoMAC uses verification feedback to update collaboration networks. Its
software-development results are tied to rSDE-Bench and HumanEval. This
pilot adopts feedback-triggered reconfiguration and measures the added
model consumption with the original engineering judge. [EvoMAC](https://arxiv.org/abs/2410.16946)

OrgAgent separates planning, execution, review, and final answer control.
Its highlighted efficiency example uses GPT-OSS-120B on SQuAD 2.0. This
pilot lets governance, repair, and independent acceptance have different
authorities and measures the outcome on a 4B coding task. [OrgAgent](https://arxiv.org/abs/2604.01020)

ClawArena-Team tests one manager over a fixed subagent pool in staged
workflow scenarios and includes access precision in its execution-based
score. Here read access and permission to modify the blackboard are
separate validated channels. [ClawArena-Team](https://arxiv.org/abs/2606.31174)

AgentVerse motivates recruiting a specialist when evidence is missing.
LbMAS motivates a persistent blackboard and state-triggered scheduling. Its
evaluation covers commonsense, reasoning, and mathematics, and the paper
describes shared visibility. MicroForge limits visibility by role and
delegated access. [AgentVerse](https://arxiv.org/abs/2308.10848) · [LbMAS](https://arxiv.org/abs/2507.01701)

OMACS motivates representing goals, roles, capabilities, and assignments
separately. Simon's account of nearly decomposable systems motivates
selecting boundaries by dependencies rather than team size. The pilot
uses the declared artifact dependencies as its initial graph and gives the
executive bounded staffing choices. [OMACS](https://doi.org/10.1145/1082960.1082967) · [The Architecture of Complexity](https://www.jstor.org/stable/985254)

Autonomic computing motivates keeping monitoring and policy analysis
deterministic. The controller monitors verifier outcomes, evaluates the
escalation rule, requests a constrained decision, applies it, and retains
the evidence and result. [The Vision of Autonomic Computing](https://doi.org/10.1109/MC.2003.1160055)

The Loop-Back Authority preprint reports 51.5% more tokens per hierarchical
report and lower utility and clarity in 43 paired laptop business reports.
Its study uses one short synthesis task, one manager prompt, a generation
of five frontier models, and principally LLM grading. Those conditions
motivate the fixed-supervision control and separate token accounting here.
MicroForge evaluates code with independent acceptance and regression
commands. [Loop-Back Authority](https://arxiv.org/abs/2609.14767)

## Initial comparison

The frozen experiment uses the original `delayed-retry` task and its
original public, acceptance, and regression commands. The arms use the
same worker attempt limit, worker token allowance, and global token cap.
The single arm has one engineer and zero managerial calls. Executive
staffing asks for a JSON plan constrained to the pilot's small role pool.
Fixed supervision adds a review at the start, and exception-only activates
supervision after recorded evidence meets the policy. The model receives
no acceptance or regression test source.

The scripted controls cover a worker that passes immediately and a worker
that fails the same behavior twice before correcting it. All arms pass
independent verification in both controls. Exception-only keeps one call
on immediate success. On repeated failure it adds one manager and one
analyst to the three worker calls. The unsupervised control also recovers
on the third worker call. These outcomes validate dispatch, authorization,
and testing against fixed replies. The reported scripted token counts are
fixture values. [Scripted controls](../expanded/results/organization-scripted.json)

In the first 4B comparison, all eleven calls reached their response limits
before returning a complete JSON object. The executive exhausted 256 tokens
before staffing the team. Single and exception-only each used 576 output
tokens across three worker attempts. Fixed supervision made one extra
128-token call and used 704 output tokens. No candidate reached independent
acceptance in these arms. The added fixed review consumed 436 input tokens
and 128 output tokens without an observed verification improvement.
[Live formation comparison](../expanded/results/organization-formation-cpu.json)

In a follow-up, a narrower schema asked the worker for an exact single-line
fragment and its replacement. All nine worker calls still reached
the 192-token limit. Single and exception-only each used 2,415 logical
input tokens and 576 output tokens. Fixed supervision used 2,851 and 704,
respectively. No arm submitted an edit for verification.
[Single-line edit comparison](../expanded/results/organization-line-cpu.json)

The compact executive schema fixed each role and objective in the runtime
and asked the executive to select slots and connect them. Its one call
completed a typed plan in 58 output tokens after 854 logical input tokens.
The plan allocated the repair worker while referencing an unallocated lead
and analyst. The runtime rejected the supervision chain and activated no
worker. The smaller representation cleared the formatting limit in this
trial. A valid organization also required consistent references across
assignments. [Compact staffing diagnostic](../expanded/results/organization-compact-executive-cpu.json)

The validated-options arm asks the model to select a complete graph. The
experiment adapter proposes four plans from the available roles. It can add
an analyst as a prerequisite or delegate exception review to a lead. The
controller checks every option against the current permissions, dependencies,
output ownership, and token budget. It exposes only feasible options in the
response schema. Selecting a plan applies it to the same revision and repeats
the checks in the write transaction. Previewing a plan leaves state and
budgets untouched. This experiment measures selection from four authored
structures. Open-ended decomposition remains a separate question.

The scripted staffing control selected the direct plan on immediate success
and selected the delegated plan during repeated failure. In the latter case
the lead commissioned an investigator after the second failure. Both that
arm and the single engineer passed the original independent checks. The
delegated arm used six scripted calls, including two managerial calls and
one investigation. The single engineer used three. [Validated staffing control](../expanded/results/organization-validated-scripted.json)

At 192 tokens per repair attempt, the live executive selected the analyst
and engineer in 13 output tokens with 1,004 logical input tokens. The
analyst supplied a description of the heap and active-job map in 78 tokens.
The engineer received that finding before attempting the repair. One edit
violated the single-line contract, one hit its response cap, and one proposed
no change. No edit reached verification. [Validated staffing at 192 tokens](../expanded/results/organization-validated-192-cpu.json)

At 512 tokens per attempt, both arms used the same worker objective,
single-line contract, and judge. Neither submitted a valid edit. The
executive again chose the analyst before repair. Its five calls used
4,844 logical input tokens and 815 output tokens. The single engineer's
three calls used 2,428 logical input tokens and 1,358 output tokens. The
staffed arm generated fewer tokens and consumed 1,873 more tokens when
counting logical input and output together. The backend reported processing
3,743 input tokens for the staffed arm and 1,741 for the single engineer.
[Matched 512-token comparison](../expanded/results/organization-validated-512-cpu.json)

The semantic edit arm uses the same staffing workflow and substitutes the
existing expression catalogue for copied source fragments. The catalogue
contains 12 snapshot-scoped targets on this fixture. Both the single agent
and executive arms passed all three checks on the immediate and repeated
failure controls with scripted expression replacements.
[Expression edit controls](../expanded/results/organization-expression-scripted.json)

With live inference at 192 output tokens per attempt, the single engineer
returned three completed envelopes with invalid Python replacements. The
staffed arm compiled all three patches and ran the public verifier on each.
All three failed public verification and independent acceptance was never
reached. The first two behavioral failures had different fingerprints, so
the exception policy did not request a review before the final attempt.
The staffed arm used 6,154 logical input and 242 output tokens across five
calls. The single engineer used 3,628 input and 173 output tokens across
three calls. The experiment shows a shift from expression failures to
behavioral failures for the staffed arm on this task. It leaves the effect
of the analyst on accepted repairs unresolved. [Live expression comparison](../expanded/results/organization-expression-cpu.json)

## Causal investigation control

The follow-up compares a single engineer with two fixed analyst–engineer
teams. The descriptive analyst explains the components. The causal analyst
cites a snapshot-scoped expression and states what it checks and what the
failing scenario requires. Both teams use the same resident checkpoint,
analyst allocation, worker objective, repair budget, expression catalogue,
and judge. All arms can inspect the public smoke source. Independent
acceptance and regression sources stay outside the prompt.

The runtime checks that a causal finding refers to a current expression and
keeps its claims as a hypothesis. An invalid finding retires the analyst,
removes the dependency, and lets the engineer continue. Engineer retries
receive their last applied proposal and the latest feedback. The previous
expression run submitted the same failing patch twice. This trial records
candidate hashes and skips redundant verification within each arm.

All six scripted trials passed. In the repeated-failure controls the second
proposal reproduced the first candidate and was skipped. A separate
scripted check rejected an out-of-catalogue diagnosis and verified the
engineer's subsequent repair after removing the dependency.
[Scripted diagnosis comparison](../expanded/results/organization-diagnosis-scripted.json)

The live 4B trial used one seed. Each arm sent one distinct patch to the
public verifier and repeated it on both retries. All three patches failed
public verification. The descriptive analyst reached its response cap and
the engineer resumed without a finding. The causal analyst produced a
well-formed hypothesis and described the symptom. Its required rule
restated the existing key check and its target pointed to cancellation.
Line tracing the original public smoke test showed that the selected line
was never reached before the first failed assertion. The trace was a
post-run diagnostic. [Live diagnosis comparison](../expanded/results/organization-diagnosis-cpu.json)

| Arm | Logical input tokens | Output tokens | Duplicate checks skipped |
| --- | ---: | ---: | ---: |
| Single engineer | 4,812 | 181 | 2 |
| Descriptive analyst and engineer | 6,310 | 341 | 2 |
| Causal analyst and engineer | 7,261 | 314 | 2 |

Run the paired experiment with `--diagnosis-trial` and the live profile.
Use `--seed` with a fresh output directory to repeat the comparison with
another shared base seed. Omit the live profile to run the authored response
controls.

The live-worker diagnostic supplies the correct rule in prose through the
same hypothesis channel. The engineer still has to express the rule as a
Python edit. Use `--diagnosis-trial --arm causal-team --authored-diagnosis`
with the live profile. This arm measures what the worker can do with a
known diagnosis and records its distinct evidence type.

The 4B worker given the authored rule selected the affected condition. It
replaced the condition with a list copied from the catalogue. The patch
compiled and failed the public check. Both later replies repeated the same
patch. This diagnostic used three live worker calls and 186 output tokens.
[Authored diagnosis with JSON rows](../expanded/results/organization-authored-diagnosis-cpu.json)

Use `--target-format text` to render the worker's expression catalogue as
plain source references. The target IDs, source snapshot, replacement
schema, and verifier are the same as in the JSON row presentation.

With plain source references and the same authored rule, the worker chose
the affected condition on all three attempts. Every replacement was invalid
Python. The three calls used 4,942 logical input tokens and 153 output
tokens, compared with 5,649 and 186 for the JSON rows. The presentation
changed resource use and the failure stage. Neither authored-diagnosis run
produced a repair that passed the public check. Both used the same model,
task, seed, and response budget. [Authored diagnosis with plain references](../expanded/results/organization-authored-diagnosis-text-cpu.json)

The existing adaptive mutation search found a passing candidate on the
same original fixture with zero inference calls. The public test selected
the candidate, and the independent acceptance and regression checks passed.
This is a deterministic baseline for deciding whether the task requires
staffing. [Deterministic control](../expanded/results/organization-deterministic-control.json)

The initial 192-token runs cover one repair task and one model checkpoint.
They measure expression failures and supervision costs at that cap. No
candidate in the single-line runs reached public verification.

The evidence study preceding this pilot gives another reason for keeping
decisions scoped. A constrained model selected 11 of 13 independent
Lendline citations. The deterministic structural catalogue's first
choices also matched 11, with different errors. Both complete reports
failed independent acceptance. [Lendline citation comparison](../expanded/results/lendline-structural-citations-cpu.json)

For exact reruns, use the runtime revision in each result file. Run the
single-line comparison with `--line-contract --arm single --arm
fixed-supervision --arm exception-only` and the compact staffing trial
with `--line-contract --arm executive`, each in a fresh output directory.
Add `--staffing-choices` to select a validated graph. Use `--worker-tokens`
to vary the repair response limit while retaining three attempts. The
runner adjusts the model deadline and shared token cap accordingly.
Use `--expression-contract` to substitute the existing Python expression
catalogue for `--line-contract`. The catalogue assigns IDs to visible AST
expressions and validates the proposed replacement against the pinned
snapshot. The judge and staffing choices stay the same.

```sh
python research/expanded/organization_probe.py --output /private/path/scripted-organization
python research/expanded/organization_probe.py --output /private/path/live-organization \
  --profile benchmarks/expanded/profiles/lendline-swarm-cpu.json --weights /path/to/weights.gguf
microbench benchmarks/engineering/suite.json --case delayed-retry --evidence mock \
  --strategy adaptive --attempts 1 --output-tokens 192 --seconds 60 --check-seconds 15
```
