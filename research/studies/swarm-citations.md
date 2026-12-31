# Deterministic competence and swarm judgment

A deterministic solution establishes a competence floor on that task.
It shows what the apparatus can do by itself. Scripted inputs test a
different property, whether tools, contracts, and coordination execute a
valid decision. Fresh inference can earn credit for additional correct
work above that floor. A regression against the floor is a loss attributable
to the tested system. This separates measurements of the apparatus from
measurements of the model operating through it. Verified deterministic
solutions still count in the product's end-to-end completion rate. The
model contribution is reported separately.

## Lendline citation comparison

This is a small-team experiment with three specialists and an optional
adjudicator. For larger populations and peer-interaction controls, see
the [swarm scaling review](swarm-scaling.md).

The experiment focuses on 13 source citations on an existing development
fixture. All arms share the same authored purpose fields from the public
brief, the same execution-derived boundaries and trace, and the same
deterministic entry citation. The source candidate catalogue is generated
from public source. Live reviewers see shuffled candidate IDs and source
excerpts. Independent role answers are available only to post-run scoring.

| Arm | Responsibility for source judgment |
| --- | --- |
| Deterministic floor | Use the highest-ranked source for every role. |
| Single reviewer | One virtual agent chooses for all 13 roles. |
| Swarm | Three specialists choose for separate groups. Two specialists cover dispatch. A fourth agent adjudicates only if their choices differ. The runtime assembles the agreed choices. |

Both live arms have a 512-output-token allowance and a 420-second inference
window. All prompts use the same repository, catalogue, excerpts, and
output contract. The swarm changes which evidence each inference sees
and adds an overlap and review rule. The result measures these changes as
a bundle. Missing or unresolved choices use the deterministic floor and
are counted. The code records improved and lost roles separately from
full-report acceptance. A correct role that the floor already found
does not increase the model's measured contribution.

The scripted control deliberately supplies a disagreement. It checks that
the kernel can dispatch the reviewer, resolve the conflict, and submit a
report that passes all independent checks. The deterministic floor and
scripted control both require zero live calls. Qwen3 4B and 8B are compared
within a family and use the same runtime settings and fixture. This is an
exploratory comparison of a supplied-decomposition swarm on one task and
seed. The full held-out and larger-model comparisons remain separate.

## Results

| Arm | Accepted citations | Live calls | Processed input tokens | Generated tokens | Inference and coordination seconds |
| --- | ---: | ---: | ---: | ---: | ---: |
| Deterministic floor | 11/13 | 0 | 0 | 0 | — |
| Scripted single and scripted swarm | 13/13 each | 0 | 0 | 0 | — |
| Qwen3 4B single | 9/13 | 1 | 3,494 | 110 | 127.5 |
| Qwen3 4B swarm | 9/13 | 3 | 4,871 | 131 | 126.2 |
| Qwen3 8B single | 9/13 | 1 | 3,494 | 94 | 177.1 |
| Qwen3 8B swarm | 8/13 | 3 | 4,871 | 99 | 202.5 |

Both scripted arms passed the independent acceptance and regression checks.
The injected dispatch disagreement reached the reviewer and was resolved.
The deterministic floor and all four live arms passed public verification
and regression, and failed independent acceptance. All live replies met
their typed choice contracts and every requested role received a model
choice. Both model sizes corrected the floor's ordering and projection
citations. Each live arm replaced at least four previously correct ones.

Neither live swarm disagreed on its overlapping dispatch role. The 8B
specialists agreed on an incorrect citation, so disagreement-based
adjudication did not activate. The swarms processed 39% more input tokens
than their single-reviewer controls. The 4B swarm matched the 8B single
reviewer's citation score and used a different distribution of source
choices. Neither recovered the floor's overall score. Server peak RSS
was 3.62 GiB for 4B and 5.98 GiB for 8B. [CPU results and replay controls](../expanded/results/lendline-swarm-citations-cpu.json)

## Evidence review of archived proposals

The follow-up freezes each prior swarm's proposals and the deterministic
citations they would replace. A zero-inference control checks which
proposals ran during the public scenarios. A stronger control requires an
observed distinction from the incumbent, such as execution in a different
scenario or participation in an audited effect on a separate call stack.
The trace retains relative source names and caller chains without call
arguments or file contents. It covers the existing public observation plan
plus dashboard, handoff, and successful projection commands.

The live comparison gives one reviewer the same source declarations,
choices, seed, and budget twice. The second review also receives the public
trace. The runtime evaluates both outputs and a third result that applies
the observed-distinction gate to the trace review's decisions. The third
result reuses the second review. This study measures the incremental cost
and benefit of reviewing archived work. The original live swarm scores and
call budgets remain in their published report.

| Frozen swarm proposals | 4B | 8B |
| --- | ---: | ---: |
| Archived swarm | 9/13 | 8/13 |
| Keep proposals seen anywhere in the trace | 9/13 | 8/13 |
| Require an observed distinction | 10/13 | 12/13 |
| Fresh 4B review using source | 11/13 | 11/13 |
| Fresh 4B review using source and trace | 11/13 | 11/13 |

The same 4B reviewer evaluated both proposal sets. All four review replies
met their contract. The trace review accepted no changes in either run.
It preserved the 11/13 floor and missed changes that the archived swarm
had found. The distinction gate applied to the trace review therefore had
no additional effect. The richer prompts increased logical input tokens
from 2,065 to 3,448 and from 2,088 to 3,370. No arm passed independent
acceptance. [Paired review results](../expanded/results/lendline-swarm-evidence-review-cpu.json)

The zero-new-inference distinction gate kept both correct changes from
the 8B proposals while retaining one incorrect one. The remaining error
cited `Envelope` for normalization. The trace observed its class definition
during import. That observation supplied weaker evidence than an invocation
of a function that constructs an envelope.

### Invocation audit

A post-run diagnostic separated function invocations from class and module
definition frames in the Python profiler. It kept the same archived
proposals, public workload, and judge, and required an actual invocation
when using execution as evidence for a replacement. A small independent
control exercises the distinction on a class imported alongside a publisher.

The invocation gate allowed both correct 8B proposals and retained every
correct floor citation. That report scored 13/13 and passed public,
independent acceptance, and regression checks. The same gate brought the
4B proposals to 11/13. It kept both useful changes and two wrong ones.
Actual invocation establishes that code ran. Direct responsibility for a
role remains a separate question. The diagnostic was designed after
identifying the import-frame error and reused the old model proposals with
zero new inference. [Invocation audit results](../expanded/results/lendline-swarm-invocation-audit.json)

```sh
python research/expanded/swarm_evidence_review.py --previous /private/lendline-qwen3-4b \
  --state /private/lendline-review-controls
python research/expanded/swarm_evidence_review.py --previous /private/lendline-qwen3-4b \
  --state /private/lendline-review-qwen3-4b \
  --profile benchmarks/expanded/profiles/swarm-citations-qwen3-4b.json --weights /path/to/weights.gguf
```

## Reproduce

```sh
python research/expanded/swarm_citations.py --mode floor --state /private/lendline-floor
python research/expanded/swarm_citations.py --mode scripted --state /private/lendline-scripted

llama-server -m /path/to/model.gguf --alias qwen3-4b --port 18082 \
  -ngl 0 -t 2 -c 8192 -np 1 --reasoning off --cache-ram 0 --no-cache-prompt --no-repack

python research/expanded/swarm_citations.py --mode live --state /private/lendline-qwen3-4b \
  --profile benchmarks/expanded/profiles/swarm-citations-qwen3-4b.json --weights /path/to/model.gguf
```

Repeat with the `qwen3-8b` alias and profile in a new state directory. Each
live profile pins the GGUF digest and backend settings. The kernel journals
requests and keeps returned usage separate from unreturned measurements.
