# Lease batch API, v2

Version 2 replaced `while source.get()` with a lease-based API. Integrations
should depend on the public surface in this document. The checked-in pool is an
offline implementation of that surface.

- `pool.acquire(limit=N)` returns at most N distinct Lease objects. N is
  1–50. An empty list is the end of the current drain.
- `lease.payload` is the string to deliver. The lease object is the handle
  required by acknowledgement and retry calls.
- `pool.ack(lease)` completes the delivery. If it raises
  `leasev2.StaleLease`, the caller no longer owns the lease and must never
  acknowledge or retry it again.
- `pool.retry(lease, delay_seconds=N)` transfers ownership back to the pool
  and schedules a delayed retry. It is not part of the current drain.
- Do not assume anything about the pool's type, internal state, or access
  to batch items beyond this contract.
