"""Import recorded material counts and recover interrupted receipt publication."""
import argparse
import hashlib
import json
import os
import re
import sqlite3
from contextlib import closing
from pathlib import Path


def stop(point):
    if os.environ.get("QUARRY_STOP") == point:
        os._exit(75)


def records(raw):
    items = json.loads(raw.decode("utf-8"))
    if not isinstance(items, list):
        raise ValueError("Expected an array")
    for row in items:
        if (not isinstance(row, dict) or row.keys() != {"material", "units"} or
                not isinstance(row["material"], str) or not row["material"] or
                type(row["units"]) is not int or not 0 < row["units"] < 2**63):
            raise ValueError("Invalid load")
    return items


def connect(root):
    conn = sqlite3.connect(root / "quarry.db")
    with conn:
        conn.execute("CREATE TABLE IF NOT EXISTS loads(batch TEXT, material TEXT, units INTEGER)")
        conn.execute("""CREATE TABLE IF NOT EXISTS imports(
            batch TEXT PRIMARY KEY, rows INTEGER NOT NULL, sha TEXT NOT NULL, published INTEGER NOT NULL
        )""")
    return conn


def publish(root, conn, batch, rows, sha):
    value = {"batch": batch, "rows": rows, "sha256": sha}
    output = root / "receipts"
    output.mkdir(exist_ok=True)
    target = output / f"{batch}.json"
    staged = output / f"{batch}.tmp"
    encoded = json.dumps(value, sort_keys=True).encode()
    if not target.exists() or target.read_bytes() != encoded:
        with staged.open("wb") as stream:
            stream.write(encoded)
            stream.flush()
            os.fsync(stream.fileno())
        stop("after-stage")
        staged.replace(target)
    else:
        staged.unlink(missing_ok=True)
    stop("after-publish")
    with conn:
        conn.execute("UPDATE imports SET published = 1 WHERE batch = ?", (batch,))
    return value


def import_batch(root, batch, source):
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,48}", batch):
        raise ValueError("Invalid batch identifier")
    raw = source.read_bytes()
    items = records(raw)
    digest = hashlib.sha256(raw).hexdigest()
    stop("after-read")
    with closing(connect(root)) as conn:
        with conn:
            conn.execute("BEGIN IMMEDIATE")
            previous = conn.execute("SELECT sha FROM imports WHERE batch = ?", (batch,)).fetchone()
            if previous is None:
                if conn.execute("SELECT 1 FROM loads WHERE batch = ?", (batch,)).fetchone():
                    raise ValueError("Batch identifier belongs to a legacy import")
                conn.execute("INSERT INTO imports VALUES (?, ?, ?, 0)", (batch, len(items), digest))
                conn.executemany("INSERT INTO loads VALUES (?, ?, ?)",
                                 [(batch, row["material"], row["units"]) for row in items])
            elif previous[0] != digest:
                raise ValueError("Existing batch has a different digest")
            stop("before-commit")
        stop("after-commit")
        return publish(root, conn, batch, len(items), digest)


def recover(root):
    with closing(connect(root)) as conn:
        pending = conn.execute("SELECT batch, rows, sha FROM imports WHERE published = 0 ORDER BY batch").fetchall()
        for batch, rows, sha in pending:
            publish(root, conn, batch, rows, sha)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    commands = parser.add_subparsers(dest="command", required=True)
    load = commands.add_parser("import")
    load.add_argument("batch")
    load.add_argument("source", type=Path)
    commands.add_parser("recover")
    args = parser.parse_args()
    try:
        if args.command == "recover":
            recover(args.root)
        else:
            receipt = import_batch(args.root, args.batch, args.source)
            print(json.dumps(receipt, sort_keys=True))
    except (OSError, ValueError, OverflowError, sqlite3.Error) as exc:
        parser.exit(2, str(exc) + "\n")


if __name__ == "__main__":
    main()
