# Overnight local capability campaign

The first Gemma screen produced a verified queue repair when the full token
allowance was available to one completion. The API candidate still had both
an edit-envelope and an exception-scope defect. This fixed overnight queue
extends that evidence without changing the parser or using independent
judge failures as model feedback.

## Fixed schedule

There are 310 queued entries, with at most 342 completion attempts:

| Comparison | Queued entries |
| --- | ---: |
| Gemma: seven Python engineering cases, baseline/scaffold/symbols, seeds 0–4, one completion at 4096/8192 total tokens | 210 |
| Gemma: scaffold/adaptive two-attempt controls at 8192 total tokens, queue/refund tasks, seeds 0–4 | 20 |
| Mistral: baseline/scaffold queue/API controls, seeds 1 and 2, 4096 tokens | 8 |
| Gemma: baseline/scaffold smoke fixtures, seeds 0–4, 4096 tokens | 60 |
| Finite library-call studies: Spread/Relay, both encodings, Gemma seeds 0–4 and Mistral seed 1 | 12 |

The first priority is queue/API confirmation on seeds 1 and 2 across
workflows and generation limits. Library-call and Mistral controls follow,
then the broader engineering transfer and remaining controls. Each binding
entry contains two fresh calls. Binding studies use an explicitly extended
4096-token cap, rather than main's published 1024-token cap, and retain its
finite catalogue and public-test-guided enumeration controls. Published
historical CPU timings are not treated as matched GPU timings.

Both models use their existing pinned Q4_K_M files through the same local
llama.cpp server and temperature 0.2. The case context allowance is 8000
characters. The 4096- and 8192-token case budgets have 300- and
480-second task limits respectively; verification commands receive 30
seconds. The two-attempt arms split their total token allowance across
attempts; they do not double that allowance. Native server generation
settings stay unchanged and reported tokens may include generation without
final edit text. `symbols` uses its existing named-declaration protocol;
`adaptive` is a separate workflow comparison, not a pure retry ablation.

No Node runtime is installed here. `port-buckets` and `sqlite-store` are
excluded. All seven selected starting fixtures fail acceptance, pass
regression, and pass after their authored reference edit. The queue, fake
host recovery, worker-descendant cleanup and unit-suite controls passed
before launch. The unit suite still contains 109 tests.

This is a priority queue, not a promise that every entry fits overnight.
New work stops by **2026-12-20 07:45 America/New_York**. In-progress work is
bounded by that deadline, and unexecuted, interrupted, backend-error and
judged-failure records stay distinct. The independent recovery deadline is
07:50. The local morning review starts at **08:00**.

## Execution and recovery

The shared state is
`research/overnight-runs/2026-12-19/` (gitignored). `plan.json` pins the
source revision, task and judge hashes, model hashes, exact queue and
deadlines. Changes to frozen source or fixtures reject new work. Each
entry has private case/inference journals or the existing SQLite binding
journal. Completed case reports are replayed before publication. Original
model text, patches and verifier output remain in private reports.

`host.py` creates an atomic, exclusively owned simulation PAUSE marker and
uses the existing solver wrapper's graceful Docker stop, without a forced
kill timeout. It runs one inference client at a time. Cleanup restores
Mistral, releases only its own PAUSE marker, and verifies that the existing
supervisor restarted the simulation from its validated periodic checkpoint.
The short interval after the checkpoint is recomputed.

A detached watchdog handles runner death and the recovery deadline. A
separate systemd user timer invokes recovery at 07:50, independently of the
chat and the runner. Worker cleanup includes child verification processes
that created separate sessions. Existing pause ownership is never
overwritten, and three consecutive execution/backend errors stop the
campaign rather than generating an entire misleading failure panel.

At 08:00 a separate systemd user timer starts the installed Codex CLI in
read-only mode, without subagents. The review receives normalized results,
not model replies or judge logs, and is instructed to perform no tools,
new tests, source edits or publication. Login availability was checked.
`morning-brief.md` is generated directly from the completed records even if
the language-model review cannot run; `morning-review.log` and
`review-status.json` record any review failure. This is a local review job;
it does not depend on creating a ChatGPT scheduled task.

```sh
.venv/bin/python research/overnight/campaign.py --check-controls
.venv/bin/python research/overnight/host.py --check-controls
.venv/bin/python research/overnight/campaign.py --state research/overnight-runs/2026-12-19 --summarize
tail -30 research/overnight-runs/2026-12-19/host.log
systemctl --user list-timers 'microforge-overnight-*'
```

Check `host-status.json`, `summary.json`, `morning-brief.md` and
`morning-review.md`. Completed-run costs are reported with unknown token
counts marked separately; interrupted runs retain reservations and returned
usage rather than being treated as zero-cost calls. Binding comparisons
must inspect each encoding's verdict, not only the combined success bit.
The two-task/two-seed milestone requires one fixed configuration with clean
independent acceptance and regression on both tasks and seeds. These
development fixtures do not establish held-out generalization.
