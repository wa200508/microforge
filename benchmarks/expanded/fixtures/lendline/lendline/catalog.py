from . import allocation, policy, state
from .types import DeskError, key, keys, label


def new_item(db, event):
    keys(event.body, {"item", "display", "category"})
    identity = key(event.body["item"], "item")
    category = key(event.body["category"], "category")
    db.execute("INSERT INTO items (id, display, category) VALUES (?, ?, ?)",
               (identity, label(event.body["display"]), category))
    return {identity}


def new_copy(db, event):
    keys(event.body, {"copy", "item"})
    copy_id = key(event.body["copy"], "copy")
    item_id = state.item(db, key(event.body["item"], "item"))["id"]
    db.execute("INSERT INTO copies VALUES (?, ?, 'good')", (copy_id, item_id))
    return {item_id}


def change_condition(db, event):
    keys(event.body, {"copy", "condition"})
    current = state.copy(db, key(event.body["copy"], "copy"))
    condition = event.body["condition"]
    if condition not in ("good", "repair", "retired"):
        raise DeskError("unknown copy condition")
    if current["condition"] == "retired" or state.active_loan(db, current["id"]):
        raise DeskError("cannot change condition")
    holder = state.assigned_hold(db, current["id"])
    if holder is not None and condition != "good":
        allocation.release(db, holder["request_id"], "waiting", event.at)
    db.execute("UPDATE copies SET condition = ? WHERE id = ?", (condition, current["id"]))
    state.notices(db, event.at, "condition", current["id"], condition=condition)
    return {current["item_id"]}


def register(db, event):
    keys(event.body, {"member", "display", "tier"})
    member_id = key(event.body["member"], "member")
    tier = event.body["tier"]
    if not isinstance(tier, str) or tier not in policy.TIERS:
        raise DeskError("unknown tier")
    db.execute("INSERT INTO members (id, display, tier) VALUES (?, ?, ?)",
               (member_id, label(event.body["display"]), tier))
    return set()


def set_enabled(db, event):
    keys(event.body, {"member", "enabled"})
    values = event.body
    member_id = state.member(db, key(values["member"], "member"))["id"]
    enabled = values["enabled"]
    if type(enabled) is not bool:
        raise DeskError("enabled must be boolean")
    db.execute("UPDATE members SET enabled = ? WHERE id = ?", (int(enabled), member_id))
    rows = db.execute(
        "SELECT id, item_id FROM requests WHERE member_id = ? AND stage IN ('waiting', 'held') ORDER BY id",
        (member_id,),
    ).fetchall()
    if not enabled:
        for row in rows:
            allocation.release(db, row["id"], "closed", event.at)
    state.notices(db, event.at, "member-enabled", member_id, enabled=enabled)
    return {row["item_id"] for row in rows}
