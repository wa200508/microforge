from collections import Counter
import re


class Invalid(ValueError):
    pass


def identifier(value):
    if not isinstance(value, str) or not re.fullmatch(r"[a-z][a-z0-9-]{0,23}", value):
        raise Invalid()
    return value


def integer(value, minimum, maximum=10**12):
    if type(value) is not int or not minimum <= value <= maximum:
        raise Invalid()
    return value


def row(db, table, identity):
    result = db.execute(f"SELECT * FROM {table} WHERE id = ?", (identifier(identity),)).fetchone()
    if result is None:
        raise Invalid()
    return result


def parts(db, item):
    return dict(db.execute("SELECT part, units FROM bills WHERE parent = ? ORDER BY part", (item,)))


def walk(db, identity, seen, *, require_recipe):
    if identity in seen:
        raise Invalid()
    record = row(db, "items", identity)
    if record["kind"] == "raw":
        return Counter({identity: 1})
    recipe = parts(db, identity)
    if require_recipe and not recipe:
        raise Invalid()
    raw = Counter()
    for child, size in recipe.items():
        raw.update({part: units * size for part, units in
                    walk(db, child, seen | {identity}, require_recipe=require_recipe).items()})
    return raw


def item(db, id, kind):
    if kind not in ("raw", "assembly"):
        raise Invalid()
    db.execute("INSERT INTO items(id, kind) VALUES (?, ?)", (identifier(id), kind))


def stock(db, item):
    record = row(db, "items", item)
    held = db.execute("SELECT COALESCE(SUM(units),0) FROM holds WHERE part = ?", (item,)).fetchone()[0]
    expected = db.execute("SELECT COALESCE(SUM(qty-received),0) FROM purchases WHERE item = ?", (item,)).fetchone()[0]
    return dict(on_hand=record["qty"], reserved=held, available=record["qty"] - held,
                expected=expected, value=record["value"])


def purchase(db, id, item, qty, unit_cost):
    if row(db, "items", item)["kind"] != "raw":
        raise Invalid()
    db.execute("INSERT INTO purchases(id,item,qty,unit_cost) VALUES (?, ?, ?, ?)",
               (identifier(id), item, integer(qty, 1, 100000), integer(unit_cost, 0)))


def change_stock(db, item, quantity, value):
    db.execute("UPDATE items SET qty=qty+?, value=value+? WHERE id=?", (quantity, value, item))


def receive(db, id, qty):
    order = row(db, "purchases", id)
    integer(qty, 1, order["qty"] - order["received"])
    change_stock(db, order["item"], qty, qty * order["unit_cost"])
    db.execute("UPDATE purchases SET received=received+? WHERE id=?", (qty, id))


def bom(db, item, parts):
    if row(db, "items", item)["kind"] != "assembly" or not isinstance(parts, dict) or not parts:
        raise Invalid()
    values = [(item, row(db, "items", part)["id"], integer(size, 1, 100000)) for part, size in parts.items()]
    db.execute("DELETE FROM bills WHERE parent=?", (item,))
    db.executemany("INSERT INTO bills VALUES (?, ?, ?)", values)
    walk(db, item, set(), require_recipe=False)


def explode(db, item, qty):
    integer(qty, 1, 100000)
    return {"raw": {part: count * qty for part, count in walk(db, item, set(), require_recipe=True).items()}}


def machine(db, id, rate):
    db.execute("INSERT INTO machines VALUES (?, ?)", (identifier(id), integer(rate, 0)))


def work(db, id, item, qty):
    if row(db, "items", item)["kind"] != "assembly":
        raise Invalid()
    integer(qty, 1, 100000)
    recipe = parts(db, item)
    if not recipe:
        raise Invalid()
    db.execute("INSERT INTO works(id,item,qty,status) VALUES (?, ?, ?, 'planned')", (identifier(id), item, qty))
    db.executemany("INSERT INTO requirements VALUES (?, ?, ?)",
                   ((id, part, units * qty) for part, units in recipe.items()))


def requirements(db, id):
    return dict(db.execute("SELECT part, units FROM requirements WHERE work_id=?", (id,)))


def work_state(db, id, states):
    entry = row(db, "works", id)
    if entry["status"] not in states:
        raise Invalid()
    return entry


def reserve(db, id):
    work_state(db, id, ("planned",))
    requested = requirements(db, id)
    if any(stock(db, part)["available"] < units for part, units in requested.items()):
        raise Invalid()
    db.executemany("INSERT INTO holds VALUES (?, ?, ?)",
                   ((id, part, units) for part, units in requested.items()))
    db.execute("UPDATE works SET status='reserved' WHERE id=?", (id,))


def schedule(db, id, machine, start, end):
    work_state(db, id, ("reserved",))
    row(db, "machines", machine)
    integer(start, 0)
    integer(end, start + 1)
    conflict = db.execute(
        "SELECT 1 FROM works WHERE machine=? AND status IN ('scheduled','running','completed') "
        "AND start < ? AND end > ?", (machine, end, start)
    ).fetchone()
    if conflict:
        raise Invalid()
    db.execute("UPDATE works SET machine=?, start=?, end=?, status='scheduled' WHERE id=?",
               (machine, start, end, id))


def start(db, id):
    work_state(db, id, ("scheduled",))
    db.execute("UPDATE works SET status='running' WHERE id=?", (id,))


def complete(db, id):
    entry = work_state(db, id, ("running",))
    holds = dict(db.execute("SELECT part, units FROM holds WHERE work_id=?", (id,)))
    if holds != requirements(db, id):
        raise Invalid()
    cost = (entry["end"] - entry["start"]) * row(db, "machines", entry["machine"])["rate"]
    for part, units in holds.items():
        previous = row(db, "items", part)
        if previous["qty"] < units:
            raise Invalid()
        deducted = previous["value"] * units // previous["qty"]
        change_stock(db, part, -units, -deducted)
        cost += deducted
    change_stock(db, entry["item"], entry["qty"], cost)
    db.execute("DELETE FROM holds WHERE work_id=?", (id,))
    db.execute("UPDATE works SET status='completed', cost=? WHERE id=?", (cost, id))


def cancel(db, id):
    work_state(db, id, ("planned", "reserved", "scheduled", "running"))
    db.execute("DELETE FROM holds WHERE work_id=?", (id,))
    db.execute("UPDATE works SET status='cancelled', machine=NULL, start=NULL, end=NULL WHERE id=?", (id,))


def order(db, id):
    entry = dict(row(db, "works", id))
    entry.pop("id")
    entry["requirements"] = requirements(db, id)
    return entry
