from . import policy, state


def promote(db, item_id, at):
    copies = iter(state.available(db, item_id))
    for entry in sorted(state.pending(db, item_id), key=lambda row: policy.queue_order(row, at)):
        loans, holds = state.activity(db, entry["member_id"])
        if loans + holds >= policy.lookup(entry["tier"]).limit:
            continue
        selected = next(copies, None)
        if selected is None:
            break
        copy_id = selected["id"]
        expiry = policy.expires(entry["tier"], at)
        db.execute("INSERT INTO holds VALUES (?, ?, ?)", (entry["id"], copy_id, expiry))
        db.execute("UPDATE requests SET stage = 'held' WHERE id = ?", (entry["id"],))
        state.notices(db, at, "held", entry["id"], member=entry["member_id"], copy=copy_id, expiry=expiry)


def release(db, request_id, new_stage, at):
    row = state.request(db, request_id)
    holder = db.execute("SELECT copy_id FROM holds WHERE request_id = ?", (request_id,)).fetchone()
    if holder is not None:
        db.execute("DELETE FROM holds WHERE request_id = ?", (request_id,))
        state.notices(db, at, "released", request_id, copy=holder["copy_id"], stage=new_stage)
    db.execute("UPDATE requests SET stage = ? WHERE id = ?", (new_stage, request_id))
    return row["item_id"]


def discard_expired(db, at):
    rows = db.execute(
        """SELECT holds.request_id, requests.item_id
           FROM holds JOIN requests ON requests.id = holds.request_id
           WHERE expires <= ? ORDER BY expires, holds.request_id""",
        (at,),
    ).fetchall()
    items = set()
    for row in rows:
        items.add(release(db, row["request_id"], "closed", at))
    return items


def reconcile(db, at, touched):
    items = set(touched)
    items.update(discard_expired(db, at))
    for item_id in sorted(items):
        promote(db, item_id, at)
