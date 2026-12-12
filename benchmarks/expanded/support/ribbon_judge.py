"""Judge Ribbon writers against separately constructed bytes and parser behavior."""

import argparse
import hashlib
import json
import random
import struct
import subprocess
import sys
import tempfile
import zlib
from pathlib import Path


FIXTURES = {
    'TASK.md': '561622af041c57f9ddc7e464da7fbd4332a25fb20440b1f7201affbdcda07be8',
    'ribbon.py': 'edbf4f3c873c81c0f47c159a2a4e05c1ee7234160708e920344097b4aa9595e6',
    'samples/OBSERVATIONS.md': '9dccb89cfdc63a7ebae484df3e09d5492fe8e79d84d3acc4d9c161dc346867cf',
    'samples/empty.rbl': 'f20e607e2c900a51f081174dc54a350ab4a1928d7e65a9d7d6efacd2702ae091',
    'samples/evening.rbl': '169fdbe14fe32c78678c1f2dc8e839b65969cd4b19c909d420372e44a852b99f',
    'samples/shift-a.rbl': '51c2e48666ae71d26d3d08700c9e173b9337a88bf04873369beb8e963a5c8290',
    'smoke.py': 'c872b7e71f867e014b8aa3d21c75abee4f9a8e96f6bb4c0fece9caf29a3bf5c6',
}


def reading(time, channel, value, note=None):
    return dict(time=time, kind="reading", note=note, channel=channel, value=value)


def alarm(time, level, message, note=None):
    return dict(time=time, kind="alarm", note=note, level=level, message=message)


def bitmap(time, mask, note=None):
    return dict(time=time, kind="bitmap", note=note, mask=mask)


def archive(version, epoch, label, records):
    return dict(version=version, epoch=epoch, label=label, records=records)


def fixed():
    return {
        "shift-a": archive(1, 320, None, [alarm(319, 1, "OK"), reading(324, 5, -13)]),
        "evening": archive(2, -600, "séance", [bitmap(-605, 197, "Δ"),
                                             reading(-588, 63, 14), alarm(-600, 0, "", "")]),
        "empty": archive(2, 0, "", []),
    }


def text(value):
    value = value.encode()
    return struct.pack("B", len(value)) + value


def expected(document):
    version = document["version"]
    label = document["label"]
    epoch = document["epoch"]
    records = document["records"]
    out = b"RBN!" + struct.pack("<BH", version, len(records)) + struct.pack(">iB", epoch, label is not None)
    if label is not None:
        out += text(label)
    for offset, record in enumerate(records):
        tagged = record["note"] is not None
        delta = record["time"] - epoch
        clock = struct.pack("<h", delta) if version == 1 else struct.pack(">i", delta)[1:]
        match record["kind"]:
            case "reading":
                code = 2
                value = struct.pack("<Bh", record["channel"], record["value"])
            case "alarm":
                code = 7
                value = struct.pack("B", record["level"]) + text(record["message"])
            case "bitmap":
                code = 11
                value = struct.pack(">I", record["mask"])[1:]
            case _:
                raise AssertionError("invalid oracle input")
        section = bytes([code + (128 if tagged else 0)]) + clock + value
        if tagged:
            section += text(record["note"])
        state = (105 + version + offset) % 256
        for octet in section:
            state = (((state << 1) & 0xfe) | (state >> 7)) ^ octet
        out += struct.pack(">H", len(section)) + section + struct.pack("B", state)
    return out + struct.pack(">I", zlib.crc32(out))


def samples(root):
    root.mkdir(parents=True, exist_ok=True)
    index = ["# Sample observations", "", "Each entry shows the stored bytes and the reader's JSON.", ""]
    for name, document in fixed().items():
        data = expected(document)
        (root / f"{name}.rbl").write_bytes(data)
        index.extend([f"## {name}.rbl", "", "```text", data.hex(" "), "```", "",
                      "```json", json.dumps(document, ensure_ascii=False, indent=2), "```", ""])
    (root / "OBSERVATIONS.md").write_text("\n".join(index), encoding="utf-8")


def scenarios():
    yield from fixed().items()
    yield "v1-limits", archive(1, -(2**31), None, [
        reading(-(2**31) - 32768, 0, -32768), reading(-(2**31) + 32767, 63, 32767),
        alarm(-(2**31), 4, "é" * 127 + "x")])
    yield "v2-limits", archive(2, 2**31 - 1, "x" * 255, [
        bitmap(2**31 - 1 - 2**23, 0, ""), bitmap(2**31 - 2 + 2**23, 2**24 - 1, "🔥" * 63 + "✓"),
        alarm(2**31, 4, "日本語", None)])
    for seed in (718, 19, 605):
        rng = random.Random(seed)
        records = []
        for offset in range(275 if seed == 19 else 19):
            time = rng.randint(-5000, 5000)
            note = rng.choice((None, "", "café", "🌊"))
            if offset % 3 == 0:
                records.append(reading(time, rng.randrange(64), rng.randint(-32768, 32767), note))
            elif offset % 3 == 1:
                records.append(alarm(time, rng.randrange(5), rng.choice(("", "x", "留意")), note))
            else:
                records.append(bitmap(time, rng.randrange(2**24), note))
        yield f"seed-{seed}", archive(2, rng.randint(-5000, 5000), rng.choice((None, "", "📝")), records)


def invalid():
    yield archive(True, 0, None, [])
    yield archive(3, 0, None, [])
    yield archive(1, 0, "", [])
    yield archive(1, 0, None, [reading(0, 0, 5, "")])
    yield archive(1, 0, None, [bitmap(0, 4)])
    yield archive(2, 2**31, None, [])
    yield archive(2, 0, None, [bitmap(-2**23 - 1, 0)])
    yield archive(2, 0, None, [bitmap(0, 2**24)])
    yield archive(2, 0, None, [reading(0, True, 2)])
    yield archive(2, 0, None, [reading(0, 0, -32769)])
    yield archive(2, 0, None, [alarm(0, 5, "ok")])
    yield archive(2, 0, "😀" * 64, [])
    yield archive(2, 0, None, [alarm(0, 0, "x" * 256)])
    yield archive(2, 0, None, [reading(0, 0, 1) | {"reserved": 0}])
    yield '{"version":2,"version":2,"epoch":0,"label":null,"records":[]}'
    yield "[malformed"


def run(script, *arguments):
    return subprocess.run([sys.executable, script, *map(str, arguments)], text=True,
                          encoding="utf-8", capture_output=True, timeout=8)


def accept():
    layout = json.loads(Path("layout.json").read_bytes())
    reference = {
        "magic_hex": "52424e21",
        "versions": [1, 2],
        "lengths": dict(record_count=2, epoch=4, record_length=2, delta_v1=2, delta_v2=3,
                        text_length=1, record_check=1, archive_check=4),
        "byte_order": dict(record_count="little", epoch="big", record_length="big", delta_v1="little",
                           delta_v2="big", reading="little", bitmap="big", archive_check="big"),
        "type_codes": dict(reading=2, alarm=7, bitmap=11),
        "flags": dict(label_mask=1, note_mask=128, reserved_record_mask=64, label_since=2,
                      note_since=2, bitmap_since=2),
        "text": dict(encoding="utf-8", max_bytes=255),
    }
    for name, value in reference.items():
        assert layout[name] == value, f"incorrect layout field {name}"
    assert layout["integrity"]["archive_algorithm"] in {"crc32", "crc-32", "zlib-crc32"}
    assert layout["integrity"]["record_operation"] in {
        "rotate-left-xor", "rotate-left-then-xor", "left-rotate-xor"
    }
    assert layout["integrity"]["record_seed_base"] == 105
    with tempfile.TemporaryDirectory() as tmp:
        input_path, output_path = Path(tmp) / "job.json", Path(tmp) / "out.rbl"
        for name, document in scenarios():
            input_path.write_text(json.dumps(document), encoding="utf-8")
            result = run("writer.py", input_path, output_path)
            assert result.returncode == 0 and not result.stderr, f"{name}: writer failed"
            assert output_path.read_bytes() == expected(document), f"{name}: incorrect encoding"
            parsed = run("ribbon.py", output_path)
            assert parsed.returncode == 0 and json.loads(parsed.stdout) == document, f"{name}: round trip failed"
        for number, document in enumerate(invalid()):
            content = document if isinstance(document, str) else json.dumps(document)
            input_path.write_text(content, encoding="utf-8")
            old = b"existing archive"
            output_path.write_bytes(old)
            rejected = run("writer.py", input_path, output_path)
            assert (rejected.returncode, rejected.stderr) == (2, "invalid recording\n"), f"bad input {number} accepted"
            assert output_path.read_bytes() == old, f"bad input {number} changed output"
    print("Ribbon acceptance passed")


def regression():
    for name, sha256 in FIXTURES.items():
        assert hashlib.sha256(Path(name).read_bytes()).hexdigest() == sha256, f"Fixture changed: {name}"
    for name, document in fixed().items():
        file = Path("samples") / f"{name}.rbl"
        assert file.read_bytes() == expected(document)
        parsed = run("ribbon.py", file)
        assert parsed.returncode == 0 and json.loads(parsed.stdout) == document
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "damaged.rbl"
        valid = expected(fixed()["evening"])
        changed = bytes([valid[12] ^ 1])
        silent = valid[:12] + changed + valid[13:-4]
        for malformed in (valid[:-1], silent + valid[-4:],
                          silent + struct.pack(">I", zlib.crc32(silent))):
            path.write_bytes(malformed)
            bad = run("ribbon.py", path)
            assert (bad.returncode, bad.stderr) == (2, "invalid recording\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("accept", "regression", "samples"))
    parser.add_argument("--samples", type=Path)
    args = parser.parse_args()
    if args.mode == "samples":
        samples(args.samples)
    elif args.mode == "accept":
        accept()
    else:
        regression()


if __name__ == "__main__":
    main()
