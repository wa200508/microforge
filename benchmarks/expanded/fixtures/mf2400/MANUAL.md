# MF-2400 bench recorder protocol

The supplied collector uses the driver through an in-process link. Implement
the contract in `daq/mf2400.py` with Python's standard library and the types
in `daq/contracts.py`. `write(frame)` sends the entire frame. Call
`read(limit, timeout)` with a positive remaining timeout. Bytes may be
split or combined arbitrarily. An empty read indicates a timeout.
`DeviceError` reports a failed or uncertain command.

## Frames

Each frame has the following wire order:

| Field | Encoding |
| --- | --- |
| Synchronizer | D4 26 |
| Payload length | unsigned little-endian 16 bits, 0 through 64 |
| Opcode | byte |
| Sequence | byte, 0 through 250 |
| Payload | exactly the announced length |
| Check | unsigned big-endian 16 bits |

Initialize the check to hex 735D. For each byte from the first length byte
through the final payload byte, rotate the 16-bit state left by 3 bits and
add `byte XOR 0xA7` modulo 65,536. For an empty payload the final covered
byte is the sequence. Synchronizers and the check itself are outside the
covered range.

Discard malformed frames and noise, retaining partial input across reads.
When losing synchronization, find the next possible synchronizer, including
one split across reads. A matching command reply must echo the request
sequence. Ignore valid replies with a different sequence. An alarm is
handled regardless of sequence and stays in arrival order. Its opcode is
F1 and payload is a code byte, a severity byte, and a signed big-endian
16-bit argument. `drain_alarms()` returns and clears the accumulated list.

## Commands

All opcode values in this table are hexadecimal. The host starts at
sequence 0 after each connect. Advance the sequence after a successful
matching reply using modulus 251. Retries transmit the identical request,
including its sequence. Receiving a valid matching reply with an
unexpected opcode or invalid payload is a protocol error. A matching
E0 carries a one-byte failure code. Code 1 means busy. Other codes are
permanent failures.

| Operation | Request and body | Successful reply and body |
| --- | --- | --- |
| HELLO | 11, empty | 91, firmware byte then supported-mode mask byte. Version 2 appends a nonce as big-endian unsigned 16 bits |
| UNLOCK | 18, unsigned little-endian 16-bit nonce XOR 3412 hex | 98, empty |
| MODE | 12, one mode byte | 92, mode byte echoed |
| CAL START | 20, empty | A0, little-endian unsigned 16-bit ticket |
| CAL COMMIT | 21, ticket as big-endian unsigned 16 bits | A1, empty |
| SAMPLE | 31, empty | B1, mode byte, signed big-endian 24-bit signal, signed little-endian 16-bit temperature, unsigned little-endian 32-bit tick |

HELLO, MODE, and SAMPLE allow one retry after busy or timeout. UNLOCK,
CAL START, and CAL COMMIT permit a single transmission. These commands can
leave uncertain state. After any failed command or invalid matching reply,
clear readiness and require a fresh connect. Reconnecting starts a fresh
HELLO at sequence 0 and discards any buffered partial frame. Commands
before readiness fail with DeviceError and no write.

## Modes and initialization

`connect(mode)` accepts `"survey"` for mode 0 and `"precision"` for mode 1.
Validate the mode, send HELLO, require firmware 1 or 2, and verify the
corresponding bit of the mask. Firmware 1 proceeds to MODE. Firmware 2 first
sends UNLOCK, then MODE. After MODE succeeds the driver is ready.
`calibrate()` runs CAL START and CAL COMMIT in that order. Its state ticket
belongs to the current calibration. Calculate the signal in survey mode
as `raw / 32 - 1.5` and in precision mode as `raw / 512 + 2.25`. Temperature
is signed raw divided by 100. The sample's echoed mode must match the
active mode. Return the supplied Reading type. Calibration is optional.

The collector calls the driver through its public methods. Implement the
driver and keep the collector interface working. Run `python smoke.py`
for the public wire transcript. The emulator used by the independent
judge is external to this repository.
