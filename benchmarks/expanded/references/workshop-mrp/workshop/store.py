import sqlite3
from contextlib import contextmanager

SCHEMA = """
CREATE TABLE IF NOT EXISTS items(
  id TEXT PRIMARY KEY, kind TEXT NOT NULL, qty INTEGER NOT NULL DEFAULT 0, value INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS bills(
  parent TEXT REFERENCES items, part TEXT REFERENCES items, units INTEGER NOT NULL,
  PRIMARY KEY(parent, part)
);
CREATE TABLE IF NOT EXISTS purchases(
  id TEXT PRIMARY KEY, item TEXT REFERENCES items, qty INTEGER NOT NULL, unit_cost INTEGER NOT NULL,
  received INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS machines(id TEXT PRIMARY KEY, rate INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS works(
  id TEXT PRIMARY KEY, item TEXT REFERENCES items, qty INTEGER NOT NULL, status TEXT NOT NULL,
  machine TEXT REFERENCES machines, start INTEGER, end INTEGER, cost INTEGER
);
CREATE TABLE IF NOT EXISTS requirements(
  work_id TEXT REFERENCES works, part TEXT REFERENCES items, units INTEGER NOT NULL,
  PRIMARY KEY(work_id, part)
);
CREATE TABLE IF NOT EXISTS holds(
  work_id TEXT REFERENCES works, part TEXT REFERENCES items, units INTEGER NOT NULL,
  PRIMARY KEY(work_id, part)
);
"""


def connect(path):
    db = sqlite3.connect(path, isolation_level=None)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys = ON")
    db.executescript(SCHEMA)
    return db


@contextmanager
def transaction(db):
    db.execute("BEGIN IMMEDIATE")
    try:
        yield
        db.commit()
    except BaseException:
        db.rollback()
        raise
