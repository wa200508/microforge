from daq.collector import collect

TRANSCRIPT = [('d42600001100554e', 'd4260200910001035967'), ('d42601001201009ad1', 'd42601009201007ad1'), ('d42600003102544c', 'd4260a00b10200fffdff7aff310000800f4d')]

class Transcript:
    def __init__(self):
        self.steps = iter(TRANSCRIPT)
        self.pending = b""

    def write(self, data):
        request, reply = next(self.steps)
        assert data.hex() == request, "unexpected request bytes"
        self.pending += bytes.fromhex(reply)

    def read(self, limit, timeout):
        fragment = self.pending[:min(limit, 3)]
        self.pending = self.pending[len(fragment):]
        return fragment

result = collect(Transcript(), 1)
assert result == {
    "readings": [{"mode": "survey", "signal": -17.53125, "temperature": -1.34, "tick": 2147483697}],
    "alarms": [],
}
