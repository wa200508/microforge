# Agent populations and collective problem-solving

MicroForge has tested small-team collaboration and 100-agent scheduler
capacity. The open research question is whether a larger live population
solves more of a task because agents discover, reuse, challenge, and revise
one another's intermediate work. A population count alone cannot measure
that effect.

## What MicroForge has measured

| Experiment | Population and activity | Evidence |
| --- | --- | --- |
| Kernel load | 100 registered, 100 dispatched through a serial mock backend. A separate live run dispatched two of 100. | Scheduler capacity and two-agent integration. [Mock load](../results/kernel-mock-100-active.json) · [Live integration](../results/kernel-cpu-qwen4.json) |
| Workshop implementation | 100 registered, three activated with authored mock replies. The live trials activated one of three before implementation stopped. | Registration, integration checks, and an incomplete live implementation. [Mock control](../expanded/results/workshop-swarm-mock-100.json) · [Live run](../expanded/results/workshop-swarm-cpu-blocks.json) |
| Lendline comprehension | Five live specialists dispatched. Four completed their replies, and synthesis could not run. A diagnostic added two fresh calls using the prior work and failed independent acceptance. | A small team with directed assignments and synthesis. [Initial run](../expanded/results/lendline-swarm-cpu.json) · [Diagnostic continuation](../expanded/results/lendline-boundary-continuation-cpu.json) |
| Lendline fresh invocation gate | Three specialist calls with Qwen3 4B, four including adjudication with Qwen3 8B. Single reviewer and specialist team tied on gated acceptance at each checkpoint. | A small-team control. [Fresh gate comparison](capability-campaign.md#fresh-cpu-results) |

These experiments leave the performance curve for larger interacting
populations open. In new experiment reports, use *small team* for the
existing specialist and adjudication controls. Record registered,
activated, completing, and contributing agents as separate counts.

## What the literature measured

| Study | Population and scaling result | Scope |
| --- | --- | --- |
| ScaleMAS | With Qwen3.5-9B, performance on the first 100 SWE-bench Verified instances leveled off after eight agents. The theorem-proving curve made most of its gains by 16 and then flattened. Synthetic document contradiction detection kept improving through 128, reaching 50.9% recall. | The 128-agent sweep covered the latter two workloads. The contradiction score gives credit for finding the edited snippet and carries no false-positive penalty. [ScaleMAS, §§3.3–3.5 and Appendix C.3](https://arxiv.org/html/2610.16120v1) |
| Anthropic's internal scaling tests | Teams of 10, 30, and 100 had equal total agent-hours on 14 tasks. Averaged across those tests, the 100-agent team reached 95% of its final score about 10 times sooner than the 10-agent team, using about 1.14 times the output tokens to reach that score. | An internal technical report on concurrent Claude Fable 5.2 teams. Speed at a fixed score and quality at a fixed budget are separate outcomes. [Anthropic, Figs. 10–11](https://www.anthropic.com/institute/scaling-agents) |
| Multi-agent Scaling Across Disjunctive and Compensatory Tasks | With 13 open-weight models and up to 30 agents, larger teams were 5–20 percentage points more likely to contain a correct answer on the tested question-answering tasks. Plurality voting recovered little of that gain, and revision helped about as much with one peer as with 29. | A preprint using math and question-answering tasks. The gap between having a good candidate and selecting one motivates executable verification. [Multi-agent Scaling](https://arxiv.org/html/2609.31563v1) |
| Drop the Hierarchy and Roles | The 64-to-256-agent sweep found no statistically significant difference in judged quality on simple tasks. About 45% of the 256-agent population abstained. | Preprint results on its own GPT-4.1-mini workload with model-judged answers. The activated population is distinct from the configured population. [Drop the Hierarchy and Roles, Table VI and limitations](https://arxiv.org/html/2603.28990v1) |

ScaleMAS tests peer influence directly. In its four-agent SWE-bench
arm, shared searchable memory scored 80.0%, versus 71.6% with the same
memory partitioned by author. On its search benchmark, the share of
correct answers citing evidence found by a peer and never opened by the
answering agent rose from 9% at two agents to 24% at eight. The paper's
bounded retrieval, persistent notes, and source links let agents choose
when to act on peer work. That is a measurable form of the loose interplay
MicroForge should investigate. The study is a preprint and uses a larger
checkpoint than our 4B experiments. [ScaleMAS, §§3.4–3.5 and Table 2](https://arxiv.org/html/2610.16120v1)

Results from people support testing the timing of communication. In a
randomized traveling-salesperson experiment, three-person groups with
intermittent access to one another's solutions retained exploration
similar to isolated groups and mean performance similar to continuously
connected groups. This provides a reason to test stretches of independent
work between exchanges in MicroForge. Its effect on local models remains
an experimental question. [Bernstein, Shore and Lazer, PNAS](https://doi.org/10.1073/pnas.1802407115)

## Experiment design for MicroForge

The current 32-worker comparison is one population operating point, not a
measured population curve. Quality versus population at fixed total compute
and quality versus population at fixed per-worker compute are distinct
questions. The [project standard](../measurement-policy.md) and
[register](../measurement-register.json) also separate rounds, visibility,
memory retrieval, inference concurrency and actual agent activity. Binary
visibility contrasts do not imply a numeric response shape or an optimum.

Use existing tasks with multiple plausible lines of investigation, such
as architecture reconstruction on the larger repository variants and
crash-recovery debugging across several interruption boundaries.
Include a tightly coupled repair as a comparison. Freeze task versions,
the public tools and verification rules, and the independent judges.
Keep the judge outside each agent's available context. Use the same
artifact selection budget across comparable arms.

1. **Sweep active populations.** Include 1, 4, 8, 16, and 32 live
   agents. The first campaign should reach 32 agents with enough budget
   for agents to revisit their work. Run 64 and 100 as follow-up scale
   points on tasks that still have unresolved work at 32. Repeat across
   different seeds and at least two model families where suitable local
   checkpoints are available. Include an 8–9B model as a capability
   comparison. Keep one resident model and one inference slot for the
   first quality comparison.
2. **Vary access to peers at the same population.** Compare a single
   iterative agent, independent workers with private notes, specialists
   with fixed assignments, and workers with searchable shared notes.
   Give shared-note workers a common objective and room to choose their
   own investigations. Let them publish evidence, request missing
   checks, and revise or challenge claims. Test immediate visibility
   against intermittent visibility at a fixed larger population. Keep
   per-read context bounded and retain original evidence and provenance.
3. **Separate capability from cost.** First give every population
   enough inference to produce and revisit work, with a single-agent
   control that can use the full allowance for a complete proposal.
   Record per-turn caps, valid and incomplete work, and whether successful
   parts combine into a passing artifact. Record note-protocol admission
   separately from failed engineering outcomes, and give the single-agent
   control enough turns to cover the task. Compare fixed total inference
   and fixed per-worker inference as separate population curves. Charge
   prompt processing and generated tokens for successes and failures.
   Measure fixed wall-clock and backend concurrency separately. A gain
   from time-sharing one model measures a different effect from speedup
   with parallel workers. [Budget-allocation evidence](../archive/studies/larger-branch-review.md)
4. **Trace contributions to independently verified outcomes.** Record
   who originated a useful finding, who read or challenged it, and which
   later artifact used it. Compare the rate of verified outcomes against
   private-note and single-agent controls, and track duplicated work,
   error propagation, context costs, and time to verified progress.
   Count completion of publicly visible checks separately from independent
   acceptance. A communication advantage should recur across tasks and
   seeds and survive comparison at the same total inference budget.

Publish the entire performance curve, including failures and plateaus.
Keep development evidence separate from independently authored held-out
experiments. The [32-agent peer memory experiment](swarm-peers.md) is
the first implementation of the visibility comparison. The full
population sweep and held-out comparisons remain future work.
