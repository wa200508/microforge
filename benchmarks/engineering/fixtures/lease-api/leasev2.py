from dataclasses import dataclass


class StaleLease(Exception):
    pass


@dataclass(frozen=True)
class Lease:
    ticket: int
    payload: str


class Pool:
    def __init__(self, values, stale_at_ack=()):
        self._available = dict(enumerate(values))
        self._leased = {}
        self._stale = set(stale_at_ack)

    def acquire(self, *, limit):
        if type(limit) is not int or not 1 <= limit <= 50:
            raise ValueError("invalid acquisition limit")
        acquired = []
        for ticket in list(self._available)[:limit]:
            lease = Lease(ticket, self._available.pop(ticket))
            self._leased[ticket] = lease
            acquired.append(lease)
        return acquired

    def ack(self, lease):
        self._drop(lease)
        if lease.ticket in self._stale:
            raise StaleLease(lease.ticket)

    def retry(self, lease, *, delay_seconds):
        if delay_seconds < 0:
            raise ValueError("invalid delay")
        self._drop(lease)

    def _drop(self, lease):
        if self._leased.get(lease.ticket) is not lease:
            raise StaleLease(lease.ticket)
        del self._leased[lease.ticket]
