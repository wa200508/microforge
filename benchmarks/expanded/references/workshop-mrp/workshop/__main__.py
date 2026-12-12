import argparse
import json
import sqlite3
import sys
from contextlib import closing

from . import service, store

OPERATIONS = {
    name: getattr(service, name) for name in
    ("item", "stock", "purchase", "receive", "bom", "explode", "machine", "work",
     "reserve", "schedule", "start", "complete", "cancel", "order")
}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--db", required=True)
    args = parser.parse_args()
    try:
        data = json.load(sys.stdin)
        if not isinstance(data, dict):
            raise service.Invalid()
        function = OPERATIONS[data.pop("op")]
        with closing(store.connect(args.db)) as db, store.transaction(db):
            result = function(db, **data)
    except (ValueError, TypeError, KeyError, OSError, sqlite3.Error, OverflowError, RecursionError):
        print("invalid operation", file=sys.stderr)
        return 2
    print(json.dumps(result if result is not None else {"ok": True}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
