"""Serialize Ribbon objects with exact widths and atomic replacement."""
import json
import os
import sys
import tempfile
import zlib
from pathlib import Path


def pairs(entries):
    if len({key for key, _ in entries}) != len(entries):
        raise ValueError("duplicate key")
    return dict(entries)


def exact(value, names):
    if not isinstance(value, dict) or value.keys() != set(names):
        raise ValueError("wrong fields")


def integer(value, width, order="little", signed=False):
    if type(value) is not int:
        raise ValueError("expected integer")
    return value.to_bytes(width, order, signed=signed)


def small(value, limit):
    if type(value) is not int or not 0 <= value < limit:
        raise ValueError("invalid range")
    return bytes([value])


def utf8(value):
    if not isinstance(value, str):
        raise ValueError("expected text")
    payload = value.encode("utf-8")
    return len(payload).to_bytes(1, "little") + payload


def packet(record, version, epoch, position):
    if not isinstance(record, dict) or not isinstance(record.get("kind"), str):
        raise ValueError("invalid record")
    kind = record["kind"]
    extensions = {"reading": ("channel", "value"), "alarm": ("level", "message"), "bitmap": ("mask",)}
    codes = {"reading": 2, "alarm": 7, "bitmap": 11}
    if kind not in codes or (kind == "bitmap" and version == 1):
        raise ValueError("invalid kind")
    exact(record, ("kind", "time", "note", *extensions[kind]))
    note = record["note"]
    if version == 1 and note is not None:
        raise ValueError("unsupported note")
    integer(record["time"], 8, signed=True)
    delta = (integer(record["time"] - epoch, 2, signed=True) if version == 1
             else integer(record["time"] - epoch, 3, "big", signed=True))
    if kind == "reading":
        value = small(record["channel"], 64) + integer(record["value"], 2, signed=True)
    elif kind == "alarm":
        value = small(record["level"], 5) + utf8(record["message"])
    else:
        value = integer(record["mask"], 3, "big")
    body = bytes([codes[kind] | (0x80 if note is not None else 0)]) + delta + value
    if note is not None:
        body += utf8(note)
    checksum = (0x69 + version + position) & 255
    for value in body:
        checksum = ((checksum * 2) % 256 + checksum // 128) ^ value
    return len(body).to_bytes(2, "big") + body + bytes([checksum])


def encode(document):
    exact(document, ("version", "epoch", "label", "records"))
    version, epoch, label, records = (document[name] for name in ("version", "epoch", "label", "records"))
    if type(version) is not int or version not in (1, 2) or not isinstance(records, list):
        raise ValueError("invalid archive")
    if version == 1 and label is not None:
        raise ValueError("unsupported label")
    content = bytearray(b"RBN!")
    content.extend(bytes([version]))
    content.extend(integer(len(records), 2))
    content.extend(integer(epoch, 4, "big", signed=True))
    content.extend(bytes([label is not None]))
    if label is not None:
        content.extend(utf8(label))
    for position, record in enumerate(records):
        content.extend(packet(record, version, epoch, position))
    content.extend(zlib.crc32(content).to_bytes(4, "big"))
    return bytes(content)


def write(path, data):
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stream:
            temporary = Path(stream.name)
            stream.write(data)
        os.replace(temporary, path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def main():
    try:
        source, target = map(Path, sys.argv[1:])
        data = encode(json.loads(source.read_bytes(), object_pairs_hook=pairs))
        write(target, data)
    except (OSError, ValueError, OverflowError, TypeError):
        print("invalid recording", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
