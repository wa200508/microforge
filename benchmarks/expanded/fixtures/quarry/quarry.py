"""Import recorded material counts and publish a receipt."""
import argparse
import hashlib
import json
import os
import sqlite3
from pathlib import Path


def stop(point):
    if os.environ.get("QUARRY_STOP") == point:
        os._exit(75)


def import_batch(root, batch, source):
    raw = source.read_bytes()
    items = json.loads(raw)
    stop("after-read")
    with sqlite3.connect(root / "quarry.db") as conn:
        conn.execute("CREATE TABLE IF NOT EXISTS loads(batch TEXT, material TEXT, units INTEGER)")
        conn.executemany("INSERT INTO loads VALUES (?, ?, ?)",
                         [(batch, row["material"], row["units"]) for row in items])
        stop("before-commit")
    stop("after-commit")
    value = {"batch": batch, "rows": len(items), "sha256": hashlib.sha256(raw).hexdigest()}
    target = root / "receipts"
    target.mkdir(exist_ok=True)
    staged = target / f"{batch}.tmp"
    staged.write_text(json.dumps(value), encoding="utf-8")
    stop("after-stage")
    staged.replace(target / f"{batch}.json")
    stop("after-publish")
    return value


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    commands = parser.add_subparsers(dest="command", required=True)
    load = commands.add_parser("import")
    load.add_argument("batch")
    load.add_argument("source", type=Path)
    args = parser.parse_args()
    print(json.dumps(import_batch(args.root, args.batch, args.source), sort_keys=True))


if __name__ == "__main__":
    main()
