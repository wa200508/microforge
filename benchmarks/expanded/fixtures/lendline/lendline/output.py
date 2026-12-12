import csv
import io
import json
import os
import tempfile

from .types import DeskError


def serialized(document, compact=False):
    if compact:
        return json.dumps(document, ensure_ascii=True, sort_keys=True, separators=(",", ":"))
    return json.dumps(document, ensure_ascii=True, sort_keys=True, indent=2) + "\n"


def put(path, data):
    if not path.parent.is_dir():
        raise DeskError("destination parent missing")
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", newline="\n",
                                         dir=path.parent, delete=False) as stream:
            temporary = type(path)(stream.name)
            stream.write(data)
        os.replace(temporary, path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def write(document, path):
    put(path, serialized(document))


def handoff(entries, mode):
    if mode == "json":
        return serialized(entries)
    if mode == "jsonl":
        return "".join(serialized(entry, compact=True) + "\n" for entry in entries)
    if mode == "csv":
        stream = io.StringIO()
        out = csv.writer(stream, lineterminator="\n")
        out.writerow(("id", "time", "topic", "subject", "body"))
        for entry in entries:
            out.writerow([entry[key] for key in ("id", "time", "topic", "subject")]
                         + [serialized(entry["body"], compact=True)])
        return stream.getvalue()
    raise DeskError("unknown delivery format")


def summary_cards(view):
    """Build small labels for manual shelf and counter checks."""
    blocks = []
    for item in view["inventory"]:
        line = f"{item['display']} [{item['item']}]"
        picks = ", ".join(item["available"])
        blocks.append("\n".join((line, f"  category {item['category']}",
                                 f"  ready {picks or '—'}", f"  waiting {item['waiting']} / held {item['held']}")))
    return "\n\n".join(blocks) + ("\n" if blocks else "")
