from dataclasses import dataclass


@dataclass(frozen=True)
class Entry:
    key: str
    order_id: str
    cents: int


class Ledger:
    def __init__(self):
        self.by_key = {}

    def record(self, key, order_id, cents):
        entry = Entry(key, order_id, cents)
        existing = self.by_key.get(key)
        if existing is not None and existing != entry:
            raise ValueError("idempotency key reused")
        self.by_key[key] = entry
        return entry

    def balance(self, order_id):
        return sum(e.cents for e in self.by_key.values() if e.order_id == order_id)
