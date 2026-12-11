import json
import subprocess
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

from microforge.agent import Budget, run
from microforge.backend import LocalBackend, Replay
from microforge.bench import evaluate
from microforge.bundle import create_bundle, unpack_bundle
from microforge.kernel import Agent, Kernel
from microforge.workspace import parse_edits, patch_for, snapshot, source_context


def reply(path, old, new):
    return {"text": json.dumps([{"path": path, "old": old, "new": new}])}


class WorkspaceTests(unittest.TestCase):
    def test_edit_and_patch_reproduce_bytes(self):
        contents = b"one\r\ntwo"
        name = "café notes.txt"
        original = {name: (contents, 0o644)}
        changed = parse_edits(reply(name, "two", "three")["text"], original)
        changed |= parse_edits(reply("empty.txt", None, "")["text"], original)
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / name).write_bytes(contents)
            subprocess.run(["git", "apply", "-"], cwd=root, check=True,
                           input=patch_for(original, changed).encode())
            self.assertEqual((root / name).read_bytes(), b"one\r\nthree")
            self.assertEqual((root / "empty.txt").read_bytes(), b"")

    def test_edit_rejects_ambiguous_and_unsafe_paths(self):
        original = {"a": (b"xxx", 0o644)}
        for path, old in [("a", "xx"), ("../a", None), ("a/child", None),
                          ("A", None), ("C:/file", None), (".env.local", None)]:
            with self.subTest(path=path), self.assertRaises(ValueError):
                parse_edits(reply(path, old, "new")["text"], original)

    def test_ranked_context_keeps_relevant_file_in_budget(self):
        files = {"a.md": (b"x" * 2000, 0o644), "target.py": (b"def repair(): pass", 0o644)}
        self.assertNotIn("target.py", source_context(files, "repair target.py", 100, False))
        self.assertIn("target.py", source_context(files, "repair target.py", 100, True))

    def test_snapshot_excludes_secrets_and_stops_at_budget(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / ".env.local").write_text("secret")
            (root / "a").write_text("hello")
            self.assertEqual(set(snapshot(root)), {"a"})
            with self.assertRaises(ValueError):
                snapshot(root, limit=4)


class BackendTests(unittest.TestCase):
    def test_both_http_adapters_and_token_usage(self):
        requests = []

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                requests.append((self.path, json.loads(self.rfile.read(int(self.headers["Content-Length"])))))
                if self.path == "/api/chat":
                    body = {"message": {"content": "[]"}, "prompt_eval_count": 17, "eval_count": 3}
                else:
                    body = {"choices": [{"message": {"content": "[]"}}],
                            "usage": {"prompt_tokens": 17, "completion_tokens": 3}}
                self.send_response(200)
                self.end_headers()
                self.wfile.write(json.dumps(body).encode())

            def log_message(self, *args):
                pass

        with HTTPServer(("127.0.0.1", 0), Handler) as server:
            thread = threading.Thread(target=server.serve_forever)
            thread.start()
            try:
                base = f"http://127.0.0.1:{server.server_port}"
                for api, suffix in [("openai", "/v1"), ("ollama", "")]:
                    result = LocalBackend(base + suffix, "demo", api).complete([], 10, 3, 42)
                    self.assertEqual((result.input_tokens, result.output_tokens), (17, 3))
            finally:
                server.shutdown()
                thread.join()
        self.assertEqual(requests[0][0], "/v1/chat/completions")
        self.assertEqual(requests[0][1]["max_tokens"], 10)
        self.assertEqual(requests[1][1]["options"]["num_predict"], 10)
        with self.assertRaises(ValueError):
            LocalBackend("http://192.0.2.1", "demo", "openai")


class AgentTests(unittest.TestCase):
    def test_failed_candidate_isolated_and_retry_validated(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            file = root / "module.py"
            file.write_bytes(b"x = 0\n")
            backend = Replay([reply("module.py", "0", "1"), reply("module.py", "0", "2")])
            result = run(snapshot(root), "change x to 2", backend,
                         [sys.executable, "-c", "from module import x; assert x == 2"],
                         budget=Budget(attempts=2))
            self.assertEqual(result.status, "passed")
            self.assertEqual([event["status"] for event in result.events], ["failed", "passed"])
            self.assertEqual(file.read_bytes(), b"x = 0\n")
            self.assertIn("+x = 2", result.patch)

    def test_global_output_reservation_and_independent_candidates(self):
        class Capture:
            def __init__(self):
                self.calls = []

            def complete(self, messages, limit, timeout, seed):
                self.calls.append((messages, limit, seed))
                return Replay([{"text": "invalid"}]).complete(messages, limit, timeout, seed)

        backend = Capture()
        run({}, "create module", backend, strategy="candidates", budget=Budget(output_tokens=4))
        self.assertEqual([call[1] for call in backend.calls], [1, 1, 2])
        self.assertEqual(len({json.dumps(call[0]) for call in backend.calls}), 1)
        self.assertEqual([call[2] for call in backend.calls], [0, 1, 2])

    def test_bundle_is_replayable_and_stdout_omits_private_trace(self):
        manifest = Path(__file__).resolve().parents[1] / "benchmarks" / "smoke.json"
        with tempfile.TemporaryDirectory() as root:
            bundle = Path(root) / "test.zip"
            unpacked = Path(root) / "unpacked"
            with create_bundle(bundle) as archive:
                report = evaluate(manifest, "baseline", Budget(), 0, None, "mock", None,
                                  archive=archive)
            self.assertNotIn("replay", report["cases"][0])
            unpack_bundle(bundle, unpacked)
            saved = json.loads((unpacked / "report.private.json").read_text())
            replay = evaluate(unpacked / "manifest.json", "baseline", Budget(), 0, None,
                              "replay", None, replay_report=saved)
            self.assertEqual(replay["summary"]["successes"], 6)

    def test_benchmark_mock_roundtrips_trace(self):
        manifest = Path(__file__).resolve().parents[1] / "benchmarks" / "smoke.json"
        mocked = evaluate(manifest, "baseline", Budget(), 0, None, "mock", None, trace=True)
        replay = evaluate(manifest, "baseline", Budget(), 0, None, "replay", None, replay_report=mocked)
        self.assertEqual(mocked["summary"]["successes"], 6)
        self.assertEqual(replay["summary"]["successes"], 6)
        self.assertIsNone(replay["summary"]["output_tokens"])
        self.assertEqual(replay["evidence"], "replay")


class KernelTests(unittest.TestCase):
    def test_dependency_state_and_global_budget_survive_reopening(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "agents.db"
            backend = Replay([{"text": '{"interface":"x"}'}, {"text": "{}"}])
            kernel = Kernel(path, backend)
            kernel.add(Agent("parent", "planner", "Set interface", max_tokens=4))
            kernel.add(Agent("child", "coder", "Implement", dependencies=("parent",), priority=5))
            kernel.add(Agent("cancelled", "coder", "Implement"))
            kernel.add(Agent("blocked", "reviewer", "Review", dependencies=("cancelled",)))
            self.assertTrue(kernel.transition("child", "suspend"))
            self.assertTrue(kernel.transition("cancelled", "cancel"))
            self.assertEqual([e["id"] for e in kernel.dispatch(tokens=4, seconds=5)], ["parent"])
            kernel = Kernel(path, backend)
            self.assertTrue(kernel.transition("child", "resume"))
            self.assertEqual([e["id"] for e in kernel.dispatch(tokens=2, seconds=5)], ["child"])
            kernel.dispatch(tokens=2, seconds=5)
            self.assertEqual(kernel.results()["blocked"]["state"], "blocked")
            kernel.record_finding("interface", "v1", "parent", "verified", "test A")
            kernel.record_finding("interface", "v2", "child", "verified", "test B")
            self.assertTrue(kernel.findings("interface")["conflict"])
            kernel.record_finding("interface", "v1", "parent", "stale", "test A superseded")
            self.assertFalse(kernel.findings("interface")["conflict"])


if __name__ == "__main__":
    unittest.main()
