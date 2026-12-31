# Campaign operations

Run these commands from the source checkout with its Python environment.
This guide identifies operating commands; historical narratives describe
their dated sessions.

## Inspect progress without changing the run

```sh
python -m research status --state "$HOME/.local/state/microforge/final-20261222"
python -m research status --state "$HOME/.local/state/microforge/final-20261222" --json
```

The status command reads whitelisted fields from the plan, host status,
summary and publication receipt. It reports the snapshot timestamp and disk
space. It does not load mail configuration, contact a model, pause/resume the
simulation, publish results, or install a service.

The authoritative files in a private campaign state directory are:

| File | Meaning |
| --- | --- |
| `plan.json` | Frozen assignments, model/task/source identities and limits |
| `host-status.json` | Recorded execution phase, active entry and recovery state |
| `summary.json`, `report.md` | Recorded outcomes and analysis summary |
| `runs/`, `shared-drafts/` | Durable per-assignment evidence and private workspaces |
| `published.json`, `email-sent.json` | Successful publication and SMTP acceptance receipts |

For the December 22 architecture campaign, the service is `microforge-final-20261222.service`,
with `microforge-final-20261222-guard.timer` as its independent recovery
monitor. Read its journal with `journalctl --user -u ...`; unit names are
specific to the campaign. A zero execution-error count is separate from
the count of independently accepted model solutions.

## Source and artifact boundaries

The active batch executes its private frozen checkout. Preserve frozen
sources, task assets, progress files and ownership markers. Current-branch
refactoring does not justify changing an active assignment's source hash
or resuming it under different code.

Models live in the external cache; keep private traces and mail configuration
outside Git. Recipient addresses and credentials come only from the existing
private Thea configuration. Docker's reclaimable accounting is not permission
to prune resources used by other projects.

## A future live batch

The [campaign specification](../research/campaigns/final-architecture.md)
documents the established lifecycle. Qualified module entry points and
historical file commands are supported:

```sh
python -m research.final_campaign.check_controls
python -m research.final_campaign.launch --help
```

Those commands run authored offline controls or display help. Preparing,
installing, starting, recovering, or guarding a live campaign is a separate
operator action. Follow the frozen campaign design and run its live recovery
drill before launch. The lifecycle owns the whole pause/test/restore path,
with independent recovery after parent death, timeout, or reboot, and bounded
retries. Preserve foreign pauses and legitimate HALTED/COMPLETE states.

The next tool/model program is blocked until the current campaign is fully
analyzed. Its [analysis checker](../research/tool_model_program/check_plan.py)
is read-only and does not launch training. See the
[controlling plan](../research/plans/tool-model-program.md) for the complete
stage prerequisites and resource freezes. Restore the simulation between
separately gated stages.
