import json

from . import policy


RULES = {
    "hold-stage": """
        SELECT holds.request_id AS ref FROM holds JOIN requests ON holds.request_id = requests.id
        WHERE requests.stage <> 'held' OR holds.copy_id IN (
            SELECT copy_id FROM loans WHERE ended IS NULL
        )
    """,
    "missing-hold": """
        SELECT requests.id AS ref FROM requests LEFT JOIN holds ON requests.id = holds.request_id
        WHERE requests.stage = 'held' AND holds.request_id IS NULL
    """,
    "bad-held-copy": """
        SELECT holds.request_id AS ref FROM holds JOIN copies ON holds.copy_id = copies.id
        JOIN requests ON holds.request_id = requests.id
        WHERE copies.condition <> 'good' OR requests.item_id <> copies.item_id
    """,
    "loan-times": """
        SELECT loans.id AS ref FROM loans
        WHERE due <= issued OR (ended IS NOT NULL AND ended < issued)
            OR ((ended IS NULL) <> (disposition IS NULL))
    """,
    "future-ack": """
        SELECT CAST(outbox.id AS TEXT) AS ref FROM outbox
        WHERE acknowledged < at OR acknowledged > (SELECT at FROM clock WHERE id = 1)
    """,
    "expired-hold": """
        SELECT holds.request_id AS ref FROM holds WHERE expires <= (SELECT at FROM clock WHERE id = 1)
    """,
    "future-receipt": """
        SELECT receipts.id AS ref FROM receipts WHERE at > (SELECT at FROM clock WHERE id = 1)
    """,
}


def count_limits(db):
    rows = db.execute(
        """SELECT members.id, members.tier,
            (SELECT COUNT(*) FROM loans WHERE member_id = members.id AND ended IS NULL) AS active,
            (SELECT COUNT(*) FROM holds JOIN requests ON holds.request_id = requests.id
             WHERE requests.member_id = members.id) AS holds
           FROM members ORDER BY members.id"""
    )
    for row in rows:
        limit = policy.lookup(row["tier"]).limit
        if row["active"] + row["holds"] > limit:
            yield {"code": "member-limit", "id": row["id"],
                   "active": row["active"], "holds": row["holds"], "limit": limit}


def broken_payloads(db):
    for row in db.execute("SELECT id, body FROM outbox ORDER BY id"):
        try:
            value = json.loads(row["body"])
        except ValueError:
            value = None
        if not isinstance(value, dict):
            yield {"code": "notice-body", "id": str(row["id"])}


def inspect(db):
    errors = []
    for code, query in RULES.items():
        errors.extend({"code": code, "id": row["ref"]} for row in db.execute(query))
    errors.extend(count_limits(db))
    errors.extend(broken_payloads(db))
    for failure in db.execute("PRAGMA foreign_key_check"):
        errors.append({"code": "reference", "id": f"{failure[0]}:{failure[1]}"})
    return sorted(errors, key=lambda entry: (entry["code"], entry["id"]))


def status(db):
    problems = inspect(db)
    return {"ok": not problems, "violations": problems}
