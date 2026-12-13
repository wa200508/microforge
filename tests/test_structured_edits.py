import io
import json
import unittest

from microforge.agent import Budget, run
from microforge.backend import LocalBackend, Replay
from microforge.structured_edits import SCHEMA


class StructuredEditTests(unittest.TestCase):
    def test_both_arms_share_messages_and_apply_the_same_edit(self):
        class Capture(Replay):
            def complete(self, messages, limit, timeout, seed):
                self.messages = messages
                return super().complete(messages, limit, timeout, seed)

            def complete_structured(self, messages, limit, timeout, seed, schema):
                self.schema = schema
                return self.complete(messages, limit, timeout, seed)

        files = {"sample.py": (b"def value():\n    return 1\n", 0o755)}
        response = '{"edits":[{"operation":"splice","path":"sample.py","line":2,"count":1,"text":"    return 2"}]}'
        clients = []
        for strategy in ("structured-edit", "constrained-edit"):
            backend = Capture([{"text": response, "finish_reason": "stop"}])
            result = run(files, "Make the function return two.", backend, strategy=strategy, budget=Budget(attempts=1))
            self.assertEqual(result.changed, {"sample.py": (b"def value():\n    return 2\n", 0o755)})
            self.assertTrue(result.events[0]["edit_applied"])
            clients.append(backend)
        self.assertEqual(clients[0].messages, clients[1].messages)
        self.assertFalse(hasattr(clients[0], "schema"))
        self.assertEqual(clients[1].schema, SCHEMA)

    def test_separates_incomplete_invalid_location_and_invalid_source(self):
        files = {"sample.py": (b"def value():\n    return 1\n", 0o644)}
        for reply, finish, stage in (
            ('{"edits": [', "length", "incomplete_generation"),
            ('{"edits": [', "stop", "invalid_response_syntax"),
            ('{"edits":[],"edits":[]}', "stop", "invalid_operation"),
            ('{"edits":[{"operation":"splice","path":"sample.py","line":9,"count":1,"text":"bad"}]}',
             "stop", "invalid_edit_target"),
            ('{"edits":[{"operation":"splice","path":"sample.py","line":2,"count":1,"text":"    return ("}]}',
             "stop", "invalid_implementation_syntax"),
        ):
            with self.subTest(stage=stage):
                result = run(files, "Edit the function.", Replay([{"text": reply, "finish_reason": finish}]),
                             strategy="constrained-edit", budget=Budget(attempts=1))
                self.assertFalse(result.patch)
                self.assertEqual(result.events[0]["failure_stage"], stage)

    def test_backend_native_schema_payloads(self):
        class Server:
            def __init__(self, response):
                self.response = response

            def open(self, request, timeout):
                self.body = json.loads(request.data)
                return io.BytesIO(json.dumps(self.response).encode())

        for api, response in (
            ("openai", {"choices": [{"message": {"content": "{}"}, "finish_reason": "length"}]}),
            ("ollama", {"message": {"content": "{}"}, "done_reason": "length"}),
        ):
            with self.subTest(api=api):
                backend = LocalBackend("http://127.0.0.1:18081", "small", api)
                backend.opener = Server(response)
                result = backend.complete_structured([], 200, 30, 1, SCHEMA)
                self.assertEqual(result.finish_reason, "length")
                hardware_schema = (backend.opener.body["format"] if api == "ollama" else
                                   backend.opener.body["response_format"]["json_schema"]["schema"])
                self.assertEqual(hardware_schema, SCHEMA)
                backend.complete([], 200, 30, 1)
                self.assertNotIn("format", backend.opener.body)
                self.assertNotIn("response_format", backend.opener.body)
