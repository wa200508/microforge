# Generalization research

The expanded public fixtures are development evidence because the runtime
developers can inspect them. Keep three distinct groups in individual
MicroBench manifests.

- Development includes the original tasks and public expanded examples.
- Architecture validation includes separately prepared variations. Record
  all uses of them to select, revise, or compare an architecture.
- Held-out consists of tasks supplied and evaluated by the owner outside
  the development checkout. Only the owner's provenance establishes
  whether the tasks are eligible for confirmatory analysis.

The expansion starts with scientific translation. The experiment compares
the existing direct anchored editor and scaffold under the same model,
seed, context, inference budget, and judge. It adds no FluxGrid operator to
the production agent.

## Reproduce an experiment

Use the model checkpoint and llama.cpp version in the profile. Start the
server with one slot and matching configuration. Verify that the process
actually serves the pinned artifact before running. The freeze command
hashes the supplied model file. The owner's configuration determines the
running process and hardware.

```sh
llama-server -m /path/to/weights.gguf -ngl 0 -t 2 -c 12288 -np 1 \
  --port 18081 --alias qwen35:4b --reasoning off -fa on --cache-ram 256
```

With Julia 1.11.7 and CPython 3.12.14 available:

```sh
python research/expanded/run_matrix.py freeze benchmarks/expanded/profiles/fluxgrid-cpu.json \
  /private/path/fluxgrid-lock.private.json --weights /path/to/weights.gguf
python research/expanded/run_matrix.py run /private/path/fluxgrid-lock.private.json \
  benchmarks/expanded/fluxgrid-translation.json /private/path/fluxgrid-runs
```

The runner keeps each arm's journal, private report, and a compact
resource and correctness summary. Repeat the same run command to reuse
completed arms or resume unfinished cases. The lock pins runtime source
and the runner source, plan, model digest, and Python version before task
selection. The first invocation separately locks the case snapshots,
manifest, and judge file hashes. Keep the lock and results together.

## Owner-provided suites

1. Prepare a MicroBench version 1 manifest outside the development
   checkout. Put each case's task, documentation and mutable source in its
   repository. Put acceptance and regression executables under the
   manifest's separate `support/` directory, declared in `support_files`.
2. Design independent acceptance and regression checks before evaluation.
   Record fixture revisions, judge hashes, author provenance, budgets,
   expected artifacts and task strata. Keep reference solutions outside
   supplied repositories and outside the manifest. Keep both the task
   collection and its judge out of development access before the freeze.
3. Freeze each comparison configuration with `role: "held-out"` before
   opening the suite. Run privately on owner-controlled hardware. Retain
   each checkpoint, inference backend revision, plan, and journal. The
   runner records identity and consistency. Use the owner's provenance to
   establish whether a task was previously unseen.
4. Give developers aggregate reports first. If a task or failure is used
   to improve the runtime, move that task into the development or
   architecture-validation records before the next confirmatory evaluation.
   Keep the original result and judge version.

Use the separate [held-out protocol](../evaluation-protocol.md) for sample
size, pairing, and comparison with stronger models. Generalization and
larger-model parity claims require the held-out comparison.
