from collections import Counter
from itertools import groupby

from . import delivery, state
from .types import rendered


def desk_view(db):
    inventory = []
    for row in db.execute("SELECT * FROM items ORDER BY id"):
        item_id = row["id"]
        requests = db.execute("SELECT stage FROM requests WHERE item_id = ?", (item_id,))
        queue = Counter(entry["stage"] for entry in requests)
        inventory.append({
            "item": item_id, "display": row["display"], "category": row["category"],
            "available": [copy["id"] for copy in state.available(db, item_id)],
            "waiting": queue["waiting"], "held": queue["held"], "fulfilled": queue["fulfilled"],
        })
    loans = [{
        "loan": row["id"], "member": row["member_id"], "copy": row["copy_id"],
        "issued": rendered(row["issued"]), "due": rendered(row["due"]),
    } for row in db.execute("SELECT * FROM loans WHERE ended IS NULL ORDER BY id")]
    receipts = db.execute("SELECT COUNT(*) FROM receipts").fetchone()[0]
    return {"inventory": inventory, "open_loans": loans, "receipts": receipts,
            "pending_notices": delivery.pending(db)}


def queue_view(db, category=None):
    grouped = []
    view = desk_view(db)
    items = sorted(view["inventory"], key=lambda row: (row["category"], row["item"]))
    for name, current in groupby(items, key=lambda row: row["category"]):
        if category is not None and name != category:
            continue
        records = list(current)
        grouped.append({
            "category": name, "items": len(records), "waiting": sum(row["waiting"] for row in records),
            "held": sum(row["held"] for row in records),
            "ready": sum(len(row["available"]) for row in records),
        })
    return grouped


def member_view(db, member_id):
    member = state.member(db, member_id)
    loans, holds = state.activity(db, member["id"])
    requests = db.execute(
        "SELECT id, item_id, stage, source FROM requests WHERE member_id = ? ORDER BY id", (member_id,)
    )
    return {"member": member_id, "display": member["display"], "tier": member["tier"],
            "enabled": bool(member["enabled"]), "loan_count": loans, "hold_count": holds,
            "requests": [dict(row) for row in requests]}


def late_view(db, at):
    rows = db.execute("SELECT id, member_id, copy_id, due FROM loans WHERE ended IS NULL AND due < ? "
                      "ORDER BY due, id", (at,))
    return [{"loan": row["id"], "member": row["member_id"], "copy": row["copy_id"],
             "due": rendered(row["due"]), "seconds_late": at - row["due"]} for row in rows]
