# Research program

All empirical comparisons follow the
[project measurement standard](measurement-policy.md). The
[study register](measurement-register.json) records each direction's bounded
observations, unsupported broader claims, controls and next measurements.
Resource sweeps, categorical interventions and held-out transfer answer
different questions; a few operating points do not identify a response law.

The [model structure and compression review](model-structure-and-compression.md) traces the deployed server, inspects local tensor layouts, and maps matrix, embedding, attention-cache, and distillation research to concrete compression experiments.

The [architecture research survey](architecture-research-survey.md) reviews
the five original agent designs, compares them with published projects,
and links workflow and compression proposals through a shared evaluation plan.

The [tool training and challenge evaluation extension](tool-training-and-evaluation.md)
compares input/output tool sets before and after adaptation, specifies
training-dose and transfer controls, and maps the OxCoder-9B challenge list
to a staged checkpoint evaluation plan.

The [tool–model research program](tool-model-research-plan.md) is the
controlling next-phase plan: analyze the current campaign first, then test
tool representations, learned familiarity, external operations, training
doses, transfer, inference allocation, and conditional analog deployment.
Its dependency plan and read-only checker keep future live work behind
the analysis and recovery prerequisites.

The [expanded benchmark research](expanded/README.md) covers scientific
translation and the workflow for owner-controlled held-out evaluation.
The [adaptive organization study](adaptive-organization.md) compares
staffing, blackboard authority, and management by exception on an existing
engineering task.
The [model transfer study](model-transfer.md) summarizes what the initial
experiments showed and defines a matched comparison across model families
and sizes.
The [larger-branch review](larger-branch-review.md) links the deployment
evidence and tests how its budget-allocation findings transfer to a 4B
CPU workflow.
The [recheck campaign](recheck-campaign.md) audits earlier measurements
and reruns the controls and a fresh CPU panel from one resumable command.
The [swarm citation study](swarm-citations.md) separates deterministic
competence, scripted apparatus checks, and live distributed judgment.
The [swarm scaling review](swarm-scaling.md) audits live populations,
reviews published scaling curves, and specifies peer-interaction controls.
The [capability campaign](capability-campaign.md) starts with permissive
local references and fresh generation under the frozen evidence gate.
The [executable handoff study](counterexample-relay.md) compares
self-review with a fresh investigator on independently judged repairs.
The [causal collaboration study](causal-collaboration.md) compares an
independent investigator with single-reviewer evidence controls.
The [prediction study](prediction-study.md) evaluates model predictions
as inputs to deterministic probe selection and diagnosis.
The [executable prediction study](rule-predictions.md) compares direct
predictions with reusable rules on changed probe inputs.
The [Spread repair study](spread-repair-study.md) compares candidate
revisions with and without measured numerical counterexamples.
The [call binding study](call-binding-study.md) compares a model's
library choices with enumeration guided by public tests.
The [Gemma engineering screen](gemma-engineering-screen.md) tests the local
checkpoint on debugging and documented API integration across two seeds.
The [overnight campaign](overnight/README.md) queues a deadline-bounded
extension across seeds, workflows, token budgets and library-call controls.
The [token-budget curve proposal](token-budget-curves.md) separates
per-completion ceilings from aggregate inference allocation and defines
the next measurements needed beyond the two-cap screen.
The [daytime omnibus](daytime-omnibus.md) implements the next development
sweeps in a frozen queue with automatic simulation recovery by 18:00 Eastern.
The [overnight follow-up](overnight-followup.md) records the daytime outcomes,
the missed recovery deadline and repair, and a new paired edit-format sweep
alongside unfinished allocation and population treatments.

## Historical CPU smoke experiment

The remainder of this page describes the early six-fixture CPU screen,
not the scope or current hardware of every study linked above. Each strategy
gets one attempt, a 1,200-character repository context limit, at most 512
generated tokens per task, and seed 0. Baseline orders files by path. Hybrid
ranks by task terms with the same editor and verifier. The `parse` fixture
exercises ranking under truncation. Independent acceptance, compilation and
regression score emitted candidates.

The CPU machine was Linux x86-64 with an AMD EPYC 9V74, three visible vCPUs, a two-core cgroup quota and an 8 GiB cgroup memory limit. The inference server was llama.cpp b13146 (commit `ade310008`), using three threads, zero GPU layers, a 4,096-token context and one server slot. Runs were sequential by strategy on the same server process for each model. Backend prompt cache state was not reset between cases and server startup time is excluded. Other development commands also ran on this machine. Treat elapsed times as descriptive.

| Model | GGUF repository revision | SHA-256 |
| --- | --- | --- |
| Qwen2.5-Coder 1.5B Instruct Q4_K_M | `Qwen/Qwen2.5-Coder-1.5B-Instruct-GGUF@f86cb2c1fa58255f8052cc32aeede1b7482d4361` | `cc324af070c2ecbfd324a30884d2f951a7ff756aba85cb811a6ec436933bb046` |
| Qwen3 4B Q4_K_M | `Qwen/Qwen3-4B-GGUF@bc640142c66e1fdd12af0bd68f40445458f3869b` | `7485fe6f11af29433bc51cab58009521f205840f5b4ae3a32fa7f92e8534fdf5` |

The llama.cpp Linux CPU release archive `llama-b13146-bin-ubuntu-x64.tar.gz` had SHA-256 `804a500dba2cd0096970128fa826a8ba9b60c614ec190407d6ca520183aa9dda`. Model weights and server binaries are obtained separately.

## Results

| CPU model | Strategy | Passed | Regressions / checked | Logical input tokens | Prompt tokens actually evaluated | Output tokens | Total seconds |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Qwen2.5-Coder 1.5B | Baseline | 1/6 | 0/3 | 1,182 | 307 | 488 | 30.67 |
| Qwen2.5-Coder 1.5B | Hybrid | 1/6 | 1/3 | 1,185 | 354 | 560 | 32.87 |
| Qwen3 4B | Baseline | 4/6 | 0/5 | 1,206 | 681 | 561 | 105.06 |
| Qwen3 4B | Hybrid | 4/6 | 0/6 | 1,209 | 348 | 562 | 89.44 |

Ranking exposed the target file on the truncated `parse` fixture. With 4B, it changed the failure from an invalid anchor to a valid edit that failed acceptance. Both strategies solved the same cases for each model. A broader task set and controlled cache resets are needed to estimate the effect of ranking.

Logical input counts come from the API. Prompt tokens actually evaluated were summed from the six llama.cpp `prompt eval time` records in each run window, after backend cache reuse. Prompt evaluation took 3.42 and 4.17 seconds for the two 1.5B runs and 24.97 and 11.17 seconds for the two 4B runs. Server lifetime Linux `VmHWM` was 2,034,057,216 bytes for 1.5B and 5,346,828,288 bytes for 4B. These process peaks span all inference on their respective servers, including the kernel experiment.

The kernel registered 100 logical agents and dispatched two with one backend and one inference slot. The integration check passed with Qwen3 4B. The 1.5B implementation response lacked the required edit payload. In the separate mock load test, all 100 agents completed through one serial backend. Use `python research/kernel_experiment.py --activate-standby` to reproduce the mock load. The recorded CPU dispatch overhead was below 4 ms per activated agent in these runs. It covers SQLite scheduling and message reconstruction and excludes backend prefill, generation, and cache management.

The complete [per-case reports](results/) include unsuccessful attempts. The private replay bundle comes from a preliminary five-task 1.5B CPU run with the default 8,000-character context budget. It is archived separately from the six-task comparison.

## Reproduce

After installing MicroForge, start the CPU server with the pinned GGUF and a model alias:

```sh
llama-server -m /path/to/model.gguf -ngl 0 -t 3 -c 4096 -np 1 --port 18080 --alias local-coder
```

For Qwen3 4B add `--reasoning off`. From the project root run:

```sh
for strategy in baseline hybrid; do
  microbench benchmarks/smoke.json --evidence cpu --api openai \
    --endpoint http://127.0.0.1:18080/v1 --model local-coder \
    --strategy "$strategy" --context-chars 1200 --attempts 1 --output-tokens 512
done
python research/kernel_experiment.py --evidence cpu --endpoint http://127.0.0.1:18080/v1 --model local-coder
```

The mock benchmark and kernel run use authored responses and exercise
integration. These CPU reports use actual local inference. Memory fields
refer to full-system measurement and remain null when unavailable; server
process high-water RSS is narrower. This early panel did not measure energy
or GPU deployment. Subsequent [larger-checkpoint](larger-smoke-transfer.md)
and [overnight](overnight/README.md) studies include GPU operating points.
They do not establish a matched CPU/GPU speedup, a model-size response
curve, or the proposed held-out comparison.

The [held-out protocol](evaluation-protocol.md) states the proposed comparison and success criteria. The initial experiments do not establish an advantage from broader hierarchical decomposition, adaptive selection, additional concurrent inference slots, or retained per-agent KV caches.

The [final architecture campaign](final-campaign.md) defines the finite paired small-model/reference comparison and the independently recoverable execution and notification path. Live campaign state remains outside Git; authored controls are not live-model evidence.
