import csv
import json
from dataclasses import asdict
from hashlib import sha256

from .types import DeskError, document


def unique(entries):
    result = {}
    for key, value in entries:
        if key in result:
            raise DeskError(f"duplicate field {key}")
        result[key] = value
    return result


def reject(token):
    raise DeskError(f"invalid numeric token {token}")


def parse_record(value):
    return json.loads(value, object_pairs_hook=unique, parse_constant=reject)


def from_jsonl(stream):
    for line_number, line in enumerate(stream, 1):
        if not line.strip():
            continue
        try:
            yield document(parse_record(line))
        except ValueError as exc:
            raise DeskError(f"line {line_number}: {exc}") from exc


def from_csv(stream):
    reader = csv.DictReader(stream)
    if reader.fieldnames != ["id", "at", "kind", "data"]:
        raise DeskError("wrong CSV header")
    for row in reader:
        try:
            if None in row or any(value is None for value in row.values()):
                raise DeskError("wrong CSV width")
            row["data"] = parse_record(row["data"])
            yield document(row)
        except (ValueError, TypeError) as exc:
            raise DeskError(f"line {reader.line_num}: {exc}") from exc


def read_events(path):
    with path.open(encoding="utf-8", newline="") as stream:
        if path.suffix.lower() == ".csv":
            return list(from_csv(stream))
        if path.suffix.lower() == ".jsonl":
            return list(from_jsonl(stream))
        raise DeskError("expected .csv or .jsonl")


def fingerprint(event):
    canonical = json.dumps(asdict(event), sort_keys=True, ensure_ascii=True, separators=(",", ":"))
    return sha256(canonical.encode()).hexdigest()
