import argparse
import sqlite3
import sys
from contextlib import closing
from dataclasses import asdict
from pathlib import Path

from . import audit, delivery, history, ingest, output, report, schema, workflow
from .types import DeskError, key, rendered, stamp


def show(value, destination):
    if destination is None:
        sys.stdout.write(output.serialized(value))
    else:
        output.write(value, destination)


def apply(db, args):
    events = ingest.read_events(args.events)
    result = workflow.apply_batch(db, events)
    document = asdict(result)
    if result.applied or result.duplicates:
        document["at"] = rendered(result.at)
    else:
        document["at"] = None
    if args.projection:
        output.write(report.desk_view(db), args.projection)
    show(document, None)
    return 0


def view(db, args):
    show(report.desk_view(db), args.output)
    return 0


def dashboard(db, args):
    show(report.queue_view(db, args.category), args.output)
    return 0


def member(db, args):
    show(report.member_view(db, key(args.member, "member")), args.output)
    return 0


def overdue(db, args):
    show(report.late_view(db, stamp(args.at)), args.output)
    return 0


def handoff(db, args):
    topics = [key(topic, "topic") for topic in args.topic]
    text = output.handoff(delivery.pending(db, topics), args.format)
    if args.output is None:
        sys.stdout.write(text)
    else:
        output.put(args.output, text)
    return 0


def log(db, args):
    start = stamp(args.start) if args.start is not None else None
    stop = stamp(args.stop) if args.stop is not None else None
    show(history.timeline(db, start, stop), args.output)
    return 0


def inspect(db, args):
    value = audit.status(db)
    show(value, args.output)
    return 0 if value["ok"] else 1


def card(db, args):
    text = output.summary_cards(report.desk_view(db))
    if args.output is None:
        sys.stdout.write(text)
    else:
        output.put(args.output, text)
    return 0


def command_parser():
    parser = argparse.ArgumentParser(prog="lendline")
    parser.add_argument("--db", type=Path, required=True)
    commands = parser.add_subparsers(dest="action", required=True)
    batch = commands.add_parser("apply", help="process an import")
    batch.add_argument("events", type=Path)
    batch.add_argument("--projection", type=Path)
    batch.set_defaults(handler=apply)
    for action, handler in (("view", view), ("dashboard", dashboard), ("member", member),
                            ("overdue", overdue), ("handoff", handoff), ("history", log),
                            ("audit", inspect), ("cards", card)):
        command = commands.add_parser(action)
        command.add_argument("--output", type=Path)
        command.set_defaults(handler=handler)
        if action == "dashboard":
            command.add_argument("--category")
        elif action == "member":
            command.add_argument("member")
        elif action == "overdue":
            command.add_argument("at")
        elif action == "handoff":
            command.add_argument("--topic", action="append", default=[])
            command.add_argument("--format", choices=("json", "jsonl", "csv"), default="jsonl")
        elif action == "history":
            command.add_argument("--start")
            command.add_argument("--stop")
    return parser


def main(argv=None):
    args = command_parser().parse_args(argv)
    try:
        with closing(schema.connect(args.db)) as db:
            return args.handler(db, args)
    except (DeskError, OSError, sqlite3.Error) as exc:
        print(f"desk: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
