"""Exercise Pi's tool transport against authored streaming replies."""

from pathlib import Path
# Keep historical direct-file entry points working alongside python -m.
if not __package__:
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))


import argparse
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import subprocess
from tempfile import TemporaryDirectory


class MockHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.end_headers()

    def do_POST(self):
        request = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        names = {tool["function"]["name"] for tool in request.get("tools", [])}
        if names != {"read", "bash", "edit", "write"}:
            self.send_error(400, "Conventional tools missing from the request")
            return
        prior = sum(message["role"] == "tool" for message in request["messages"])
        if prior == 0:
            tool = "write", {"path": "witness.txt", "content": "tool control\n"}
        elif prior == 1:
            tool = "bash", {"command": "test -s witness.txt"}
        else:
            tool = None
        if tool:
            name, args = tool
            delta = {"tool_calls": [{"index": 0, "id": f"call_{prior}", "type": "function",
                                     "function": {"name": name, "arguments": json.dumps(args)}}]}
        else:
            delta = {"content": "Tool control complete."}
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.end_headers()
        for partial, finish in (({"role": "assistant", **delta}, None), ({}, "tool_calls" if tool else "stop")):
            chunk = {"id": "control", "object": "chat.completion.chunk", "created": 1, "model": "tool-control",
                     "choices": [{"index": 0, "delta": partial, "finish_reason": finish}]}
            self.wfile.write(f"data: {json.dumps(chunk)}\n\n".encode())
        self.wfile.write(b"data: [DONE]\n\n")


CONTROL = r'''set -eu
/usr/bin/python3 /control.py --serve >&2 &
pid=$!
trap 'kill "$pid" 2>/dev/null || true; wait "$pid" || true' EXIT
for i in $(seq 1 20); do
    if curl --max-time 1 -fsS http://127.0.0.1:18084/health >/dev/null 2>&1; then break; fi
    sleep 1
done
/pi/pi --agent-dir /agent --mode json --no-session --offline --no-extensions --no-mcp --no-skills \
  --no-context-files --no-prompt-templates --no-themes --tools read,bash,edit,write \
  --model local/tool-control --thinking off -- "Run the authored tool control in your checkout."
'''


def check(pi):
    from microforge.workspace import staged
    from research.expanded.permissive_reference import sandbox, summarize

    with staged({}) as work, TemporaryDirectory() as private:
        state = Path(private)
        models = {"providers": {"local": {"baseUrl": "http://127.0.0.1:18084/v1", "api": "openai-completions",
                                          "apiKey": "control", "models": [{"id": "tool-control"}]}}}
        (state / "models.json").write_text(json.dumps(models), encoding="utf-8")
        argv = sandbox(work) + ["--ro-bind", str(pi.resolve().parent), "/pi", "--bind", str(state), "/agent",
                                "--ro-bind", str(Path(__file__).resolve()), "/control.py", "--", "/bin/bash", "-c", CONTROL]
        log = state / "events.private.jsonl"
        with log.open("wb") as stream:
            subprocess.run(argv, stdout=stream, check=True, timeout=60)
        observed = summarize(log)
        assert (work / "witness.txt").read_bytes() == b"tool control\n"
        assert observed["tools"] == {"write": 1, "bash": 1}
        assert not observed["provider_errors"] and not observed["tool_errors"]
    return {"evidence": "authored_transport_control", "live_inference_calls": 0,
            "tool_invocations": observed["tools"], "assistant_turns": observed["assistant_turns"], "success": True}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--serve", action="store_true")
    parser.add_argument("--pi", type=Path)
    args = parser.parse_args()
    if args.serve:
        HTTPServer(("127.0.0.1", 18084), MockHandler).serve_forever()
    elif args.pi:
        print(json.dumps(check(args.pi), indent=2))
    else:
        parser.error("Set --pi to the pinned Pi executable")
