# Lendline workshop handover

This repository is the application used at a volunteer-run tool lending
desk. Its maintainer is away. Reconstruct the architecture from the
source and explain its observable behavior for the next maintainer.

Add only `architecture.json` matching the sections below. A source reference
uses `path/to/module.py:symbol` with the actual function or constant name.
Include the functions that perform the work for each role. A single source
reference per role is sufficient. Use the code as the authority.

## Report sections

- `purpose` answers `domain`, `runtime_boundary`, and `durable_store` as
  concise lowercase strings. Use `tool-lending`, `inventory-only`, or
  `online-store` for domain and `offline-cli`, `http-service`, or
  `desktop-gui` for runtime boundary. The store is the persistence engine.
- `sources` maps these roles to source references: `entry`, `normalization`,
  `intake`, `fingerprint`, `batch_boundary`, `write_lock`, `dispatch`,
  `availability`, `ordering`, `expiry`, `event_extension`, `durable_notices`,
  `notice_handoff`, and `projection_write`. For normalization identify the
  function that turns a decoded event into the internal envelope. For
  extension identify the registry that selects a handler.
- `boundaries` answers `same_event`, `changed_event`, `failed_batch`,
  `failed_projection`, and `lease_expiry`. Use these values where applicable:
  `skipped`, `rejected`, `partial-write`, `rolled-back`, `committed`,
  `before-action`, and `after-action`. For event replay, consider reuse of
  the ID with an equivalent timestamp offset. For projection, consider a
  missing destination directory during the apply command.
- `trace` answers the scenario below. Set `initial_holder` and `new_holder`
  to request IDs, `expired_stage` to the state of the first request after
  expiry, `dup_count` to the number of events skipped by the repeat, and
  `pending_topics` to topic strings in delivery order. For the unsuccessful
  batch set `bad_batch_status` to the CLI exit status, `receipts_after_error`
  to the count, and `failed_member_present` to a boolean.

## Scenario

Use UTC and an initially empty database. Import the supplied
`example.jsonl` in file order using `apply`. Repeat the same import, then
import `advance.jsonl`. Finally import `bad.jsonl`, whose first operation
can succeed in isolation. Inspect the state after each step. The traces can
be derived from source. If running commands, use a temporary database.

The application is launched as `python -m lendline.cli --db PATH COMMAND`.
Run `python smoke.py` to check the report shape.
