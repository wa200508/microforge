# MicroForge

MicroForge is an experimental local coding agent. It proposes a Git patch for a software task, checks candidate changes in a temporary workspace, and leaves the working tree untouched. MicroBench runs repeatable comparisons across strategies and models.

The current implementation targets scoped changes in small UTF-8 repositories.
The [research notes](research/README.md) contain CPU/GPU development studies,
the [measurement standard](research/measurement-policy.md), and the planned
held-out evaluation. Measured operating points and screen milestones do not
establish general performance or scaling behavior.

## Install

Install Python 3.11 or newer and Git. From this checkout, run:

```sh
python -m pip install .
```

The runtime has no third-party Python dependencies. It runs on CPU-only systems and delegates hardware acceleration to the inference server.

## Use a local model

With Ollama running on its default loopback port, download a model once and then run locally:

```sh
ollama pull qwen2.5-coder:7b
microforge --repo path/to/project --model qwen2.5-coder:7b "Fix the rounding in invoice.py" --verify python -m unittest discover -s tests
```

The patch goes to stdout and attempt status goes to stderr. Redirect stdout to a file **outside** the input repository, inspect it, and run `git apply --check` from the repository before applying it. Place `--verify` last. If you omit it, the emitted patch is marked `unchecked`. Exit codes are 0 when MicroForge emits a patch, 1 when it has no accepted candidate to emit, and 2 for invalid CLI configuration or input.

For llama.cpp, obtain a GGUF model from a compatible Hugging Face repository and start the server:

```sh
llama-server -m /path/to/model.gguf --alias local-coder -ngl 0 --host 127.0.0.1 --port 8080
microforge --api openai --endpoint http://127.0.0.1:8080/v1 --model local-coder "Add input validation to parser.py"
```

Use the same OpenAI-compatible adapter with a local server exposing `/v1/chat/completions`. The runtime accepts literal HTTP loopback addresses, disables proxies and redirects, and requests non-streaming responses. Use your backend's hardware controls for Metal, CPU, CUDA, Vulkan, or other supported accelerators. Verify model and backend license terms before downloading or redistributing artifacts.

**Run against trusted repositories with trusted verification commands.** Candidate code executes with your user permissions. For untrusted inputs, use an OS sandbox or container with a restricted filesystem, network, and credentials. See [Security](SECURITY.md).

## Strategies

| Strategy | Context | Candidate behavior |
| --- | --- | --- |
| `baseline` | Files in path order | Retry against the original snapshot with bounded verifier feedback |
| `hybrid` | Deterministic lexical ranking based on task terms and paths | Same retry and verification logic as baseline |
| `candidates` | Files in path order | Independent seeded proposals against the same snapshot. Return the first verified candidate |
| `scaffold` | Ranked files and initial verifier output | Convert file blocks into a patch and check Python and JSON syntax before execution |
| `indexed` | Ranked source declarations and documentation sections under the same character budget | Use the scaffold editor with source ranges in excerpt headers |
| `focused` | Prioritize excerpts that serve several supplied questions within one character budget | Use the indexed scaffold editor |
| `observed` | Share the context budget between focused retrieval and output from trusted starting-state commands | Use the indexed scaffold editor |
| `structured-report` | Divide the evidence and generated-token budgets across typed JSON sections | Assemble one report and verify the complete file |
| `indexed-repair` | Same prompts and retrieval as `indexed` | Propose a verified Python closure-scope correction when a generated nested counter raises an unbound local error |
| `symbols` | Indexed source excerpts with edits targeted to existing Python declarations | Apply a named edit or module fragment and verify the patched workspace |
| `adaptive-symbols` | Indexed excerpts from the latest valid candidate and its public test failure | Repair selected declarations while retaining earlier changes and sharing the total token budget across attempts |
| `range-repair` | Indexed excerpts with absolute line numbers and prioritized Python traceback locations | Replace, remove, or insert source lines in the visible snapshot, with a shared budget for retries against the latest valid candidate |
| `structured-edit` | Same excerpts as `range-repair` | Validate JSON splice and file creation operations using ordinary decoding |
| `constrained-edit` | Same prompt as `structured-edit` | Request the edit schema from the inference engine and validate the resulting patch |
| `regression-first` | Stage one new Python regression script that fails on the starting snapshot, then repair against it | Use indexed retrieval and preserve the staged script |
| `scaffold-candidates` | Ranked files and initial verifier output | Evaluate independently seeded file-block proposals against the same snapshot |
| `adaptive` | Ranked files and verifier output | Try named predicate extraction and bounded Python guard repairs first. Refine a valid candidate against public test feedback if inference is needed |
| `planned` | Adaptive context plus bounded planning notes | Spend one attempt on a structured plan before editing with the same model |
| `declarative` | Adaptive context and a recipe-specific prompt when applicable | Compile Git workflows, status migrations, ledger debits with dispatch, and SQLite accumulators from bindings. Use adaptive editing on other tasks |

Set `--temperature` to vary sampling for local inference. Set `--attempts`, `--output-tokens`, `--context-chars`, `--seconds`, and `--check-seconds` to control a run. Output token reservations are shared across attempts. Context is bounded in characters. Reported token usage comes from the server. Wall-clock limits are best-effort with a local server, whose generation may continue after the client disconnects.

`regression-first` requires at least two attempts and a single new `.py` file declared with `--require-artifact` or MicroBench's `--check-artifacts`. Supply a verifier that invokes that script directly, such as `--verify python test_case.py`. The first call writes the test. If the test fails on the original application, the remaining calls use it as the public repair check. The original snapshot and independent acceptance tests can separately establish whether the script observed the intended defect.

`range-repair` uses inclusive source ranges and applies all blocks against the line numbers shown in the same prompt. It accepts only visible lines in existing files and rejects overlapping or unfinished edits. Insertions can also append when the last source line is visible. New files use complete file blocks. Run with a verifier to check the assembled changes before receiving a patch.

`constrained-edit` uses `response_format` with an OpenAI-compatible local endpoint or `format` with Ollama's native chat API. Use an endpoint that implements schema-constrained decoding. MicroForge checks the reply, applies operations to the snapshot it showed the model, and runs the configured verifier. A token limit can end generation before the JSON object closes.

Use repeatable `--focus "question"` flags with `--strategy focused` for a task with several evidence needs. A MicroBench case can supply the same questions in `retrieval_focus`. The selection runs without an inference call and shares `--context-chars` across the questions. With no supplied questions it uses ordinary indexed retrieval.

Use `--strategy observed --observations plan.json` to supply starting-state command evidence. In MicroBench, the `observed` strategy reads the case's `public_observations` plan. Both accept the same retrieval questions as `focused`. Commands share a disposable copy of the starting repository. They use the same permissions as verification commands and are supplied by the task author.

```json
{
  "chars": 800,
  "seconds": 10,
  "steps": [
    {
      "name": "inspect-state",
      "argv": ["{python}", "-m", "app", "status"],
      "select": {"queued_jobs": "/queue/count"}
    }
  ]
}
```

Each step has a unique `name` and an `argv` array, with `{python}` expanding to the current interpreter. `expect` sets the expected exit code and defaults to 0. `select` optionally extracts values through JSON pointers from command output. Commands stop at an unexpected exit, invalid output, or timeout. Whole records that fit the character allowance go into the model prompt. The supplied evidence and source excerpts share `--context-chars`. Reports record time, step status, and an evidence digest. Replays check that digest against the original run.

Use `--strategy structured-report --report-contract contract.json` to assemble a JSON report. MicroBench supplies the contract through `report_contract`. The contract declares the output `path` and a `sections` array. Every section specifies its `name`, `objective`, output `fields` and their types, `context_chars`, and `output_tokens`. Field types are `string`, `integer`, `boolean`, and `strings` for a list of strings. `--attempts` must cover all model-generated sections. Section limits share the run's global limits. A section can supply `focus` questions and, if the task supplies an observation plan, one section can set `observes: true`. The artifact is assembled after all sections meet their contracts and then sent through the public verifier. [Report contract example](research/expanded/report_contracts/lendline.json)

An observing section can declare `bindings` for all its fields and reserve zero output tokens. Each binding reads a successful observation record through `step` and `pointer`. An optional `equals` compares the selected value to a scalar using its exact type. A list of bindings collects ordered values. Bound sections use no inference attempt. Missing observations or incompatible field types prevent assembly. [Binding example](research/expanded/report_contracts/lendline-bound.json)

The snapshot includes regular files up to a 32 MB and 10,000-file limit, skips symlinks and selected metadata, dependency, and secret paths, and does not implement Git ignore rules. Supply a curated repository or export when it contains private or large generated files. Edits support text replacements and creation, with case and path collision checks. File deletion and renaming are outside the current edit protocol.

## MicroBench

```sh
microbench benchmarks/smoke.json --evidence mock
microbench benchmarks/smoke.json --evidence cpu --model qwen2.5-coder:7b --strategy hybrid
python -m unittest discover -s tests -v
python research/kernel_experiment.py
```

A version 1 manifest contains a `cases` array. Each case has an `id`, relative `repo` directory, `task`, and `accept` command array. Optional fields are `category`, `verify` for feedback available to the agent, `regression` for existing behavior, and `replay` for scripted mock replies. Use `{python}` as an argv element to invoke the current Python. Keep acceptance checks outside the model-visible snapshot, and establish that regression checks pass on the starting revision. Manifests can point to prepared checkouts of owner-provided or public tasks. Run the [engineering suite](benchmarks/engineering/README.md) after the synthetic smoke suite.

For judge scripts outside agent-visible repos, list their relative paths under `support/` in the manifest's top-level `support_files` array. Use `{support}/script.py` as a command argument. Input bundles include these files, and replay checks their hashes.

`--evidence` identifies mock, replay, CPU, or deployment runs. For real runs the operator declares the hardware class. Add `--trace` to include raw model responses and patches, then pass the saved JSON with `--evidence replay --replay-report /path/to/report.json` and the original strategy, seed, and budgets. Trace reports can include repository content. Store them privately. Replay validates the manifest and snapshot hashes and measures the local replay, with reported token counts taken from the trace. Transport errors and wall-clock behavior can differ from the original run.

Both CLIs default to strict reply parsing. Use `--permissive-json` to recover
JSON edits surrounded by prose or code fences. Use `--permissive-blocks` with
scaffold-based strategies (including `scaffold`, `adaptive`, `indexed-repair`
and `symbols`) to recover complete edit blocks surrounded by prose or code
fences, and tolerate an extra `>` in `<<<END>>>>`. All blocks are retained;
incomplete blocks and ambiguous content between blocks are rejected. Path,
visibility, declaration and syntax checks still apply. This option does not
infer file targets from ordinary code fences or change the range-edit format.
Benchmark reports, bundles and journals record both options; replay and resume
require matching settings. Older reports without these fields imply strict parsing.

Use `microbench --check-artifacts` to require the repository-relative file
paths listed in each case's `artifacts` field. Use
`microforge --require-artifact PATH` for a standalone task. Tests remain
responsible for checking each file's behavior and content.

For a portable replay bundle, add `--bundle /private/path/run.zip` to the original benchmark command. The ZIP contains the exact snapshotted files, a rebased manifest and private responses. Unpack into a new directory with `microbench unpack run.zip unpacked`, then replay `unpacked/manifest.json` using `unpacked/report.private.json`. Use a compatible OS and install any dependencies required by verifier commands. Local command paths and external services remain dependencies of the bundle.

Use `--case ID` repeatedly to run a subset, and `--progress` for per-case updates on stderr. `--workers N` bounds how many independent cases can run at once. A compatible inference server can batch these requests against one resident model. The report includes elapsed wall time and the sum of case durations. Use `--journal PATH` to keep completed case rows if a run is interrupted. Repeat the same command with `--resume-from PATH` and a fresh journal path to evaluate only unfinished cases. MicroBench verifies the runtime, case inputs, and run settings before reusing a row. A resumed report includes the cumulative case times and the wall time of the current invocation. The journal includes private trace data when tracing or bundling is enabled.

Total run latency includes unsuccessful tasks. Unavailable measurements are JSON `null`. By design MicroBench exits successfully after writing a valid report even if some or all tasks fail.

## Experimental kernel

The Python kernel stores agent specifications, dependency states, findings, and bounded JSON outputs in SQLite. Agents can be suspended, resumed, cancelled, or recovered after a runner interruption. Cancelling an in-flight request discards its result when it returns. Backend cancellation is cooperative. A single backend receives one inference request at a time. Dependent agents receive structured upstream outputs, and the experiment scores the integrated patch with an external command. The kernel is an experiment and is separate from the supported CLI strategies.

The experimental organization controller adds revisioned assignments,
scoped blackboard access, and escalation from recorded verification
outcomes. The research runner compares single-agent repair, executive
staffing, fixed supervision, and management by exception on an existing
engineering fixture. [Adaptive organization study](research/adaptive-organization.md)

See [Contributing](CONTRIBUTING.md) for development and [Release status](RELEASE.md) for licensing and publication.

## License

MicroForge is licensed under the [Apache License 2.0](LICENSE).
