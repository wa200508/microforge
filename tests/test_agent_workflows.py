import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from microforge import feedback_edits, scope_repair
from microforge.agent import Budget, run
from microforge.backend import Replay
from microforge.bench import evaluate
from microforge.workspace import snapshot
from tests._helpers import reply


class AgentWorkflowTests(unittest.TestCase):
    def test_indexed_repair_fixes_a_closure_counter_without_another_inference(self):
        new = ("def next_rows():\n    offset = 10\n    def advance():\n"
               "        \"\"\"Advance the cursor.\"\"\"\n        offset += 3\n        return offset\n"
               "    return [advance(), advance()]\n")
        for strategy, expected in [("indexed", "exhausted"), ("indexed-repair", "passed")]:
            with self.subTest(strategy=strategy):
                result = run({}, "Return increasing cursor positions", Replay([reply("cursor.py", None, new)]),
                             [sys.executable, "-c", "from cursor import next_rows; assert next_rows() == [13, 16]"],
                             strategy, Budget(attempts=1))
                self.assertEqual(result.status, expected, result.verification_logs)
                self.assertEqual(len(result.events), 1)
                if expected == "passed":
                    self.assertIn(b'"""Advance the cursor."""\n        nonlocal offset', result.changed["cursor.py"][0])

    def test_scope_repair_declines_stock_code_and_non_closure_locals(self):
        source = b"def outer():\n    count = 0\n    def bump():\n        count += 1\n    bump()\n"
        diagnostic = ("  File \"<repo>/work.py\", line 4, in bump\n"
                      "UnboundLocalError: cannot access local variable 'count' where it is not associated with a value")
        original = {"work.py": (source, 0o644)}
        self.assertIsNone(scope_repair.proposal(diagnostic, original, original))
        unrelated = {"work.py": (source.replace(b"count = 0", b"other = 0"), 0o644)}
        self.assertIsNone(scope_repair.proposal(diagnostic, unrelated, {}))
        external = diagnostic.replace("UnboundLocalError", '  File "/dependency/helper.py", line 4, in bump\nUnboundLocalError')
        self.assertIsNone(scope_repair.proposal(external, original, {}))
        repaired = scope_repair.proposal(diagnostic, original, {})
        self.assertIn(b"nonlocal count", repaired[1]["work.py"][0])
        windows = diagnostic.replace("/work.py", "\\work.py").replace("\n", "\r\n") + "\r\n"
        self.assertEqual(scope_repair.proposal(windows, original, {}), repaired)

    def test_regression_first_integrates_test_and_repair_under_one_budget(self):
        original = {"engine.py": (b"def enabled(number):\n    return number > 4\n", 0o644)}
        test = "from engine import enabled\nassert enabled(4) and not enabled(3)"
        fix = "<<<PYTHON engine.py:enabled>>>\ndef enabled(number):\n    return number >= 4\n<<<END>>>"
        backend = Replay([{"text": test, "output_tokens": 23}, {"text": fix, "output_tokens": 30}])
        result = run(original, "Fix the boundary and add a regression test", backend,
                     [sys.executable, "test_engine.py"], "regression-first",
                     Budget(attempts=2, output_tokens=100), 13, artifacts=["test_engine.py"])
        self.assertEqual(result.status, "passed")
        self.assertEqual(set(result.changed), {"engine.py", "test_engine.py"})
        self.assertEqual([step["status"] for step in result.events], ["regression_staged", "passed"])
        self.assertEqual([step["reserved_output_tokens"] for step in result.events], [50, 77])
        self.assertEqual([step["seed"] for step in result.events], [13, 14])

    def test_regression_first_rejects_passing_stock_test_or_test_rewrite(self):
        argv = [sys.executable, "test_engine.py"]
        for replies, expected in [
            ([{"text": "assert True"}], "regression_rejected"),
            ([{"text": "assert False"}, {"text": "<<<FILE test_engine.py>>>\nassert True\n<<<END>>>"}],
             "regression_modified"),
        ]:
            with self.subTest(expected=expected):
                result = run({}, "Demonstrate the original failure", Replay(replies), argv,
                             "regression-first", Budget(attempts=2), artifacts=["test_engine.py"])
                self.assertFalse(result.patch)
                self.assertEqual(result.events[-1]["status"], expected)

    def test_required_artifact_retains_a_valid_partial_edit_for_repair(self):
        existing = {"core.py": (b"value = 0\n", 0o644)}
        missing_note = "<<<FILE core.py>>>\nvalue = 1\n<<<END>>>"
        note = "<<<FILE explanation.md>>>\nThe value is now 1.\n<<<END>>>"
        result = run(existing, "Set value and describe the change.", Replay([
            {"text": missing_note}, {"text": note},
        ]), strategy="adaptive", budget=Budget(attempts=2), artifacts=["explanation.md"])
        self.assertEqual(result.events[0]["missing_artifacts"], ["explanation.md"])
        self.assertEqual(result.changed["core.py"][0], b"value = 1\n")
        self.assertIn("explanation.md", result.changed)

    def test_microbench_checks_declared_artifact_paths_when_enabled(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "repo").mkdir()
            manifest = root / "manifest.json"
            manifest.write_text(json.dumps({
                "version": 1, "cases": [{
                    "id": "example", "repo": "repo", "task": "Create a module and describe it.",
                    "artifacts": ["explanation.md"],
                    "accept": ["{python}", "-c", "from core import value; assert value == 1"],
                    "replay": [reply("core.py", None, "value = 1\n")],
                }],
            }), encoding="utf-8")
            budget = Budget(attempts=1)
            ordinary = evaluate(manifest, "baseline", budget, 0, None, "mock", None)
            enforced = evaluate(manifest, "baseline", budget, 0, None, "mock", None, check_artifacts=True)
        self.assertEqual(ordinary["summary"]["successes"], 1)
        self.assertEqual(enforced["summary"]["successes"], 0)
        self.assertTrue(enforced["check_artifacts"])
        self.assertEqual(enforced["cases"][0]["attempts"][0]["missing_artifacts"], ["explanation.md"])

    def test_indexed_strategy_retrieves_sections_and_preserves_unshown_code(self):
        class Capture(Replay):
            def complete(self, messages, limit, timeout, seed):
                self.prompt = messages[-1]["content"]
                return super().complete(messages, limit, timeout, seed)

        filler = "".join(f"def unrelated_{index}():\n    return {index}\n\n" for index in range(22))
        original = filler + "def checksum(value):\n    return value ^ 1\n"
        files = {
            "decoder.py": (original.encode(), 0o644),
            "device.md": (b"# Calibration\n" + b"details\n" * 100
                           + b"\n# Checksum rule\nUse XOR with the integer seven.\n", 0o644),
        }
        reply = "<<<PYTHON decoder.py:checksum>>>\ndef checksum(value):\n    return value ^ 7\n<<<END>>>"
        backend = Capture([{"text": reply}])
        result = run(files, "Implement the checksum rule", backend, strategy="indexed",
                     budget=Budget(attempts=1, context_chars=290))
        self.assertIn("def checksum(value)", backend.prompt)
        self.assertIn("Use XOR", backend.prompt)
        self.assertEqual(result.changed["decoder.py"][0].decode(), original.replace("^ 1", "^ 7"))

        whole = Capture([{"text": "<<<FILE decoder.py>>>\ndef checksum(value): return value ^ 7\n<<<END>>>"}])
        blocked = run(files, "Implement the checksum rule", whole, strategy="indexed",
                      budget=Budget(attempts=1, context_chars=290))
        self.assertEqual(blocked.events[0]["status"], "invalid_edit")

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

    def test_adaptive_repairs_off_by_one_without_calling_model(self):
        original = {"capacity.py": (b"def fits(n):\n    if n < 4:\n        return True\n    return False\n", 0o644)}
        result = run(original, "Fix capacity.py at the boundary of four", Replay([]),
                     [sys.executable, "-c",
                      "from capacity import fits; assert fits(3) and fits(4) and not fits(5)"],
                     strategy="adaptive")
        self.assertEqual(result.status, "passed")
        self.assertEqual(result.preflight["status"], "failed")
        self.assertEqual(result.preflight["mutations"], ["passed"])
        self.assertEqual(result.events, [])
        self.assertIn(b"<=", result.changed["capacity.py"][0])

    def test_scaffold_checks_syntax_and_preserves_path_validation(self):
        files = {"module.py": (b"x = 0\n", 0o644)}
        replies = [{"text": text} for text in (
            "<<<FILE ../outside.py>>>\nx = 1\n<<<END>>>",
            "<<<FILE module.py>>>\nx =\n<<<END>>>",
            "<<<FILE module.py>>>\nx = 1\n<<<END>>>",
        )]
        result = run(files, "Set x to 1", Replay(replies), strategy="scaffold")
        self.assertEqual([event["status"] for event in result.events],
                         ["invalid_edit", "invalid_edit", "unchecked"])
        self.assertEqual(result.changed["module.py"][0], b"x = 1\n")

    def test_adaptive_adds_unambiguous_import_and_preserves_module_header(self):
        files = {"module.py": (b'"""A module."""\nfrom __future__ import annotations\n', 0o644)}
        text = ('<<<FILE module.py>>>\n"""A module."""\nfrom __future__ import annotations\n'
                'def encode():\n    return json.dumps([1])\n<<<END>>>')
        result = run(files, "Implement encode", Replay([{"text": text}]),
                     [sys.executable, "-c", "from module import encode; assert encode() == '[1]'"],
                     strategy="adaptive")
        self.assertEqual(result.status, "passed")
        self.assertEqual(result.events[0]["automatic_imports"], {"module.py": ["json"]})
        self.assertIn(b"from __future__ import annotations\nimport json\n", result.changed["module.py"][0])

    def test_scaffold_applies_named_edits_and_recovers_an_indented_method(self):
        source = b"class Counter:\n    def get(self):\n        return 1\n\n\ndef keep():\n    return True\n"
        files = {"counter.py": (source, 0o644)}
        text = "<<<FILE counter.py>>>\n    def reset(self):\n        return 0\n<<<END>>>"
        recovered = run(files, "Add reset", Replay([{"text": text}]), strategy="scaffold")
        updated = recovered.changed["counter.py"][0]
        self.assertIn(b"    def get(self):\n        return 1\n", updated)
        self.assertIn(b"    def reset(self):\n        return 0\n", updated)
        self.assertTrue(updated.endswith(b"def keep():\n    return True\n"))

        text = ("<<<PYTHON counter.py:Counter.get>>>\ndef get(self):\n    return 2\n<<<END>>>\n"
                "<<<PYTHON counter.py:Counter.set>>>\ndef set(self):\n    return 3\n<<<END>>>")
        named = run(files, "Update the get and set methods", Replay([{"text": text}]), strategy="scaffold")
        updated = named.changed["counter.py"][0]
        self.assertIn(b"    def get(self):\n        return 2\n", updated)
        self.assertIn(b"    def set(self):\n        return 3\n", updated)
        self.assertTrue(updated.endswith(b"def keep():\n    return True\n"))

    def test_declarative_requests_bindings_and_falls_back_to_adaptive_context(self):
        class Capture(Replay):
            def complete(self, messages, limit, timeout, seed):
                self.system = messages[0]["content"]
                return super().complete(messages, limit, timeout, seed)

        workflow = {"git_workflow": {"path": "release.py", "function": "release", "repo_argument": "root",
                                     "operations": [["switch", "stable"]]}}
        backend = Capture([{"text": json.dumps(workflow)}])
        result = run({}, "Release with Git using subprocess.", backend, strategy="declarative")
        self.assertIn("Return only the JSON object", backend.system)
        self.assertNotIn("Return only complete changed UTF-8 files", backend.system)
        self.assertEqual(result.events[0]["requested_recipe"], "git_workflow")
        self.assertTrue(result.events[0]["compiled_git_workflow"])

        backend = Capture([reply("value.py", None, "VALUE = 1\n")])
        result = run({}, "Set a value in value.py", backend, strategy="declarative")
        self.assertIn("Return only complete changed UTF-8 files", backend.system)
        self.assertNotIn("requested_recipe", result.events[0])
        self.assertIn("value.py", result.changed)

    def test_scaffold_normalizes_fenced_symbol_payload_and_imports(self):
        files = {"sample.py": (b"def format_value(value):\n    return str(value)\n\ndef intact():\n    return 8\n", 0o644)}
        text = ("PYTHON sample.py:format_value\n```python\nfrom json import dumps\n\n"
                "def format_value(value):\n    return dumps(value)\n```\n<<<END>>")
        result = run(files, "Encode a value", Replay([{"text": text}]), strategy="scaffold")
        self.assertEqual(result.status, "unchecked")
        written = result.changed["sample.py"][0]
        self.assertIn(b"from json import dumps", written)
        self.assertIn(b"return dumps(value)", written)
        self.assertTrue(written.endswith(b"def intact():\n    return 8\n"))

    def test_adaptive_adds_test_reported_integer_bound_without_another_model_call(self):
        text = ("<<<FILE control.py>>>\ndef power(setting):\n"
                "    if type(setting) is not int or setting < 0:\n"
                "        raise ValueError('setting')\n    return setting\n<<<END>>>")
        command = [sys.executable, "-c", """
from control import power
assert power(15) == 15
try:
    power(16)
except ValueError:
    pass
else:
    print('MICROFORGE_DIAGNOSTIC {"kind":"integer_upper_bound","path":"control.py",'
          '"function":"power","parameter":"setting","maximum":15}')
    raise SystemExit(1)
"""]
        result = run({}, "Reject settings above 15", Replay([{"text": text}]), command,
                     strategy="adaptive", budget=Budget(attempts=1))
        self.assertEqual(result.status, "passed")
        self.assertEqual(result.events[0]["integer_bound_repair"], "passed")
        self.assertEqual(len(result.events), 1)
        self.assertIn(b"setting > 15", result.changed["control.py"][0])

    def test_scaffold_compiles_a_versioned_status_map(self):
        prior = b"def read(location):\n    pass\n\ndef write(path, value):\n    pass\n"
        files = {"store.py": (prior, 0o644)}
        recipe = {"status_migration": {
            "path": "store.py", "load": "read", "save": "write", "mark": "finish", "legacy_list": "closed",
            "status_map": "tickets", "version_key": "schema", "version": 3,
            "completed": "resolved", "statuses": ["resolved", "queued"],
        }}
        command = [sys.executable, "-c", """
import json
from pathlib import Path
from store import read, finish
path = Path("ticket-log.json")
legacy = '{"closed":["first","first"]}'
path.write_text(legacy)
assert read(location=path) == {"closed":["first"]} and path.read_text() == legacy
assert finish(path, "third") == ["first", "third"]
assert json.loads(path.read_text()) == {"schema":3,"tickets":{"first":"resolved","third":"resolved"}}
path.write_text('{"schema":3,"tickets":{"first":"queued","third":"resolved"}}')
assert finish(path, "third") == ["third"]
assert json.loads(path.read_text())["tickets"]["first"] == "queued"
"""]
        result = run(files, "Migrate legacy JSON to version 3 with atomic replacement",
                     Replay([{"text": json.dumps(recipe)}]), command, strategy="scaffold")
        self.assertEqual(result.status, "passed")
        self.assertTrue(result.events[0]["compiled_status_migration"])

    def test_adaptive_restarts_from_original_after_repeated_failed_edit(self):
        files = {"module.py": (b"value = 1\n", 0o644)}
        prompts = []

        class Capture(Replay):
            def complete(self, messages, *arguments):
                prompts.append(messages[-1]["content"])
                return super().complete(messages, *arguments)

        bad = {"text": "<<<FILE module.py>>>\nvalue = 2\n<<<END>>>"}
        good = {"text": "<<<FILE module.py>>>\nvalue = 3\n<<<END>>>"}
        command = [sys.executable, "-c", "from module import value; assert value == 3"]
        result = run(files, "Fix the value", Capture([bad, bad, good]), command, "adaptive")
        self.assertEqual(result.status, "passed")
        self.assertIn("value = 2", prompts[1])
        self.assertIn("value = 1", prompts[2])
        self.assertIn("Start from the original snapshot", prompts[2])

    def test_adaptive_resolves_exception_qualifier_from_a_unique_sibling(self):
        files = {
            "sender.py": (b"def attempt(send):\n    return send()\n", 0o644),
            "wire.py": (b"class Closed(Exception):\n    pass\n", 0o644),
        }
        text = ("<<<PYTHON sender.py:attempt>>>\ndef attempt(send):\n    try:\n        return send()\n"
                "    except protocol.Closed:\n        return 'closed'\n<<<END>>>")
        command = [sys.executable, "-c", """
from sender import attempt
from wire import Closed
def broken():
    raise Closed()
assert attempt(broken) == "closed"
"""]
        result = run(files, "Handle the library exception", Replay([{"text": text}]),
                     command, strategy="adaptive", budget=Budget(attempts=1))
        self.assertEqual(result.status, "passed")
        self.assertEqual(result.events[0]["automatic_imports"], {"sender.py": ["wire as protocol"]})
        result = run(files | {"other.py": files["wire.py"]}, "Handle the library exception",
                     Replay([{"text": text}]), command, strategy="adaptive", budget=Budget(attempts=1))
        self.assertFalse(result.patch)
        self.assertNotIn("automatic_imports", result.events[0])

    def test_verifier_can_request_draining_all_batches(self):
        source = b"""def collect(pager, visit):
    page = pager.next_page()
    for value in page:
        visit(value)
"""
        message = feedback_edits.PREFIX + json.dumps({
            "kind": "exhaust_batches", "path": "consumer.py", "function": "collect", "acquire": "next_page",
        })
        operation, changes = feedback_edits.proposal(message, {"consumer.py": (source, 0o644)})
        self.assertEqual(operation, "batch_loop_repair")
        self.assertIn(b"while (page := pager.next_page()):", changes["consumer.py"][0])
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "consumer.py").write_bytes(changes["consumer.py"][0])
            subprocess.run([sys.executable, "-c", """
from consumer import collect
from types import SimpleNamespace
batches = iter([[1], [2, 3], []])
values = []
collect(SimpleNamespace(next_page=lambda: next(batches)), values.append)
assert values == [1, 2, 3]
"""], cwd=root, check=True)

    def test_verifier_can_request_wrapping_a_specific_return_value(self):
        source = b"""def route(service, action):
    if action == 'run':
        return service.start(42)
    return service.check()
"""
        message = feedback_edits.PREFIX + json.dumps({
            "kind": "wrap_return_value", "path": "route.py", "function": "route",
            "callee": "service.start", "field": "started",
        })
        operation, changes = feedback_edits.proposal(message, {"route.py": (source, 0o644)})
        self.assertEqual(operation, "return_shape_repair")
        updated = changes["route.py"][0]
        self.assertIn(b"return {'started': service.start(42)}", updated)
        self.assertIn(b"return service.check()", updated)

    def test_scaffold_rejects_full_replacement_of_truncated_file(self):
        files = {"big.py": ((b"# preserved\n" * 60) + b"x = 0\n", 0o644)}
        text = "<<<FILE big.py>>>\nx = 1\n<<<END>>>"
        result = run(files, "Change x in big.py", Replay([{"text": text}]),
                     strategy="scaffold", budget=Budget(attempts=1, context_chars=100))
        self.assertFalse(result.patch)
        self.assertIn("did not include the complete file", result.events[0]["detail"])

    def test_adaptive_revises_a_candidate_without_losing_other_changes(self):
        files = {"a.py": (b"x = 0\n", 0o644), "b.py": (b"y = 0\n", 0o644)}
        replies = [{"text": text} for text in (
            "<<<FILE a.py>>>\nx = 7\n<<<END>>>\n<<<FILE b.py>>>\ny = 1\n<<<END>>>",
            "<<<FILE b.py>>>\ny = 2\n<<<END>>>",
        )]
        result = run(files, "Update x to 7 and y to 2", Replay(replies),
                     [sys.executable, "-c", "from a import x; from b import y; assert (x, y) == (7, 2)"],
                     strategy="adaptive", budget=Budget(attempts=2))
        self.assertEqual([event["status"] for event in result.events], ["failed", "passed"])
        self.assertEqual(result.changed["a.py"][0], b"x = 7\n")
        self.assertEqual(result.changed["b.py"][0], b"y = 2\n")

    def test_planned_handoff_uses_one_budget_and_same_backend(self):
        class Capture(Replay):
            def __init__(self):
                super().__init__([
                    {"text": '{"files":["out.py"],"invariants":["Export value"]}'},
                    {"text": "<<<FILE out.py>>>\nvalue = 5\n<<<END>>>"},
                ])
                self.calls = []

            def complete(self, messages, limit, timeout, seed):
                self.calls.append((messages, limit, seed))
                return super().complete(messages, limit, timeout, seed)

        backend = Capture()
        result = run({}, "Export a value in out.py", backend, strategy="planned",
                     budget=Budget(attempts=2, output_tokens=256))
        self.assertEqual([event["phase"] for event in result.events], ["plan", "edit"])
        self.assertEqual([call[1] for call in backend.calls], [64, 192])
        self.assertIn("Export value", backend.calls[-1][0][-1]["content"])
        self.assertEqual(backend.calls[0][0][0], backend.calls[1][0][0])
        self.assertTrue(backend.calls[1][0][-1]["content"].startswith(
            backend.calls[0][0][-1]["content"].partition("\n\nPlanning pass:")[0]))
        self.assertIn("out.py", result.changed)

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
