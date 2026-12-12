import sqlite3
from contextlib import contextmanager


SCHEMA = """
CREATE TABLE IF NOT EXISTS items (
    id TEXT PRIMARY KEY,
    display TEXT NOT NULL,
    category TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS members (
    id TEXT PRIMARY KEY,
    display TEXT NOT NULL,
    tier TEXT NOT NULL CHECK (tier IN ('guest', 'member', 'steward')),
    enabled INTEGER NOT NULL DEFAULT 1 CHECK (enabled IN (0, 1))
);
CREATE TABLE IF NOT EXISTS copies (
    id TEXT PRIMARY KEY,
    item_id TEXT NOT NULL REFERENCES items,
    condition TEXT NOT NULL CHECK (condition IN ('good', 'repair', 'retired'))
);
CREATE TABLE IF NOT EXISTS receipts (
    id TEXT PRIMARY KEY,
    fingerprint TEXT NOT NULL,
    at INTEGER NOT NULL,
    command TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS clock (
    id INTEGER PRIMARY KEY CHECK(id = 1),
    at INTEGER NOT NULL
);
INSERT OR IGNORE INTO clock VALUES (1, -62135596800);
CREATE TABLE IF NOT EXISTS requests (
    id TEXT PRIMARY KEY,
    member_id TEXT NOT NULL REFERENCES members,
    item_id TEXT NOT NULL REFERENCES items,
    entered INTEGER NOT NULL,
    source TEXT NOT NULL,
    stage TEXT NOT NULL CHECK(stage IN ('waiting', 'held', 'fulfilled', 'closed'))
);
CREATE UNIQUE INDEX IF NOT EXISTS one_pending_per_member_item ON requests(member_id, item_id)
    WHERE stage IN ('waiting', 'held');
CREATE INDEX IF NOT EXISTS request_queue ON requests(item_id, stage, entered, id);
CREATE TABLE IF NOT EXISTS holds (
    request_id TEXT PRIMARY KEY REFERENCES requests,
    copy_id TEXT NOT NULL UNIQUE REFERENCES copies,
    expires INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS loans (
    id TEXT PRIMARY KEY,
    member_id TEXT NOT NULL REFERENCES members,
    copy_id TEXT NOT NULL REFERENCES copies,
    issued INTEGER NOT NULL,
    due INTEGER NOT NULL,
    ended INTEGER,
    disposition TEXT
);
CREATE UNIQUE INDEX IF NOT EXISTS open_copy_loan ON loans(copy_id) WHERE ended IS NULL;
CREATE TABLE IF NOT EXISTS outbox (
    id INTEGER PRIMARY KEY,
    at INTEGER NOT NULL,
    topic TEXT NOT NULL,
    subject TEXT NOT NULL,
    body TEXT NOT NULL,
    acknowledged INTEGER
);
CREATE INDEX IF NOT EXISTS pending_notice ON outbox(acknowledged, id);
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
