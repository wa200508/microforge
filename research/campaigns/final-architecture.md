# Final architecture campaign

The objective is comparable coding performance from a smaller model, with measured inference costs. This campaign closes the current exploratory phase with a finite comparison against a larger reference. It does not promise a successful architecture, parity with frontier systems, or completion of every possible research direction.

## Frozen question and grid

Use pinned Qwen3 4B and 8B Q4_K_M checkpoints as small models and Qwen3 32B Q4_K_M as the reference. The same-family reference reduces family confounding; it is not a frontier model. Weights, upstream revisions, source, judge assets, server image, and simulation controls are hashed before launch. The parameter count reported by the loaded server must qualify each small checkpoint below 12B. The 32B model uses partial GPU offload on this 16 GB P100; all comparisons must report elapsed time, not infer speed from parameter count. The temporary server disables CUDA graph-operation fusion for all models: the pinned build otherwise fails in fused RMS normalization on this P100. The switch is supported in the [pinned server source](https://github.com/ggml-org/llama.cpp/blob/0e66caddc/ggml/src/ggml-cuda/ggml-cuda.cu); a [related upstream report](https://github.com/ggml-org/llama.cpp/issues/34949) describes the same launch-resource error on Pascal. This runtime setting is recorded and removed when restoring the original service.

Eleven coding cases: seven Python engineering fixtures, pinned attrs and Click issue snapshots, Quarry recovery, and Relay plugin integration. Node-dependent engineering cases are excluded because their runtime is outside this campaign's Python environment. Public engineering contracts and operation-specific Lease exception checks are provided to every arm. Upstream public checks expose regression behavior only. Private acceptance checks and authored solutions stay outside inference workspaces.

Ten small-model workflow bundles:

| Approach | Mechanism investigated |
| --- | --- |
| plain | Native shell-tool coding reference |
| briefing | Ranked source excerpts supplied before editing |
| obligations | Schema-constrained obligation/implementation plan followed by an engineer |
| candidates | Up to four independent proposals selected with public checks |
| self_review | Draft, review with the draft transcript, executable challenge, revision |
| peer_review | The same draft, fresh-context executable challenge, revision |
| hierarchy | Schema-constrained manager, sequential step workers, integration |
| private_team | Four isolated proposal workers and a final integrator |
| shared_team | Four workers with earlier public findings and a final integrator |
| typed_edits | Constrained JSON edit operations and public-feedback repair |

Each arm has aggregate generated-token ceilings 8192, 16384, and 32768, seeds 11, 29, 47, and the same six-hour inference wall ceiling (22000-second process ceiling including grading). A request can generate at most 8192 tokens. Native-tool phases have at most 48 turns. Thinking is enabled with a 1536-token per-request reasoning allowance, counted by backend completion usage. This is a workflow comparison: context format, selection policy, and allocation differ between bundles. Do not call it an isolated causal test of one mechanism. The reference uses the plain native-tool workflow at every matching task/seed/budget.

That is **2079 coding assignments**. A separate peer-memory cohort has two small models, three seeds, populations 1, 2, 4, 8, 16, 32, and private/immediate/intermittent note visibility: **108 assignments**. Every population receives 64 turns at 1024 tokens per turn, with thinking disabled. Notes, coverage, citations, correctness, and costs are separate responses. Its architecture-binding correctness is not pooled with coding correctness. Total finite queue: **2187 assignments**.

Ordering is fixed before inference, with protocol controls and a small cross-method block early. No score-dependent search or continuation until a positive result. This is a bounded subset of the measurement register, authorized as one completion campaign; it is not the Cartesian product of every proposed axis in the project.

## Measurement and decisions

Record actual request limits and usage durably. An interrupted request with unknown usage consumes its full reservation; unknown usage remains explicitly unknown in exports. Shared self/peer drafts are generated once physically and charged to both logical arms. Resumption reuses finished phases and assignments without generating them again; interrupted phase attempts retain their costs. Public tests guide inference; private acceptance and regression tests open only after final inference. A review probe must fail on the candidate with an assertion; after revision, separately test it against both the final candidate and the authored reference to expose invalid probes.

Report all observed budget points, task-level outcomes, family strata, and paired differences against the reference. The seven engineering fixtures form one source family; attrs, Click, Quarry, and Relay form four more. The report gives an equal-family mean difference and an exploratory bootstrap interval over these five families. Five source families provide weak generalization evidence; repeated seeds are not extra repositories. Backend-error pairs are excluded from paired scientific contrasts and counted explicitly. Unknown costs, execution errors, pending cells, malformed notes, and failed software checks remain distinct.

A useful approach must improve correctness at a stated cost, and its advantage must recur across source families. A matched-budget approach that trails the 32B reference remains a negative result within this range. Matching a weak reference or one fixture does not establish the project objective. Neither the largest tested budget nor three measured points proves a plateau, an optimum, or that no larger budget would help. No owner-held evaluation suite has been supplied, so these are exploratory validation results, not a held-out parity certificate. Distillation, learned routing, weight training, other quantizations, and other task distributions remain unresolved.

## Autonomous operation

`research/final_campaign/prepare.py` stages inputs and verifies that stock acceptance fails while authored fixes pass public, acceptance, and regression checks. `check_controls.py` exercises all ten paths with authored responses, validates accounting, and injects recovery failures. These are harness controls, not live-model scores.

`launch.py` freezes a committed checkout in private state outside the working branch, writes a private Compose override, and installs persistent user services and an independent two-minute recovery timer. The original Compose file remains untouched. Both original model aliases remain available during testing; competing interactive inference can cause model eviction and latency, so this is not an exclusive latency benchmark. The final restoration recreates the original service arguments and warms Mistral before resuming the simulation.

`lifecycle.py` exclusively claims its own PAUSE marker, requests a graceful solver stop without a Docker forced-kill deadline, requires clean exit status and a fresh supervisor acknowledgement, then calibrates every loaded model's native-tool/schema protocol and actual parameter count. Work is serial, with per-worker deadlines, at most one retry for execution errors, and a stop after three consecutive infrastructure failures. The finite queue has a conservative absolute resource bound derived from worker ceilings. The user authorized keeping the simulation paused until this queue ends; no daily cutoff is imposed. Runtime may be several days or longer; calibration and completed assignments provide the basis for ETA estimates.

Native model commands and final judges run in a pinned Docker Python/Git image with no networking, no host secrets, dropped capabilities, a read-only container root, and bounded memory, processes, and CPU. Only the candidate is writable. Judges mount read-only for grading, after inference. This host rejects the existing bubblewrap network namespace setup, so it is not used by this campaign. All task stock/reference controls passed in the replacement environment.

A normal exit, exception, stop, missing parent, overdue worker, or reboot triggers independent restoration of the original llama service and the simulation. A server restoration failure does not prevent an attempt to restore the simulation. Foreign PAUSE markers and legitimate simulation HALTED/COMPLETE markers are preserved. Failed recovery remains explicit and is retried by the independent timer. A scripted live control performs pause, model calibration, server restoration, and solver-child verification before the full queue starts.

The email transport is imported from Thea's existing `garage/status_report.py`; recipient and SMTP credentials stay in the existing private mail environment file. Authentication is tested without sending a test message. After actual server and simulation recovery, the runner produces the report, publishes sanitized results to the remote branch, and sends the completion email. Interrupted campaigns send an honest incomplete-evidence notice. A timer retries delivery; SMTP acceptance is recorded to prevent ordinary duplicates. An ambiguous SMTP disconnect can still lead to a duplicate retry with the same Message-ID. No recipient address is copied to the repository or plan. Exports are checked against private address/credential values before publication.

## Reproduction

Run from a clean committed checkout with the project's venv and local Docker access:

```bash
PYTHONPATH=src .venv/bin/python research/final_campaign/prepare.py --state "$PRIVATE_STATE"
PYTHONPATH=src .venv/bin/python research/final_campaign/check_controls.py --state "$PRIVATE_STATE"
PYTHONPATH=src .venv/bin/python research/final_campaign/launch.py --state "$PRIVATE_STATE" --install --control
# Verify the control's observed recovery before launching the frozen full queue.
PYTHONPATH=src .venv/bin/python research/final_campaign/launch.py --state "$PRIVATE_STATE" --start
```

Model provenance: [4B](https://huggingface.co/Qwen/Qwen3-4B-GGUF), [8B](https://huggingface.co/Qwen/Qwen3-8B-GGUF), [32B](https://huggingface.co/Qwen/Qwen3-32B-GGUF). Exact revision and file hashes are in `study.py` and the private frozen plan. Server protocol: [llama.cpp server](https://github.com/ggml-org/llama.cpp/tree/master/tools/server).
