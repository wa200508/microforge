from . import allocation, policy, state
from .types import DeskError, key, keys


def waiting_items(db, member_id):
    rows = db.execute("SELECT DISTINCT item_id FROM requests WHERE member_id = ? AND stage = 'waiting'", (member_id,))
    return {row["item_id"] for row in rows}


def request(db, event):
    data = event.body
    keys(data, {"request", "member", "item"}, {"source"})
    member = state.member(db, key(data["member"], "member"))
    if not member["enabled"]:
        raise DeskError("disabled borrower")
    item_id = state.item(db, key(data["item"], "item"))["id"]
    request_id = key(data["request"], "request")
    source = key(data.get("source", "desk"), "source")
    db.execute(
        "INSERT INTO requests (id, member_id, item_id, entered, source, stage) VALUES (?, ?, ?, ?, ?, 'waiting')",
        (request_id, member["id"], item_id, event.at, source),
    )
    return {item_id}


def cancel(db, event):
    keys(event.body, {"request"})
    request = state.request(db, key(event.body["request"], "request"))
    if request["stage"] not in ("waiting", "held"):
        raise DeskError("request already closed")
    item_id = allocation.release(db, request["id"], "closed", event.at)
    return {item_id} | waiting_items(db, request["member_id"])


def borrow(db, event):
    data = event.body
    keys(data, {"loan", "member", "copy"})
    member = state.member(db, key(data["member"], "member"))
    copy = state.copy(db, key(data["copy"], "copy"))
    if not member["enabled"] or copy["condition"] != "good" or state.active_loan(db, copy["id"]):
        raise DeskError("borrow unavailable")
    holder = state.assigned_hold(db, copy["id"])
    if holder is not None and holder["member_id"] != member["id"]:
        raise DeskError("copy reserved for another member")
    loans, holds = state.activity(db, member["id"])
    if loans + holds - int(holder is not None) >= policy.lookup(member["tier"]).limit:
        raise DeskError("borrower limit")
    if holder is not None:
        allocation.release(db, holder["request_id"], "fulfilled", event.at)
    loan_id = key(data["loan"], "loan")
    deadline = policy.due(member["tier"], event.at)
    db.execute(
        "INSERT INTO loans (id, member_id, copy_id, issued, due) VALUES (?, ?, ?, ?, ?)",
        (loan_id, member["id"], copy["id"], event.at, deadline),
    )
    state.notices(db, event.at, "borrowed", loan_id, member=member["id"], copy=copy["id"], due=deadline)
    return {copy["item_id"]}


def receive(db, event):
    data = event.body
    keys(data, {"loan"}, {"condition"})
    loan = state.loan(db, key(data["loan"], "loan"))
    if loan["ended"] is not None:
        raise DeskError("loan already closed")
    condition = data.get("condition", "good")
    if condition not in ("good", "repair", "retired"):
        raise DeskError("unknown return condition")
    db.execute("UPDATE loans SET ended = ?, disposition = ? WHERE id = ?", (event.at, condition, loan["id"]))
    db.execute("UPDATE copies SET condition = ? WHERE id = ?", (condition, loan["copy_id"]))
    copy = state.copy(db, loan["copy_id"])
    state.notices(db, event.at, "returned", loan["id"], copy=copy["id"], condition=condition,
                  late=event.at > loan["due"])
    return {copy["item_id"]} | waiting_items(db, loan["member_id"])


def advance(db, event):
    keys(event.body, set())
    return {row[0] for row in db.execute("SELECT DISTINCT item_id FROM requests WHERE stage = 'waiting'")}
