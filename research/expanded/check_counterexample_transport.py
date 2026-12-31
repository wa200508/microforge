"""Verify that a capped native tool reply cannot poison later requests."""

from pathlib import Path
# Keep historical direct-file entry points working alongside python -m.
if not __package__:
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))


import tempfile

from research.expanded.counterexample_relay import Limits, ToolReply, phase


class CappedCall:
    def __init__(self):
        self.calls = 0

    def complete(self, messages, limit, timeout, seed):
        self.calls += 1
        if self.calls == 1:
            return ToolReply("", 18, 14, 18, 0.01, "length", (
                {"id": "partial", "type": "function",
                 "function": {"name": "bash", "arguments": '{"command":"echo incomplete'}},
            ))
        assert self.calls == 2
        assert limit == 114
        assert all("tool_calls" not in message and message["role"] != "tool" for message in messages)
        return ToolReply("Recovered", 30, 3, 12, 0.01, "stop")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as root:
        backend = CappedCall()
        directory = Path(root) / "phase"
        limits = Limits(128, 5, 2)
        initial = [{"role": "user", "content": "Run a tool"}]
        result, files = phase(directory, {}, backend, initial, 29, limits)
        assert backend.calls == 2
        assert result["state"] == "finished" and result["shell_calls"] == [{"status": "incomplete_tool_call"}]
        assert result["journal"][1]["completion_boundary"] == "reported_length"
        assert files == {}
        assert phase(directory, {}, None, initial, 29, limits) == (result, files)
        print("Capped tool call isolated, next request accepted, replay used saved phase.")
