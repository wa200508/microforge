import sqlite3
from dataclasses import dataclass

from . import allocation, catalog, circulation, delivery, ingest, schema
from .types import DeskError


@dataclass
class Summary:
    applied: int = 0
    duplicates: int = 0
    at: int | None = None


OPERATIONS = {
    "item": catalog.new_item,
    "copy": catalog.new_copy,
    "condition": catalog.change_condition,
    "register": catalog.register,
    "enabled": catalog.set_enabled,
    "request": circulation.request,
    "cancel": circulation.cancel,
    "borrow": circulation.borrow,
    "return": circulation.receive,
    "advance": circulation.advance,
    "ack": delivery.acknowledge,
}


def handle(db, event, result):
    signature = ingest.fingerprint(event)
    existing = db.execute("SELECT fingerprint FROM receipts WHERE id = ?", (event.eid,)).fetchone()
    if existing is not None:
        if existing["fingerprint"] != signature:
            raise DeskError(f"conflicting receipt {event.eid}")
        result.duplicates += 1
        return
    if result.at is not None and event.at < result.at:
        raise DeskError("the desk clock cannot move backwards")
    action = OPERATIONS.get(event.kind)
    if action is None:
        raise DeskError(f"unknown event {event.kind}")
    expired = allocation.discard_expired(db, event.at)
    touched = action(db, event)
    allocation.reconcile(db, event.at, expired | touched)
    db.execute("INSERT INTO receipts VALUES (?, ?, ?, ?)", (event.eid, signature, event.at, event.kind))
    db.execute("UPDATE clock SET at = ? WHERE id = 1", (event.at,))
    result.applied += 1
    result.at = event.at


def apply_batch(db, events):
    with schema.transaction(db):
        clock = db.execute("SELECT at FROM clock WHERE id = 1").fetchone()[0]
        result = Summary(at=clock)
        for event in events:
            try:
                handle(db, event, result)
            except sqlite3.IntegrityError as exc:
                raise DeskError(f"invalid state for {event.eid}: {exc}") from exc
        return result
