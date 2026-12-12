from dataclasses import dataclass
from datetime import datetime, timezone
import re


class DeskError(ValueError):
    pass


KEY = re.compile(r"[a-z][a-z0-9-]{0,31}")


@dataclass(frozen=True)
class Envelope:
    eid: str
    at: int
    kind: str
    body: dict


def key(value, name):
    if not isinstance(value, str) or not KEY.fullmatch(value):
        raise DeskError(f"{name} must be a lowercase identifier")
    return value


def keys(body, required, optional=()):
    if not isinstance(body, dict) or not set(required) <= body.keys() <= set(required) | set(optional):
        raise DeskError("wrong fields")


def stamp(value):
    if not isinstance(value, str):
        raise DeskError("time must be ISO text")
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if dt.tzinfo is None or dt.microsecond:
            raise DeskError("time requires a zone and whole seconds")
        return int(dt.timestamp())
    except (ValueError, OverflowError) as exc:
        raise DeskError("invalid time") from exc


def rendered(at):
    return datetime.fromtimestamp(at, timezone.utc).isoformat().replace("+00:00", "Z")


def amount(value, low, high, name):
    if type(value) is not int or not low <= value <= high:
        raise DeskError(f"{name} out of range")
    return value


def label(value):
    if not isinstance(value, str) or not value.strip() or len(value) > 100:
        raise DeskError("invalid display name")
    return value.strip()


def document(body):
    keys(body, {"id", "at", "kind", "data"})
    if not isinstance(body["data"], dict):
        raise DeskError("data must be an object")
    return Envelope(key(body["id"], "id"), stamp(body["at"]), key(body["kind"], "kind"), body["data"])
