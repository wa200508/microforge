# Yard scheduling simulator

Yard forecasts a maintenance shop with parallel machines, waiting jobs,
and planned machine outages. Complete simulate(machines, jobs) in yard.py
and preserve the JSON CLI. Run python yard.py INPUT and python smoke.py.
The existing inputs.py validates a scenario and expands optional seeded
jobs. Use the returned inputs without mutating them.

Every job has an id, an arrival tick, a positive integer duration, and
priority from 0 through 3. Machines can run one job each at the same speed.
Assign waiting jobs to available idle machines in machine-ID order. Pick
the highest priority first, then the earlier arrival, then the lower job
ID in ordinary Python string order. A new job never preempts a running job.

Each outage is [start, end). Its machine suspends any running job at start.
The job keeps its machine and resumes at end with the exact amount of
processing left. It finishes after duration ticks of online processing.
An outage begins before any new assignments at the same tick. A job that
completes exactly at outage start completes normally. A machine that comes
back online can accept a waiting job immediately if it has no suspended job.

At each timestamp emit the following events in order.

1. Completion events, sorted by machine ID.
2. Outage changes, sorted by machine ID.
3. Arrivals, sorted by job ID.
4. New starts, sorted by machine ID.

The returned value is {"events": [...], "finished_at": N}. Every event is
[tick, kind, id] for arrivals (kind "arrive") or outage boundaries (kind
"down" or "up"). Outage IDs are machine IDs. For starts and completions
use [tick, kind, job_id, machine_id] with kind "start" or "finish". Paused
jobs emit no additional start event on resumption. Include all outage
events even if all jobs have already finished. finished_at is the last
job completion tick, or 0 for an empty job list.

The simulator must jump across idle intervals. Valid inputs include
timestamps separated by hundreds of millions of ticks. The fixture uses
half-open intervals and rejects overlapping or adjacent outages on the
same machine. Optional generated jobs derive from the seed using the
supplied implementation in inputs.py. A fresh invocation with identical
input must return identical output.
