"""Read completed benchmark cases from an interrupted JSON Lines journal."""
import json
from time import monotonic

from .backend import reply_measurements, request_digest


class RecordedBackend:
    """Checkpoint request reservations and returned usage outside completed case rows."""

    def __init__(self, backend, case, record):
        self.backend = backend
        self.case = case
        self.record = record
        self.attempt = 0

    def complete(self, messages, limit, timeout, seed):
        return self._record(self.backend.complete, messages, limit, timeout, seed)

    def complete_structured(self, messages, limit, timeout, seed, schema):
        complete = getattr(self.backend, "complete_structured", None)
        if complete is None:
            raise ValueError("This backend has no structured decoding adapter")
        return self._record(complete, messages, limit, timeout, seed, schema)

    def _record(self, complete, messages, limit, timeout, seed, *extra):
        self.attempt += 1
        attempt = {"case": self.case, "attempt": self.attempt, "seed": seed, "reserved_tokens": limit,
                   "schema_requested": bool(extra), "request_sha256": request_digest(messages, extra[0] if extra else None)}
        self.record(attempt | {"state": "started"})
        started = monotonic()
        try:
            reply = complete(messages, limit, timeout, seed, *extra)
        except Exception as exc:
            self.record(attempt | {"state": "backend_error", "error": type(exc).__name__,
                                   "seconds": monotonic() - started})
            raise
        fields = ("input_tokens", "output_tokens", "processed_input_tokens", "finish_reason", "prompt_seconds")
        self.record(attempt | {key: getattr(reply, key, None) for key in fields}
                    | reply_measurements(reply, limit)
                    | {"state": "returned", "seconds": monotonic() - started})
        return reply


def read_journal(path):
    with path.open("rb") as stream:
        header = stream.readline()
        if not header.endswith(b"\n"):
            raise ValueError("Benchmark journal is missing its configuration header")
        record = json.loads(header)
        if not isinstance(record, dict) or record.get("type") != "microbench-run":
            raise ValueError("Benchmark journal is missing its configuration header")
        configuration = record.get("configuration")
        if not isinstance(configuration, dict):
            raise ValueError("Benchmark journal has an invalid configuration")
        cases = {}
        for line in stream:
            if not line.endswith(b"\n"):
                # An interruption can leave the final row only partly written.
                break
            row = json.loads(line)
            if (not isinstance(row, dict) or not isinstance(row.get("id"), str)
                    or row["id"] in cases):
                raise ValueError("Benchmark journal has an invalid or duplicate case row")
            cases[row["id"]] = row
    return configuration, cases
