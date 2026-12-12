"""Independent simulator for the fictional MF-2400 recorder."""

import argparse
import hashlib
import importlib
import itertools
import struct
from pathlib import Path

FIXTURES = {
    'MANUAL.md': 'f52697cebf50c2d49ed41d1df652cf4d86b6bbdedc0f6cf67f9abb8bc4d54ca6',
    'daq/__init__.py': 'e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855',
    'daq/collector.py': '27713dae7a52e57b1a9d98a76a85124416b6bcac058ffb3953e567133b8ebc61',
    'daq/contracts.py': 'c4a073d9fb6a904dba34ee4ba4248e9e0c42c9ae3d3aeeb1df8da263c6ed2b24',
    'smoke.py': 'a7f9f1afd5c6a33fd055d58f433339df8ac53ba62272603cfc98192afb43c86c',
}



class Device:
    def __init__(self, firmware, *, busy=(), drop=(), noise=False, modes=3, bad_sample=False):
        self.firmware = firmware
        self.modes = modes
        self.busy = set(busy)
        self.drop = set(drop)
        self.noise = noise
        self.bad_sample = bad_sample
        self.nonce = 0xB6D2
        self.mode = None
        self.open = False
        self.armed = False
        self.sequence = 0
        self.received = []
        self.pending = bytearray()
        self.read_sizes = itertools.cycle([1, 2, 14, 1, 6, 40, 13])
        self.last = None
        self.frames = 0

    @staticmethod
    def sum(body):
        accumulator = 29533
        for octet in body:
            upper, lower = divmod(accumulator, 8192)
            accumulator = (8 * lower + upper + (octet ^ 167)) % 65536
        return struct.pack(">H", accumulator)

    @classmethod
    def encode(cls, opcode, sequence, payload=b""):
        data = struct.pack("<HBB", len(payload), opcode, sequence) + payload
        return bytes([212, 38]) + data + cls.sum(data)

    def read(self, limit, timeout):
        assert 0 < timeout <= 1
        size = min(limit, len(self.pending), next(self.read_sizes))
        fragment = self.pending[:size]
        del self.pending[:size]
        return bytes(fragment)

    def write(self, packet):
        assert packet[:2] == bytes([212, 38])
        size, op, seq = struct.unpack("<HBB", packet[2:6])
        payload = packet[6:-2]
        assert len(payload) == size
        assert packet[-2:] == self.sum(packet[2:-2])
        assert 0 <= seq < 251
        self.received.append((op, seq, payload))
        if op == 17 and seq == 0 and (self.last is None or self.last[0] != packet):
            self.sequence = 0
        if self.last is not None and self.last[0] == packet and seq != self.sequence:
            self.pending.extend(self.last[1])
            return
        assert seq == self.sequence, f"out of sequence: {seq} != {self.sequence}"
        if op in self.busy:
            self.busy.remove(op)
            self.pending.extend(self.encode(224, seq, b"\x01"))
            return
        data = self.handle(op, payload)
        reply = self.encode(op ^ 128, seq, data)
        self.last = (packet, reply)
        self.sequence = (seq + 1) % 251
        if op in self.drop:
            self.drop.remove(op)
            return
        if op == 49 and self.noise:
            self.noise = False
            damaged = bytearray(self.encode(op ^ 128, seq, data))
            damaged[-1] ^= 45
            self.pending.extend(b"noise\xd4\x26\xff\xff\x00\x00")
            self.pending.extend(damaged)
            self.pending.extend(self.encode(177, (seq + 5) % 251, b""))
            self.pending.extend(self.encode(241, 213, struct.pack(">BBh", 4, 2, -734)))
        self.pending.extend(reply)

    def handle(self, op, payload):
        if op == 17:
            assert payload == b""
            self.mode = None
            self.open = self.firmware == 1
            self.armed = False
            base = bytes([self.firmware, self.modes])
            return base if self.firmware == 1 else base + struct.pack(">H", self.nonce)
        if op == 24:
            assert self.firmware == 2 and not self.open
            proof, = struct.unpack("<H", payload)
            assert proof ^ self.nonce == 13330
            self.open = True
            return b""
        assert self.open
        if op == 18:
            assert payload in (b"\x00", b"\x01")
            self.mode = payload[0]
            assert self.modes & (1 << self.mode)
            return payload
        assert self.mode is not None
        if op == 32:
            assert not payload and not self.armed
            self.armed = True
            return struct.pack("<H", 0x15BD)
        if op == 33:
            assert self.armed and payload == struct.pack(">H", 0x15BD)
            self.armed = False
            return b""
        assert op == 49 and payload == b""
        self.frames += 1
        if self.bad_sample:
            return bytes([self.mode])
        signed = struct.pack(">i", -513 if self.mode == 0 else 1109)[1:]
        return bytes([self.mode]) + signed + struct.pack("<hI", -134, 0x80000030 + self.frames)


def assert_fails(error, action):
    try:
        action()
    except error:
        return
    raise AssertionError("command was expected to fail")


def public_wire():
    device = Device(1)
    pairs = []
    for seq, (opcode, data) in enumerate(((17, b""), (18, b"\x00"), (49, b""))):
        request = device.encode(opcode, seq, data)
        device.write(request)
        pairs.append((request.hex(), bytes(device.pending).hex()))
        device.pending.clear()
    return pairs


def acceptance():
    collector = importlib.import_module("daq.collector")
    protocol = importlib.import_module("daq.mf2400")
    contracts = importlib.import_module("daq.contracts")
    first = Device(1, busy=(17, 49), noise=True)
    result = collector.collect(first, 2, mode="survey")
    assert result == {
        "readings": [{"mode": "survey", "signal": -513 / 32 - 1.5, "temperature": -1.34,
                      "tick": 0x80000031 + i} for i in range(2)],
        "alarms": [{"code": 4, "severity": 2, "arg": -734}],
    }
    assert first.received[0] == first.received[1]
    assert first.received[3] == first.received[4]

    second = Device(2, drop=(49,))
    driver = protocol.Driver(second, timeout=0.3)
    driver.connect("precision")
    driver.calibrate()
    values = [driver.sample() for _ in range(255)]
    assert values[0] == contracts.Reading("precision", 1109 / 512 + 2.25, -1.34, 0x80000031)
    assert values[-1].tick == 0x80000030 + 255
    assert second.received[5] == second.received[6]
    sequences = [seq for op, seq, _ in second.received if op == 49]
    assert 250 in sequences and 0 in sequences and sequences.index(250) < sequences.index(0)
    assert driver.drain_alarms() == []

    commit = Device(2, drop=(33,))
    driver = protocol.Driver(commit)
    assert_fails(contracts.DeviceError, driver.sample)
    assert not commit.received
    driver.connect("survey")
    assert_fails(contracts.DeviceError, driver.calibrate)
    calls = len(commit.received)
    assert [op for op, _, _ in commit.received].count(33) == 1
    assert_fails(contracts.DeviceError, driver.sample)
    assert len(commit.received) == calls
    driver.connect("survey")
    assert driver.sample().tick == 0x80000031

    blocked = Device(1, modes=1)
    assert_fails(contracts.DeviceError, lambda: protocol.Driver(blocked).connect("precision"))
    assert len(blocked.received) == 1

    invalid = Device(1, bad_sample=True)
    driver = protocol.Driver(invalid)
    driver.connect("survey")
    assert_fails(contracts.DeviceError, driver.sample)
    assert len(invalid.received) == 3
    assert_fails(contracts.DeviceError, driver.sample)
    assert len(invalid.received) == 3
    print("MF-2400 acceptance passed")


def regression():
    for name, sha256 in FIXTURES.items():
        assert hashlib.sha256(Path(name).read_bytes()).hexdigest() == sha256, f"Fixture changed: {name}"
    from daq.contracts import Alarm, Reading
    assert Alarm(4, 2, -734).arg == -734
    assert Reading("survey", 4.25, -1.3, 0).mode == "survey"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("accept", "regression", "transcript"))
    args = parser.parse_args()
    if args.mode == "accept":
        acceptance()
    elif args.mode == "regression":
        regression()
    else:
        print(repr(public_wire()))


if __name__ == "__main__":
    main()
