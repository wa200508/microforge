# Crew laboratory queue

Implement `scheduler.py` for independently operating worker processes.
Use a durable SQLite file and the Python standard library. The supplied
`runner.advance` drives an assigned callable outside the scheduling
transaction. Separate worker processes and threads may call the same queue
using distinct Scheduler objects.

## Interface

- `Scheduler(path, limits)` opens or creates a queue. `limits` maps resource
  names to capacities. Reopen with identical limits. A different
  configuration raises ValueError.
- `add(id, *, dependencies=(), resources=None, priority=0, max_attempts=1)`
  registers a unique pending job. Each dependency must already exist.
  This keeps the graph acyclic. Resource requests must name declared
  resources with quantities between one and capacity. An omitted or empty
  resource mapping represents a job that requires no resources.
- `claim(worker)` atomically chooses one eligible job, or returns None.
  All dependencies must be succeeded. Among jobs that fit the remaining
  resources choose the highest priority first, then the lexicographically
  smallest ID. Skip jobs that do not fit so independent jobs can run.
  Return a dict with `id`, one-based `attempt`, and opaque string `lease`.
- `finish(worker, lease, *, success)` completes an active lease. Reject
  a wrong worker or stale lease with ValueError. For a running job,
  success sets succeeded. Failure sets pending when attempts remain,
  otherwise failed. For a cancelling job, finish sets cancelled
  regardless of success. Release its resource allocation.
- `cancel(id)` returns True for a newly requested cancellation. Pending
  jobs become cancelled immediately. Running jobs become cancelling and
  keep consuming resources until finish or recover. Cancelling and
  terminal jobs return False. An unknown ID raises ValueError.
- `recover()` is called after the operator has stopped every old worker.
  Release all active assignments. Running jobs become pending if they
  have attempts remaining, otherwise failed. Cancelling becomes cancelled.
  Every old lease becomes invalid. Reopening alone preserves leases.
- `inspect()` returns an object mapping job ID to a dict with
  `state`, `attempts`, and `worker`. Nonactive worker fields are None.
  States are pending, running, cancelling, succeeded, failed, cancelled,
  and blocked.

Jobs with any failed, cancelled, cancelling or blocked prerequisite
become blocked while pending. Propagate transitively before the mutating
call returns. Resource use counts all running and cancelling jobs
across workers and Scheduler instances. A resource release and related
state changes commit atomically. Workers are allowed to hold several
different leases. Repeating a successful claim consumes separate
capacity.

IDs, workers and resource names use lowercase letters, digits and
hyphens, starting with a letter and at most 24 characters. Capacities and
attempt budgets are integers from 1 to 1,000, excluding bool. Priorities
range from −1,000 to 1,000. Use exact booleans for `success`. Invalid
input raises ValueError and leaves the existing queue unchanged.
`add`, `finish`, and `recover` return None.

Use `python smoke.py` for a small sequential verification. Independent
checks coordinate multiple worker objects with barriers and examine
resource allocations, cancellation, retries and recovery.
