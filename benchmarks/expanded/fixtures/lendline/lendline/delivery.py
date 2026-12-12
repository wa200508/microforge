import json

from .types import DeskError, amount, keys, rendered


def acknowledge(db, event):
    keys(event.body, {"notice"})
    identity = amount(event.body["notice"], 1, 2**63 - 1, "notice")
    row = db.execute("SELECT acknowledged FROM outbox WHERE id = ?", (identity,)).fetchone()
    if row is None:
        raise DeskError("unknown notice")
    if row["acknowledged"] is None:
        db.execute("UPDATE outbox SET acknowledged = ? WHERE id = ?", (event.at, identity))
    return set()


def pending(db, topics=None):
    params = ()
    clause = ""
    if topics:
        tokens = sorted(set(topics))
        clause = f" AND topic IN ({', '.join('?' for _ in tokens)})"
        params = tuple(tokens)
    rows = db.execute(
        """SELECT id, at, topic, subject, body FROM outbox WHERE acknowledged IS NULL"""
        + clause + " ORDER BY id",
        params,
    )
    return [{
        "id": row["id"],
        "time": rendered(row["at"]),
        "topic": row["topic"],
        "subject": row["subject"],
        "body": json.loads(row["body"]),
    } for row in rows]


def by_subject(db, subject):
    rows = db.execute(
        "SELECT * FROM outbox WHERE subject = ? ORDER BY id", (subject,)
    )
    return [
        {"id": row["id"], "topic": row["topic"], "time": rendered(row["at"]),
         "delivered": rendered(row["acknowledged"]) if row["acknowledged"] is not None else None,
         "body": json.loads(row["body"])}
        for row in rows
    ]
