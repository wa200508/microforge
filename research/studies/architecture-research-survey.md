# MicroForge architectures and comparable research

December 26, 2026. The survey uses MicroForge workflow evidence through `598ae44`, completed local CPU journals, and the model-structure and serving audit from `ad83ac5`. External figures are the authors' measurements. Each belongs to its stated benchmark split, checkpoint, tools, and inference budget. [Model structure and compression review](model-structure-and-compression.md)

## Status of the five original architectures

| Architecture | Where MicroForge stands |
| --- | --- |
| **1. Conventional single agent** | The local CLI is working, and the shell experiment can inspect, edit, and test repositories in isolated workspaces. On the newer attrs and Click cases, the matched Qwen3.5-4B and Qwen3-8B shell runs produced zero accepted repairs in four trials. One of the 4B trials reached the tool-turn cap and the other hit the backend context limit. The 8B attrs run used all 8,192 generated tokens and wrote only virtual environment metadata. On Click it stopped with no file changes. This is one seed and two public tasks. [Local CLI](https://github.com/wa200508/microforge/blob/598ae44/README.md) · [Capability experiment](https://github.com/wa200508/microforge/blob/598ae44/research/counterexample-relay.md) |
| **2. Hybrid neural-symbolic single agent** | This is the strongest development line so far. Declarative operations plus Qwen3.5-4B passed all nine original tasks at two fresh seeds under one frozen configuration. Two tasks used zero inference and the suite informed the tooling. A fresh 4B repair on the Rill graph workload passed independent checks with 218 generated tokens after the runtime fixed edit transport. Transfer remains weak. The matched cross-family editing panel passed 0 of 18 trials. In the first upstream briefing test, retrieval led the model straight to the relevant attrs file, and it still used its ten tool calls inspecting. Both attrs and Click briefing drafts failed acceptance. [Nine-task results](https://github.com/wa200508/microforge/blob/598ae44/research/engineering-cycle/README.md#repeatability-result) · [Rill result](https://github.com/wa200508/microforge/blob/598ae44/research/expanded/results/rill-module-normalized-cpu.json) · [Transfer study](https://github.com/wa200508/microforge/blob/598ae44/research/model-transfer.md) · [Briefing study](https://github.com/wa200508/microforge/blob/598ae44/research/counterexample-relay.md#deterministic-repository-briefing) |
| **3. Independent candidate generation and verification** | The CLI can generate isolated, seeded candidates and verify them. In a focused SQLite run, two live candidates made different API errors and a third request hit the deadline. They produced zero accepted patches. The queue allocation experiment separately showed that splitting an allowance can cut off an otherwise correct first proposal. There is a functioning candidate mechanism, with its incremental yield at equal total cost still an open question. [Candidate experiment](https://github.com/wa200508/microforge/blob/598ae44/research/engineering-cycle/README.md) · [Allocation comparison](https://github.com/wa200508/microforge/blob/598ae44/research/larger-branch-review.md#matched-cpu-allocation-pilot) |
| **4. Hierarchical multi-agent task decomposition** | The kernel demonstrated 100 mock dispatches and two-agent live integration. Workshop's live implementation stopped after the first component was activated. On Lendline, one reviewer and three specialists both passed with the same invocation gate, with one and three calls respectively. In the first live counterexample handoff on attrs, both reviewers supplied zero admissible probes and neither revision changed the source. We have component orchestration and integration apparatus. Repeatable end-to-end gains from decomposition are still open. [Kernel and Workshop](https://github.com/wa200508/microforge/blob/598ae44/research/swarm-scaling.md#what-microforge-has-measured) · [Citation comparison](https://github.com/wa200508/microforge/blob/598ae44/research/recheck-campaign.md#fresh-cpu-results) · [Attrs handoff](https://github.com/wa200508/microforge/blob/598ae44/research/expanded/results/counterexample-relay-attrs-cpu.json) |
| **5. Adaptive virtual-agent orchestration** | Persistent assignments, scoped knowledge, evidence-triggered escalation, and scripted organization controls work. The local deterministic search repaired the organization pilot's fixture with zero inference. The recorded live supervisory arms did not establish an independent gain. In the peer-memory experiment, groups of 16 and 32 covered more Lendline topics than groups of eight at 64 total turns, and all 16 arms failed full acceptance. This leaves adaptive allocation and peer evidence reuse open beyond the tested communication policy. [Organization experiments](https://github.com/wa200508/microforge/blob/598ae44/research/adaptive-organization.md) · [Overnight scaling results](https://github.com/wa200508/microforge/blob/598ae44/research/overnight-cpu.md) |

### Newly completed local capability runs

The review found these outcomes in the saved CPU journals. The direct arms used seed 29, an 8,192-token aggregate generation allowance, up to 24 calls, a 3,000-second deadline, and a 16,384-token server context. The draft source and independent judges were the same for each model on each task. Smoke and regression passed in all four trials. Independent acceptance failed in all four.

| Model | Task | Requested calls | End of recorded run | Candidate changes |
| --- | --- | ---: | --- | --- |
| Qwen3.5-4B | attrs | 24 | Tool-turn allowance exhausted after 3,809 generated tokens | Zero |
| Qwen3.5-4B | Click | 18 | Backend rejected a 16,999-token request against a 16,384-token context | Zero |
| Qwen3-8B | attrs | 15 | Reached the 8,192-token generation allowance | Two virtual environment metadata files |
| Qwen3-8B | Click | 7 | Normal stop after 4,073 generated tokens | Zero |

The CPU records include both direct runs and both completed briefing
drafts. For the rejected 4B Click request, the total usage fields remain
unknown. The 17 returned responses account for 14,979 processed input
tokens and 1,011 generated tokens. The comparison changes both parameter
count and model generation. [CPU records](../expanded/results/upstream-shell-capability-cpu.json) · [Experiment and commands](counterexample-relay.md)

## Comparable GitHub projects and published work

### The single-agent and hybrid routes

- **SWE-agent and mini-SWE-agent.** The NeurIPS 2024 SWE-agent paper directly ablated repository navigation, editing, and history with GPT-4 Turbo on SWE-bench Lite. Its agent-oriented interface achieved 18.0% versus 11.0% with an ordinary shell. In the interface ablations, summarized search scored 18.0% versus 12.0% for one-result-at-a-time search, and keeping the last five observations scored 18.0% versus 15.0% for full history. These are useful comparisons for MicroForge's read loops and Click context failure. The same team's mini-SWE-agent publishes a runnable minimal shell harness and model-specific benchmark scores. Use it as an external control for a checkpoint's ordinary tool competence. [SWE-agent code](https://github.com/SWE-agent/SWE-agent) · [Paper, Table 3 and §5.1](https://arxiv.org/html/2405.15793#S5.SS1) · [Mini-SWE-agent code](https://github.com/SWE-agent/mini-swe-agent) · [Local models guide](https://mini-swe-agent.com/latest/models/local_models/)
- **Agentless.** Its fixed workflow localizes a fault, generates candidate edits and reproduction tests, and filters or ranks patches. The paper reports GPT-4o results of 96/300 on SWE-bench Lite and 194/500 on Verified, or 32.0% and 38.8%. The authors also identified benchmark descriptions that leaked the patch or lacked necessary information. This provides a concrete hybrid control for MicroForge. Give the model a compact localization result, spend the next stage on implementation, and leave the independent judge outside the patch selector. The published scores use a hosted checkpoint. [Code](https://github.com/OpenAutoCoder/Agentless) · [Paper, §§3, 4, and 6.3](https://arxiv.org/html/2407.01489)
- **SWE-AGILE.** The ACL 2026 Findings study combines a bounded window of detailed reasoning with older digests. Its Qwen3-8B panel reports 15.83% on SWE-bench Verified for its base control, 21.45% with its supervised training, and 24.05% with its supervised and reinforcement-learning setup. In the base inference comparison, retaining full reasoning history scored 12.42%, below the current-step-only control. Training and context policy both enter the positive result. For MicroForge, durable workspace state, a short record of commands and results, and bounded recent observations offer a testable apparatus change before any new training. [Code](https://github.com/KDEGroup/SWE-AGILE) · [Peer-reviewed paper](https://aclanthology.org/2026.findings-acl.868/) · [Tables 1–2](https://arxiv.org/html/2604.11716#S3.SS3)

### Candidate search, hierarchy, and adaptive collaboration

- **SWE-Search.** The ICLR 2025 study saves candidate states and uses Monte Carlo tree search with model feedback to expand and rank branches. On SWE-bench Lite, GPT-4o rose from 25.7% to 31.0% and GPT-4o-mini from 13.0% to 17.0% versus the matched Moatless-Adapted backbones. The paper caps search at 100 iterations. A 3–8B CPU replication would test a different operating point. MicroForge can test whether a cheap two-branch search helps once one trajectory can reach a patch. Count distinct patches, the best candidate's independently judged success, and the selected candidate's success. Keep the selection judge separate. [Code](https://github.com/aorwall/moatless-tree-search) · [Paper, Table 1](https://arxiv.org/html/2410.20285#S4)
- **MASAI.** It divides repair into test reproduction, localization, edit, and ranking responsibilities, with five modules. The authors report 28.33% on the 300-issue SWE-bench Lite set. It offers a concrete supplied decomposition to compare with an independent review handoff. Test modules against a strong single workflow with the same public tools and measured budget before assigning credit to delegation. [Code](https://github.com/masai-dev-agent/masai) · [Paper](https://arxiv.org/abs/2406.11638)
- **AOrchestra.** It lets a central policy choose each worker's task, context, tools, and model on demand. Table 1 reports 82% pass@1 on its randomly sampled 100-task SWE-bench Verified evaluation with Gemini-3-Flash for the coordinator and worker, versus 64% for its same-model ReAct baseline and 56% for its same-model mini-SWE baseline. These are the paper's evaluation settings and hosted-model results. The closest MicroForge hypothesis is whether evidence-triggered delegation improves a specific stage after a worker has demonstrated basic capability. [Code](https://github.com/FoundationAgents/AOrchestra) · [Paper, §§4.1–4.3](https://arxiv.org/html/2602.03786#S4)
- **ScaleMAS.** This preprint uses a persistent searchable message store. Agents pull a bounded number of linked notes when they need them. At four Qwen3.5-9B agents, its table reports 80.0% with shared memory and 71.6% with author-private memory on the first 100 SWE-bench Verified tasks. Its software curve levels off after eight workers. The paper's 128-worker headline includes other tasks. It also reports roughly 15.3 million inference tokens per SWE example for the four-agent 80% arm. The useful replication is bounded pull of source or test evidence, with private memory as the ablation and total processed input counted. The author site and paper describe the system and name its mini-SWE-agent base. A public standalone ScaleMAS implementation was unverified in this survey. [Paper, §§3.2–3.5 and Table 2](https://arxiv.org/html/2610.16120v1) · [Author's project notes](https://zhentingqi.github.io/blogs/ScaleMAS/)
- **EvoMAC and Darwin Gödel Machine.** EvoMAC uses execution feedback to revise collaboration on requirement-driven software generation and reports gains on its software benchmark and HumanEval. Its companion repository provides code and data for rSDE-Bench. The DGM separately evolved its own harness and reported 20% to 50% on a 200-task SWE-bench Verified subset that included the earlier selection tasks. An independent follow-up released preregistrations, code, and per-task data. It found that the published evolved harness underperformed the original on fresh SWE tasks when rerun with Sonnet 4.5, a different checkpoint from the original Sonnet 3.5 evaluation. The transferable lesson is to freeze organizational policies on tasks outside the search loop and include simple changes to editing and output allowance as controls. [EvoMAC companion code](https://github.com/yuzhu-cai/rSDE-Bench) · [ICLR paper](https://proceedings.iclr.cc/paper_files/paper/2025/hash/39af4f2f9399122a14ccf95e2d2e7122-Abstract-Conference.html) · [DGM code](https://github.com/jennyzzt/dgm) · [DGM report](https://arxiv.org/abs/2505.22954) · [Independent follow-up and artifacts](https://github.com/tejasvi/self-improving-agents-textbook-baselines) · [Follow-up paper](https://doi.org/10.5281/zenodo.23720889)

### Model capability closest to MicroForge's hardware target

- **OpenFrogNano-4B** is the closest checkpoint comparison. The authors post-trained Qwen3.5-4B through three rounds of executable-test reinforcement learning on 794 repository tasks. Under the same Hermes-based harness as their base control, Verified rose from 40.73% to 61.33% avg@3 and Pro V2 from 31.93% to 51.61% avg@3. Avg@3 is the mean success rate across three attempts, with an independent verdict for each attempt. The evaluation used a 128K context, up to 150 turns, and up to 8,192 output tokens **per turn**. The authors selected checkpoints on a 200-task subset of Verified and held Pro V2 out of checkpoint selection. The paper reports 5,330 H20 GPU-hours for the released lineage. It releases the model, task data, training source, and the execution harness, making a same-budget evaluation of the released weights cheaper than recreating the training. [Hermes runtime](https://github.com/Tiiny-AI/OpenFrogNano-Hermes) · [RL code](https://github.com/Tiiny-AI/OpenFrogNano-RL) · [Model card](https://huggingface.co/Tiiny/OpenFrogNano-4B) · [December 2026 preprint, §§3, 4, and 6](https://arxiv.org/html/2612.14924v1)
- **SWE-Dev** gives a published size comparison within a single research program. With its OpenHands-based workflow and post-trained checkpoints, the authors report 23.4% for 7B and 36.6% for 32B on SWE-bench Verified. The training pipeline builds executable tests, and the paper studies inference scaling separately. The open weights and harness make the 7B model a relevant alternate among coding-trained references. The published setup has a measurable gap between the two sizes. [Code and weights](https://github.com/THUDM/SWE-Dev) · [Paper](https://arxiv.org/abs/2506.07636)
- **Terminus-4B** tests a different small-model role. The post-trained Qwen3-4B worker handles terminal execution under a frontier-model parent. Microsoft reports up to about 30% fewer **parent-agent** tokens at similar task scores in its settings, including SWE-bench Pro and an internal C# benchmark. This measures delegation to a small specialist. A local replication should charge both models and their preparation before claiming a system-wide savings. [Microsoft research report](https://www.microsoft.com/en-us/research/publication/terminus-4b-can-a-smaller-model-replace-frontier-llms-at-agentic-execution-tasks/) · [Preprint](https://arxiv.org/abs/2605.03195)

## Shared evaluation plan

The serving audit gives two reasons to qualify the workflow and the
checkpoint together. MLP matrices account for roughly 66–77% of
parameters in the deployed Qwen3 models. That gives structural
compression a concrete target. At 32,768 tokens the calculated F16 KV
capacity for one sequence is 4.5 GiB for both the 4B and 8B models, and
8 GiB for the 32B model. These are capacity estimates. The audit and the
4B Click context rejection motivate measuring a bounded history policy
alongside any change to stored weights. [Tensor audit and KV calculation](model-structure-and-compression.md)

1. **Qualify a capable reference.** Verify checkpoint and quantization
   provenance, native tool calls, and ordinary edits on a small,
   independently judged development panel. Compare Qwen3.5-4B and
   OpenFrogNano-4B first in the published harness where feasible, then
   with the same quantization format, tools, and budgets in a compact
   harness. Include a tool-equipped 30–32B reference when available.
   Record which checkpoints can finish real repairs and the full cost
   of each trial. [OpenFrogNano methods](https://arxiv.org/html/2612.14924v1) · [Parent qualification](model-structure-and-compression.md#a-concrete-next-research-design)
2. **Test the tool primitives with fixed weights.** Compare the same
   checkpoint using an ordinary shell and bounded symbol search, line
   reads, exact edits with syntax feedback, and recent observations.
   Measure independent acceptance, time to first edit, repeated reads,
   processed input, and context failures. This can expose a workflow
   gain that applies to both the parent and a future compressed model.
   [SWE-agent interface ablations](https://arxiv.org/html/2405.15793#S5.SS1) · [Local CPU records](../expanded/results/upstream-shell-capability-cpu.json)
   The [tool-training extension](../plans/tool-training-extension.md) then
   separates interface effects from learned familiarity using matched
   adaptation controls, training-dose sweeps, and transfer across tool sets.
3. **Test compression with a frozen workflow.** From a parent that meets
   the agreed quality gate, compare the original, the compressed model
   before and after recovery training, and a native smaller model at
   comparable weight bytes. Treat cache precision and context length as
   serving variables. Measure weight bytes, peak RAM and VRAM, prefill,
   decode, and end-to-end time under documented hardware and offload
   settings. Account for recovery training and failures. [Compression design](model-structure-and-compression.md#a-concrete-next-research-design)
4. **Make an extra worker earn its budget with distinct executable evidence.**
   Compare iterative repair, isolated candidates, and shared evidence
   at the same total allowance with a checkpoint that has demonstrated
   basic repair competence. Track whether a peer produced evidence that
   changed the selected patch, and judge the finished patch independently.
   Use a private-memory control and record where the effect transfers.
   [Peer-memory ablation precedent](https://arxiv.org/html/2610.16120v1) · [Local handoff experiment](counterexample-relay.md)

Use the same acceptance and regression rules across comparable arms.
Keep training and calibration on disjoint tasks from the evaluation,
freeze the chosen configurations before owner-held testing, and report
end-to-end resource costs alongside correctness. The held-out protocol
defines the larger-model comparison. [Held-out evaluation protocol](../evaluation-protocol.md)
