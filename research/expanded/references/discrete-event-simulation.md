# Sparse-event scheduling outline

Maintain one clock and jump to the minimum timestamp of the next external
event or pending completion. External events include job arrivals and
outage boundaries. A waiting-job priority queue orders assignment without
advancing time. Machine state records availability, assigned job, and
remaining work when paused.

At one timestamp, process all due completions, then outage transitions,
then arrivals, then assignments. Sort within each phase using the task's
tie-breaking rules. A paused machine keeps its job and saves the difference
between its completion time and the current time. Cancel that pending
completion and schedule a new one on resumption. If completion events are
kept in a heap, validate each event against current machine state before
accepting it. Continue processing external boundaries even after the last
job finishes. Calculate the return value from the completion events.
