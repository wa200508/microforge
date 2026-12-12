"""SQLite queue with persistent leases and transactional resource accounting."""
import json
import re
import sqlite3
from collections import Counter
from contextlib import closing, contextmanager
from uuid import uuid4

BAD = ("failed", "cancelled", "cancelling", "blocked")


def identifier(value):
    if not isinstance(value, str) or not re.fullmatch(r"[a-z][a-z0-9-]{0,23}", value):
        raise ValueError("invalid identifier")
    return value


def integer(value, low, high):
    if type(value) is not int or not low <= value <= high:
        raise ValueError("out of range")
    return value


def mapping(value, limits=None):
    if not isinstance(value, dict):
        raise ValueError("expected resource mapping")
    result = {}
    for key, units in value.items():
        high = 1000 if limits is None else limits.get(key, 0)
        result[identifier(key)] = integer(units, 1, high)
    return result


class Scheduler:
    def __init__(self, path, limits):
        self.path = path
        self.limits = mapping(limits)
        with self.transaction() as db:
            db.execute("CREATE TABLE IF NOT EXISTS configuration (k INTEGER PRIMARY KEY, payload TEXT NOT NULL)")
            db.execute("""CREATE TABLE IF NOT EXISTS jobs (
                id TEXT PRIMARY KEY, requirements TEXT, priority INTEGER, maximum INTEGER,
                attempts INTEGER DEFAULT 0, state TEXT DEFAULT 'pending', worker TEXT,
                lease TEXT UNIQUE, dependencies TEXT
            )""")
            declaration = json.dumps(self.limits, sort_keys=True)
            db.execute("INSERT OR IGNORE INTO configuration VALUES (1, ?)", (declaration,))
            if db.execute("SELECT payload FROM configuration WHERE k=1").fetchone()[0] != declaration:
                raise ValueError("incompatible resource configuration")

    @contextmanager
    def transaction(self):
        with closing(sqlite3.connect(self.path, timeout=10, isolation_level=None)) as db:
            db.row_factory = sqlite3.Row
            db.execute("BEGIN IMMEDIATE")
            try:
                yield db
                db.commit()
            except BaseException:
                db.rollback()
                raise

    def add(self, id, *, dependencies=(), resources=None, priority=0, max_attempts=1):
        identifier(id)
        if not isinstance(dependencies, (tuple, list)):
            raise ValueError("expected dependency sequence")
        deps = [identifier(value) for value in dependencies]
        if len(set(deps)) != len(deps):
            raise ValueError("duplicate dependency")
        units = mapping({} if resources is None else resources, self.limits)
        integer(priority, -1000, 1000)
        integer(max_attempts, 1, 1000)
        with self.transaction() as db:
            existing = self.states(db)
            if id in existing or not set(deps) <= existing.keys():
                raise ValueError("duplicate or unknown dependency")
            db.execute("INSERT INTO jobs(id,requirements,priority,maximum,dependencies) VALUES (?,?,?,?,?)",
                       (id, json.dumps(units), priority, max_attempts, json.dumps(deps)))
            self.propagate(db)

    @staticmethod
    def states(db):
        return dict(db.execute("SELECT id,state FROM jobs"))

    @classmethod
    def propagate(cls, db):
        rows = db.execute("SELECT id,dependencies FROM jobs WHERE state='pending'").fetchall()
        states = cls.states(db)
        while True:
            invalid = [row["id"] for row in rows if states[row["id"]] == "pending"
                       and any(states[dependency] in BAD for dependency in json.loads(row["dependencies"]))]
            if not invalid:
                return
            for identity in invalid:
                states[identity] = "blocked"
                db.execute("UPDATE jobs SET state='blocked' WHERE id=?", (identity,))

    def claim(self, worker):
        identifier(worker)
        with self.transaction() as db:
            used = Counter()
            for row in db.execute("SELECT requirements FROM jobs WHERE state IN ('running','cancelling')"):
                used.update(json.loads(row["requirements"]))
            existing = self.states(db)
            jobs = db.execute("SELECT * FROM jobs WHERE state='pending' ORDER BY priority DESC,id")
            for row in jobs:
                if any(existing[dep] != "succeeded" for dep in json.loads(row["dependencies"])):
                    continue
                if any(used[key] + amount > self.limits[key]
                       for key, amount in json.loads(row["requirements"]).items()):
                    continue
                lease = uuid4().hex
                attempt = row["attempts"] + 1
                db.execute("UPDATE jobs SET state='running',attempts=?,worker=?,lease=? WHERE id=?",
                           (attempt, worker, lease, row["id"]))
                return {"id": row["id"], "attempt": attempt, "lease": lease}
        return None

    def finish(self, worker, lease, *, success):
        identifier(worker)
        if not isinstance(lease, str) or type(success) is not bool:
            raise ValueError("invalid completion")
        with self.transaction() as db:
            row = db.execute("SELECT * FROM jobs WHERE worker=? AND lease=?", (worker, lease)).fetchone()
            if row is None:
                raise ValueError("stale lease")
            state = "cancelled" if row["state"] == "cancelling" else (
                "succeeded" if success else "pending" if row["attempts"] < row["maximum"] else "failed"
            )
            self.update(db, row["id"], state)
            self.propagate(db)

    @staticmethod
    def update(db, identity, state):
        db.execute("UPDATE jobs SET state=?,worker=NULL,lease=NULL WHERE id=?", (state, identity))

    def cancel(self, id):
        identifier(id)
        with self.transaction() as db:
            previous = self.states(db)
            if id not in previous:
                raise ValueError("unknown job")
            state = previous[id]
            if state == "pending":
                self.update(db, id, "cancelled")
            elif state == "running":
                db.execute("UPDATE jobs SET state='cancelling' WHERE id=?", (id,))
            else:
                return False
            self.propagate(db)
            return True

    def recover(self):
        with self.transaction() as db:
            running = db.execute("SELECT * FROM jobs WHERE state IN ('running','cancelling')").fetchall()
            for row in running:
                state = "cancelled" if row["state"] == "cancelling" else (
                    "pending" if row["attempts"] < row["maximum"] else "failed"
                )
                self.update(db, row["id"], state)
            self.propagate(db)

    def inspect(self):
        with self.transaction() as db:
            return {row["id"]: {name: row[name] for name in ("state", "attempts", "worker")}
                    for row in db.execute("SELECT id,state,attempts,worker FROM jobs ORDER BY id")}
