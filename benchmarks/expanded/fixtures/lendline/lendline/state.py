import json

from .types import DeskError


def select_one(db, statement, arguments, message):
    row = db.execute(statement, arguments).fetchone()
    if row is None:
        raise DeskError(message)
    return row


def member(db, identity):
    return select_one(db, "SELECT * FROM members WHERE id = ?", (identity,), "unknown member")


def item(db, identity):
    return select_one(db, "SELECT * FROM items WHERE id = ?", (identity,), "unknown item")


def copy(db, identity):
    return select_one(db, "SELECT * FROM copies WHERE id = ?", (identity,), "unknown copy")


def request(db, identity):
    return select_one(db, "SELECT * FROM requests WHERE id = ?", (identity,), "unknown request")


def loan(db, identity):
    return select_one(db, "SELECT * FROM loans WHERE id = ?", (identity,), "unknown loan")


def notices(db, at, topic, subject, **body):
    data = json.dumps(body, sort_keys=True, ensure_ascii=True, separators=(",", ":"))
    db.execute("INSERT INTO outbox(at, topic, subject, body) VALUES (?, ?, ?, ?)",
               (at, topic, subject, data))


def available(db, identity):
    return db.execute(
        """SELECT copies.id FROM copies
           LEFT JOIN loans ON copies.id = loans.copy_id AND loans.ended IS NULL
           LEFT JOIN holds ON copies.id = holds.copy_id
           WHERE copies.item_id = ? AND copies.condition = 'good'
             AND loans.id IS NULL AND holds.request_id IS NULL
           ORDER BY copies.id""",
        (identity,),
    ).fetchall()


def assigned_hold(db, copy_id):
    return db.execute(
        """SELECT holds.*, requests.member_id FROM holds JOIN requests ON requests.id = holds.request_id
           WHERE holds.copy_id = ?""",
        (copy_id,),
    ).fetchone()


def active_loan(db, copy_id):
    return db.execute("SELECT * FROM loans WHERE ended IS NULL AND copy_id = ?", (copy_id,)).fetchone()


def activity(db, member_id):
    loans = db.execute("SELECT COUNT(*) FROM loans WHERE member_id = ? AND ended IS NULL", (member_id,))
    holds = db.execute(
        "SELECT COUNT(*) FROM holds JOIN requests ON holds.request_id = requests.id WHERE requests.member_id = ?",
        (member_id,),
    )
    return loans.fetchone()[0], holds.fetchone()[0]


def pending(db, item_id):
    return db.execute(
        """SELECT requests.id, requests.entered, requests.member_id, members.tier
           FROM requests JOIN members ON requests.member_id = members.id
           WHERE requests.item_id = ? AND requests.stage = 'waiting' AND members.enabled = 1
           ORDER BY requests.entered, requests.id""",
        (item_id,),
    ).fetchall()
