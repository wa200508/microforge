import math
import time
from collections import deque

from .contracts import Alarm, DeviceError, Reading


SYNC = b"\xd4\x26"
MODES = {"survey": 0, "precision": 1}
REPEATABLE = {0x11, 0x12, 0x31}


def checksum(raw):
    value = 0x735D
    for octet in raw:
        value = (((value << 3) | (value >> 13)) + (octet ^ 0xA7)) & 0xFFFF
    return value


def frame(opcode, sequence, payload=b""):
    fields = len(payload).to_bytes(2, "little") + bytes((opcode, sequence)) + payload
    return SYNC + fields + checksum(fields).to_bytes(2, "big")


class Driver:
    def __init__(self, link, *, timeout=0.2):
        if not isinstance(timeout, (int, float)) or not math.isfinite(timeout) or timeout <= 0:
            raise ValueError("invalid timeout")
        self.link = link
        self.timeout = timeout
        self.buffer = bytearray()
        self.alarms = deque()
        self.sequence = 0
        self.mode = None

    def candidates(self):
        while True:
            sync = self.buffer.find(SYNC)
            if sync < 0:
                self.buffer[:] = self.buffer[-1:] if self.buffer.endswith(SYNC[:1]) else b""
                return
            del self.buffer[:sync]
            if len(self.buffer) < 6:
                return
            length = int.from_bytes(self.buffer[2:4], "little")
            if length > 64 or self.buffer[5] > 250:
                del self.buffer[0]
                continue
            end = 6 + length
            if len(self.buffer) < end + 2:
                return
            actual = int.from_bytes(self.buffer[end:end + 2], "big")
            if checksum(self.buffer[2:end]) != actual:
                del self.buffer[0]
                continue
            opcode, sequence = self.buffer[4:6]
            payload = bytes(self.buffer[6:end])
            del self.buffer[:end + 2]
            yield opcode, sequence, payload

    def receive(self, deadline):
        while True:
            yield from self.candidates()
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return
            fragment = self.link.read(128, remaining)
            if not fragment:
                return
            self.buffer.extend(fragment)

    def request(self, opcode, payload=b""):
        attempts = 2 if opcode in REPEATABLE else 1
        outbound = frame(opcode, self.sequence, payload)
        try:
            for _ in range(attempts):
                self.link.write(outbound)
                deadline = time.monotonic() + self.timeout
                for kind, sequence, body in self.receive(deadline):
                    if kind == 0xF1:
                        if len(body) == 4:
                            self.alarms.append(Alarm(body[0], body[1], int.from_bytes(body[2:], "big", signed=True)))
                        continue
                    if sequence != self.sequence:
                        continue
                    if kind == 0xE0 and body == b"\x01":
                        break
                    if kind != opcode | 0x80:
                        raise DeviceError("unexpected reply")
                    self.sequence = (self.sequence + 1) % 251
                    return body
        except (OSError, DeviceError) as exc:
            self.mode = None
            raise DeviceError("command failed") from exc
        self.mode = None
        raise DeviceError("no successful reply")

    def expect(self, valid):
        if not valid:
            self.mode = None
            raise DeviceError("invalid reply")

    def connect(self, mode):
        self.mode = None
        if mode not in MODES:
            raise DeviceError("unknown mode")
        wanted = MODES[mode]
        self.sequence = 0
        self.buffer.clear()
        hello = self.request(0x11)
        self.expect(len(hello) in (2, 4))
        firmware = hello[0]
        self.expect((firmware == 1 and len(hello) == 2) or (firmware == 2 and len(hello) == 4))
        self.expect(hello[1] & (1 << wanted))
        if firmware == 2:
            proof = int.from_bytes(hello[2:], "big") ^ 0x3412
            self.expect(self.request(0x18, proof.to_bytes(2, "little")) == b"")
        self.expect(self.request(0x12, bytes([wanted])) == bytes([wanted]))
        self.mode = mode

    def ready(self):
        if self.mode is None:
            raise DeviceError("connect first")

    def calibrate(self):
        self.ready()
        ticket = self.request(0x20)
        self.expect(len(ticket) == 2)
        self.expect(self.request(0x21, ticket[::-1]) == b"")

    def sample(self):
        self.ready()
        mode = self.mode
        reply = self.request(0x31)
        self.expect(len(reply) == 10 and reply[0] == MODES[mode])
        raw = int.from_bytes(reply[1:4], "big", signed=True)
        temp = int.from_bytes(reply[4:6], "little", signed=True)
        tick = int.from_bytes(reply[6:], "little")
        signal = raw / 32 - 1.5 if mode == "survey" else raw / 512 + 2.25
        return Reading(mode, signal, temp / 100, tick)

    def drain_alarms(self):
        values = list(self.alarms)
        self.alarms.clear()
        return values
