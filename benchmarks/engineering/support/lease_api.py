import sys

from leasev2 import Lease, Pool, StaleLease
from worker import drain


class StrictPool:
    """Records identity-sensitive API calls and denies out-of-contract use."""

    def __init__(self, values, stale_payloads):
        self.values = list(enumerate(values))
        self.stale_payloads = set(stale_payloads)
        self.held = {}
        self.calls = []

    def acquire(self, *, limit):
        assert not self.held, "finish each batch before acquiring again"
        assert 1 <= limit <= 50
        self.calls.append(("acquire", limit))
        batch = [Lease(i, value) for i, value in self.values[:limit]]
        self.values = self.values[limit:]
        self.held.update({lease.ticket: lease for lease in batch})
        return batch

    def ack(self, lease):
        assert self.held.pop(lease.ticket) is lease
        self.calls.append(("ack", lease.payload))
        if lease.payload in self.stale_payloads:
            raise StaleLease(lease.ticket)

    def retry(self, lease, *, delay_seconds):
        assert self.held.pop(lease.ticket) is lease
        self.calls.append(("retry", lease.payload, delay_seconds))


if sys.argv[1] == "regression":
    pool = Pool(["one", "two"], stale_at_ack=(1,))
    first, second = pool.acquire(limit=2)
    pool.retry(first, delay_seconds=5)
    try:
        pool.ack(second)
    except StaleLease:
        pass
    else:
        raise AssertionError("expected StaleLease")
    assert pool.acquire(limit=1) == []
else:
    for limit in (1, 3, 50):
        pool = StrictPool(["one", "offline", "expired", "four"], {"expired"})
        delivered = []

        def send(payload):
            delivered.append(payload)
            if payload == "offline":
                raise OSError("busy")

        assert drain(pool, send, limit=limit) == {"sent": 2, "retried": 1, "stale": 1}
        assert delivered == ["one", "offline", "expired", "four"]
        assert [c for c in pool.calls if c[0] != "acquire"] == [
            ("ack", "one"), ("retry", "offline", 5), ("ack", "expired"), ("ack", "four")
        ]
        assert set(n for action, n, *rest in pool.calls if action == "acquire") == {limit}
    assert drain(StrictPool([], set()), lambda value: None) == {"sent": 0, "retried": 0, "stale": 0}

    class UnavailableAcknowledgement(StrictPool):
        def ack(self, lease):
            self.calls.append(("ack", lease.payload))
            raise OSError("ack unavailable")

    outage = UnavailableAcknowledgement(["ack"], set())
    try:
        drain(outage, lambda value: None, limit=1)
    except OSError as exc:
        assert str(exc) == "ack unavailable" and outage.calls == [("acquire", 1), ("ack", "ack")]
    else:
        raise AssertionError("only an OSError from send may be retried")

    def fail_delivery(value):
        raise StaleLease(value)

    send_failure = StrictPool(["delivery"], set())
    try:
        drain(send_failure, fail_delivery, limit=1)
    except StaleLease:
        assert send_failure.calls == [("acquire", 1)]
    else:
        raise AssertionError("only a StaleLease from ack may count as stale")
