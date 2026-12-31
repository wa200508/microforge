import json
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from microforge.backend import LocalBackend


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
                    result = LocalBackend(base + suffix, "demo", api, 0.5).complete([], 10, 3, 42)
                    self.assertEqual((result.input_tokens, result.output_tokens), (17, 3))
            finally:
                server.shutdown()
                thread.join()
        self.assertEqual(requests[0][0], "/v1/chat/completions")
        self.assertEqual(requests[0][1]["max_tokens"], 10)
        self.assertEqual(requests[0][1]["temperature"], 0.5)
        self.assertEqual(requests[1][1]["options"]["num_predict"], 10)
        self.assertEqual(requests[1][1]["options"]["temperature"], 0.5)
        with self.assertRaises(ValueError):
            LocalBackend("http://192.0.2.1", "demo", "openai")
