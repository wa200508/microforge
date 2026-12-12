"""Read a Ribbon recorder export and describe its contents as JSON."""
import io
import json
import sys
import zlib
from pathlib import Path


class Reader:
    def __init__(self, data):
        self.stream = io.BytesIO(data)

    def take(self, count):
        value = self.stream.read(count)
        if len(value) != count:
            raise ValueError("short read")
        return value

    def number(self, width=1, order="little", signed=False):
        return int.from_bytes(self.take(width), order, signed=signed)

    def text(self):
        return self.take(self.number()).decode("utf-8")

    def finish(self):
        if self.stream.read(1):
            raise ValueError("unexpected bytes")


def fold(data, start):
    for value in data:
        start = ((start << 1) | (start >> 7)) & 255
        start ^= value
    return start


def read_record(frame, version, epoch):
    code = frame.number()
    if code & 0x40 or (version == 1 and code & 0x80):
        raise ValueError("unsupported record flags")
    delta = (frame.number(2, "little", signed=True) if version == 1
             else frame.number(3, "big", signed=True))
    result = {"time": epoch + delta}
    kind = code & 63
    if kind == 2:
        channel = frame.number()
        if channel >= 64:
            raise ValueError("invalid channel")
        result.update(kind="reading", channel=channel, value=frame.number(2, signed=True))
    elif kind == 7:
        level = frame.number()
        if level > 4:
            raise ValueError("invalid level")
        result.update(kind="alarm", level=level, message=frame.text())
    elif kind == 11 and version == 2:
        result.update(kind="bitmap", mask=frame.number(3, "big"))
    else:
        raise ValueError("unsupported record kind")
    if code & 0x80:
        result["note"] = frame.text()
    else:
        result["note"] = None
    frame.finish()
    return result


def decode(data):
    if len(data) < 16:
        raise ValueError("short recording")
    content, trailer = data[:-4], data[-4:]
    if zlib.crc32(content) != int.from_bytes(trailer, "big"):
        raise ValueError("damaged recording")
    reader = Reader(content)
    if reader.take(4) != b"RBN!":
        raise ValueError("unknown magic")
    version = reader.number()
    if version not in (1, 2):
        raise ValueError("unsupported version")
    count = reader.number(2)
    epoch = reader.number(4, "big", signed=True)
    options = reader.number()
    if options not in (0, 1) or (version == 1 and options):
        raise ValueError("invalid options")
    label = reader.text() if options else None
    records = []
    for position in range(count):
        length = reader.number(2, "big")
        content = reader.take(length)
        if reader.number() != fold(content, (0x69 + version + position) & 255):
            raise ValueError("damaged record")
        records.append(read_record(Reader(content), version, epoch))
    reader.finish()
    return {"version": version, "epoch": epoch, "label": label, "records": records}


def main(argv=None):
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 1:
        print("usage: ribbon.py RECORDING", file=sys.stderr)
        return 2
    try:
        recording = decode(Path(args[0]).read_bytes())
    except (OSError, ValueError):
        print("invalid recording", file=sys.stderr)
        return 2
    print(json.dumps(recording, sort_keys=True, ensure_ascii=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
