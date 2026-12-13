import json
import subprocess
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from unittest import mock

from microforge import feedback_edits, retrieval, scope_repair
from microforge.agent import Budget, run
from microforge.backend import LocalBackend, Replay
from microforge.bench import evaluate
from microforge.bundle import create_bundle, unpack_bundle
from microforge.journal import read_journal
from microforge.kernel import Agent, Kernel
from microforge.workspace import parse_edits, patch_for, snapshot, source_context, verify


def reply(path, old, new):
    return {"text": json.dumps([{"path": path, "old": old, "new": new}])}


class WorkspaceTests(unittest.TestCase):
    @unittest.skipIf(sys.platform == "win32", "Directory symlinks may need elevated permissions on Windows")
    def test_normalizes_tracebacks_when_temp_parent_is_a_symlink(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            actual = root / "actual"
            actual.mkdir()
            alias = root / "alias"
            alias.symlink_to(actual, target_is_directory=True)
            with mock.patch.object(tempfile, "tempdir", str(alias)):
                check = verify({"module.py": (b"raise ValueError('example')\n", 0o644)},
                               [sys.executable, "-c", "import module"], 10)
        self.assertEqual(check.status, "failed")
        self.assertIn('File "<repo>/module.py"', check.output)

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

    def test_section_index_preserves_score_ties_and_budget_order(self):
        files = {
            "z.md": (b"# Common\nwords\n", 0o644),
            "a.md": (b"# Unrelated\nother\n", 0o644),
            "y.md": (b"# Common\nwords\n", 0o644),
        }
        index = retrieval.SectionIndex(files)
        sections = index.rank("common words", 200)
        self.assertEqual([section.path for section in sections], ["y.md", "z.md", "a.md"])
        size = len(sections[0].render())
        self.assertEqual(index.rank("common words", size), sections[:1])
        self.assertEqual(index.rank("common words", 0), [])
        self.assertEqual([section.path for section in index.rank("absent", 200)], ["a.md", "y.md", "z.md"])

    def test_focused_context_covers_multiple_questions_under_one_budget(self):
        files = {
            "account.md": (b"# Credential renewal\nRenew expired service grants.\n", 0o644),
            "items.md": (b"# Page cursor\nReuse the continuation for pagination.\n", 0o644),
            "background.md": (b"# Overview\n" + b"Implement the service, with examples.\n" * 25, 0o644),
        }
        index = retrieval.SectionIndex(files)
        questions = ("expired credential", "continuation cursor")
        limit = sum(len(section.render()) for section in index.sections if section.path != "background.md")
        complete = set()
        text = retrieval.section_context(files, "Implement the service", limit, complete=complete, focus=questions)
        self.assertLessEqual(len(text), limit)
        self.assertEqual(complete, {"account.md", "items.md"})
        self.assertEqual(text.count("Renew expired"), 1)
        self.assertEqual(text.count("continuation for"), 1)
        self.assertEqual(
            retrieval.section_context(files, "Implement the service", limit, focus=("xyzzy",)),
            retrieval.section_context(files, "Implement the service", limit),
        )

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


class AgentTests(unittest.TestCase):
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

    def test_adaptive_extracts_a_named_loop_predicate_without_inference(self):
        files = {
            "left.py": (b"def select(items, minimum):\n    found = []\n    for item in items:\n"
                        b"        if item < minimum:\n            continue\n"
                        b"        found.append(item)\n    return found\n", 0o644),
            "right.py": (b"def score(items, minimum):\n    total = 0\n    for item in items:\n"
                         b"        if item >= minimum:\n            total += item\n"
                         b"    return total\n", 0o644),
        }
        command = [sys.executable, "-c",
                   "from left import select; from right import score; from threshold import allow; "
                   "assert allow(2, 2) and not allow(1, 2); "
                   "assert select([1, 2, 3], 2) == [2, 3] and score([1, 2, 3], 2) == 5"]
        result = run(files, "Extract the admission rule into threshold.py as allow(item, minimum). "
                     "Use it in left.select and right.score.", Replay([]), command, strategy="adaptive")
        self.assertEqual(result.status, "passed")
        self.assertEqual(result.preflight["refactor"], "passed")
        self.assertEqual(result.events, [])
        self.assertEqual(set(result.changed), set(files) | {"threshold.py"})

    def test_scaffold_compiles_local_git_operations_with_repository_scope(self):
        recipe = {"git_workflow": {"path": "prepare.py", "function": "prepare", "repo_argument": "repo",
                                  "operations": [["switch", "stable"], ["cherry-pick", "fix"],
                                                 ["tag", "v3.0.1", "Release"], ["switch", "main"]]}}
        original = {"prepare.py": (b"RELEASE_SERIES = '3.0'\n\ndef prepare(repo):\n    raise NotImplementedError\n"
                                   b"\ndef status():\n    return RELEASE_SERIES\n", 0o644)}
        result = run(original, "Prepare a Git release using subprocess.", Replay([{"text": json.dumps(recipe)}]),
                     strategy="scaffold")
        self.assertEqual(result.status, "unchecked")
        code = result.changed["prepare.py"][0].decode()
        self.assertEqual(code.count('["git", "-C", str(repo)'), 4)
        self.assertIn("'tag', '-a', 'v3.0.1', '-m', 'Release'", code)
        self.assertTrue(code.startswith("RELEASE_SERIES = '3.0'\n"))
        self.assertTrue(code.endswith("def status():\n    return RELEASE_SERIES\n"))
        recipe["git_workflow"]["operations"] = [["push", "main"]]
        refused = run(original, "Prepare a Git release using subprocess.",
                      Replay([{"text": json.dumps(recipe)}]), strategy="scaffold", budget=Budget(attempts=1))
        self.assertFalse(refused.patch)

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

    def test_declarative_switches_to_editing_after_a_repeated_failed_recipe(self):
        workflow = {"git_workflow": {"path": "release.py", "function": "release", "repo_argument": "root",
                                     "operations": [["switch", "stable"]]}}
        stale = {"text": json.dumps(workflow), "output_tokens": 32}
        edit = {"text": ("<<<PYTHON release.py:release>>>\ndef release(root):\n    import subprocess\n"
                         "    subprocess.run(['git', '-C', str(root), 'switch', 'main'], check=True)\n<<<END>>>")}
        command = [sys.executable, "-c", """
from unittest.mock import patch
from release import release
with patch('subprocess.run') as git:
    release('.')
    git.assert_called_once_with(['git', '-C', '.', 'switch', 'main'], check=True)
"""]
        result = run({}, "Finish with main using Git via subprocess.", Replay([stale, stale, edit]), command,
                     strategy="declarative")
        self.assertEqual([event["phase"] for event in result.events], ["bind_recipe", "bind_recipe", "edit"])
        self.assertEqual(result.status, "passed")

    def test_scaffold_atomic_json_write_handles_failed_replace(self):
        files = {"settings.py": (b"def save(location, options):\n    pass\n", 0o644)}
        text = '<<<ATOMIC_JSON settings.py:save>>>\n["location", "options"]\n<<<END>>>'
        verifier = [sys.executable, "-c", """
from pathlib import Path
from unittest.mock import patch
from settings import save
target = Path("settings.json")
save(target, {"first": True})
prior = target.read_bytes()
with patch("os.replace", side_effect=OSError("blocked")) as replace:
    try:
        save(target, {"second": True})
    except OSError:
        pass
    else:
        raise AssertionError("missing OSError")
    source, dest = replace.call_args.args
    assert source.absolute().parent == dest.absolute().parent and dest == target
    assert not source.exists()
assert target.read_bytes() == prior
"""]
        result = run(files, "Save JSON atomically with os.replace",
                     Replay([{"text": text}]), verifier, strategy="scaffold")
        self.assertEqual(result.status, "passed")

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

    def test_benchmark_resumes_only_matching_completed_cases(self):
        manifest = Path(__file__).resolve().parents[1] / "benchmarks" / "smoke.json"
        header = []
        budget = Budget(attempts=1)
        cases = ("clamp", "cart")
        first = evaluate(manifest, "adaptive", budget, 3, None, "mock", None,
                         case_ids=cases, on_start=header.append)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "cases.jsonl"
            kept = first["cases"][0]
            with path.open("w", encoding="utf-8") as stream:
                stream.write(json.dumps({"type": "microbench-run", "configuration": header[0]}) + "\n")
                stream.write(json.dumps(kept) + "\n")
                stream.write('{"id":')
            saved = read_journal(path)
            resumed = evaluate(manifest, "adaptive", budget, 3, None, "mock", None,
                               case_ids=cases, resume=saved)
            self.assertEqual(resumed["cases"][0], kept)
            self.assertEqual(resumed["resumed_cases"], ["clamp"])
            self.assertEqual(resumed["summary"]["successes"], 2)
            with self.assertRaisesRegex(ValueError, "configuration does not match"):
                evaluate(manifest, "adaptive", budget, 4, None, "mock", None,
                         case_ids=cases, resume=saved)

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

    def test_verifier_can_request_a_single_parent_git_backport(self):
        source = b"""import subprocess

def upgrade(repo):
    subprocess.run(["git", "-C", repo, "merge", "feature/safety-net"], check=True)
    subprocess.run(["git", "-C", repo, "commit", "-m", "Backport"], check=True)
    subprocess.run(["git", "-C", repo, "tag", "-a", "v8", "-m", "Release"], check=True)
"""
        message = feedback_edits.PREFIX + json.dumps({
            "kind": "linear_git_backport", "path": "release.py", "function": "upgrade",
        })
        operation, changes = feedback_edits.proposal(message, {"release.py": (source, 0o644)})
        self.assertEqual(operation, "git_backport_repair")
        result = changes["release.py"][0]
        self.assertIn(b'"cherry-pick", "feature/safety-net"', result)
        self.assertNotIn(b'"commit"', result)
        self.assertIn(b'"tag", "-a", "v8"', result)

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

    def test_scaffold_compiles_an_idempotent_debit_before_balance_validation(self):
        files = {"inventory.py": (b"class Inventory:\n    pass\n", 0o644)}
        recipe = {"arguments": ["sku", "request", "units"], "lookup": "catalog.get",
                  "state": ["category", "available"], "ledger": "journal", "entries": "entries",
                  "balance": "remaining", "record": "add", "entry_identity": "sku", "entry_amount": "change"}
        text = "<<<LEDGER_DEBIT inventory.py:Inventory.reserve>>>\n" + json.dumps(recipe) + "\n<<<END>>>"
        command = [sys.executable, "-c", """
from types import SimpleNamespace
from inventory import Inventory
obj = Inventory()
obj.catalog = {'ABC': SimpleNamespace(category='available')}
entries = {}
def record(key, sku, change):
    entries[key] = SimpleNamespace(sku=sku, change=change)
obj.journal = SimpleNamespace(entries=entries, add=record,
    remaining=lambda sku: 5 + sum(x.change for x in entries.values() if x.sku == sku))
assert obj.reserve('ABC', 'first', 5) == 5
assert obj.reserve('ABC', 'first', 5) == 5
try:
    obj.reserve('ABC', 'other', 1)
except ValueError:
    pass
else:
    raise AssertionError('novel request must fail after exhaustion')
assert len(entries) == 1 and entries['first'].change == -5
"""]
        result = run(files, "Record a negative ledger entry against the remaining balance.",
                     Replay([{"text": text}]), command, strategy="scaffold")
        self.assertEqual(result.status, "passed")
        self.assertTrue(result.events[0]["compiled_ledger_debit"])

    def test_declarative_ledger_recipe_binds_a_caller_and_preserves_existing_actions(self):
        service_source = b"""class Journal:
    def remaining(self, sku):
        return sum(entry.delta for entry in self.entries.values() if entry.sku == sku)

    def post(self, key, sku, delta):
        pass


class Warehouse:
    def __init__(self):
        self.journal = Journal()

    def receive(self, sku):
        item = self.catalog.get(sku)
        item.kind = 'available'
"""
        files = {"stock.py": (service_source, 0o644),
                 "commands.py": (b"def execute(service, request):\n"
                                 b"    command = request['command']\n    sku = request['sku']\n"
                                 b"    if command == 'describe':\n        return {'sku': sku}\n"
                                 b"    raise ValueError('invalid command')\n", 0o644)}
        recipe = {
            "ledger_debit": {"path": "stock", "class": "Warehouse", "method": "hold",
                             "arguments": ["sku", "request_id", "units"], "eligible": "available",
                             "ledger": "journal", "balance": "remaining", "record": "post"},
            "route": {"path": "commands.py", "function": "execute", "action": "reserve",
                      "request_fields": ["sku", "request_id", "quantity"], "return_field": "reserved"},
        }
        command = [sys.executable, "-c", """
from commands import execute
from stock import Warehouse
from types import SimpleNamespace

service = Warehouse()
service.catalog = {'A': SimpleNamespace(kind='available')}
entries = {}
def post(key, sku, units):
    entries[key] = SimpleNamespace(sku=sku, delta=units)
service.journal = SimpleNamespace(entries=entries, remaining=lambda sku: 5, post=post)
assert execute(service, {'command': 'describe', 'sku': 'A'}) == {'sku': 'A'}
request = {'command': 'reserve', 'sku': 'A', 'request_id': '1', 'quantity': 5}
assert execute(service, request) == execute(service, request) == {'reserved': 5}
assert len(entries) == 1 and entries['1'].delta == -5
"""]
        result = run(files, "Reserve stock as a negative ledger entry against the balance.",
                     Replay([{"text": json.dumps(recipe)}]), command, strategy="declarative")
        self.assertEqual(result.status, "passed")
        self.assertTrue(result.events[0]["compiled_ledger_debit"])

        recipe["ledger_debit"].update({"class": "Journal", "method": "post", "eligible": True, "ledger": "self"})
        task = "Reserve stock through Warehouse with a negative ledger entry against the balance. Only available stock is eligible."
        recovered = run(files, task, Replay([{"text": json.dumps(recipe)}]), command, strategy="declarative")
        self.assertEqual(recovered.status, "passed")
        self.assertTrue(recovered.events[0]["compiled_ledger_debit"])

    def test_declarative_sqlite_accumulator_uses_supplied_names_and_preserves_module_scope(self):
        before = b"'use strict';\n\nconst PREFIX = 'sample';\n\n"
        source = before + b"""function load(file) {
  return {
    increment(changes) {},
    measure(sensor) {
      return 0;
    },
    dispose() {}
  };
}

module.exports = { load };
"""
        files = {"telemetry.cjs": (source, 0o644)}
        recipe = {"sqlite_accumulator": {"path": "telemetry.cjs", "table": "stats",
                                           "key_column": "instrument", "value_column": "count",
                                           "key_field": "sensor", "delta_field": "increment"}}
        task = "Use node:sqlite for atomic batch updates of integer deltas."
        result = run(files, task, Replay([{"text": json.dumps(recipe)}]), strategy="declarative")
        self.assertTrue(result.events[0]["compiled_sqlite_accumulator"])
        updated = result.changed["telemetry.cjs"][0]
        self.assertTrue(updated.startswith(before))
        self.assertTrue(updated.endswith(b"module.exports = { load };\n"))
        self.assertIn(b"    measure(key) {", updated)
        self.assertIn(b'change?.["sensor"]', updated)
        self.assertIn(b"_add.run(key, delta)", updated)

    def test_verifier_can_compose_repairs_in_one_attempt(self):
        text = ("<<<FILE export.py>>>\ndef matrix(count):\n"
                "    if count < 1:\n        raise ValueError('count')\n"
                "    return list({'a': count}.items())\n<<<END>>>")
        command = [sys.executable, "-c", """
from export import matrix
if matrix(2) != [['a', 2]]:
    print('MICROFORGE_DIAGNOSTIC {"kind":"json_array_pairs","path":"export.py","function":"matrix"}')
    raise SystemExit(1)
try:
    matrix(9)
except ValueError:
    pass
else:
    print('MICROFORGE_DIAGNOSTIC {"kind":"integer_upper_bound","path":"export.py",'
          '"function":"matrix","parameter":"count","maximum":8}')
    raise SystemExit(1)
"""]
        result = run({}, "Export the JSON array with count limited to 8", Replay([{"text": text}]),
                     command, "adaptive", Budget(attempts=1))
        self.assertEqual(result.status, "passed")
        self.assertEqual(result.events[0]["verified_repair_chain"],
                         ["array_pairs_repair", "integer_bound_repair"])
        self.assertEqual(len(result.events), 1)

    def test_structured_repairs_preserve_dependency_identity_and_exception_origin(self):
        source = b"""import builtins


def queue(adapter, send):
    driver = Driver(adapter)
    try:
        send()
        driver.flush()
    except OSError:
        return 'retry'
    except builtins.ValueError:
        return 'closed'
    return 'ok'
"""
        changed = {"job.py": (source, 0o644)}
        for details in (
            {"kind": "use_injected_dependency", "parameter": "adapter", "method": "flush"},
            {"kind": "scope_exception_handlers", "calls": ["send", "flush"],
             "exceptions": ["OSError", "ValueError"]},
        ):
            report = details | {"path": "job.py", "function": "queue"}
            _, changed = feedback_edits.proposal(feedback_edits.PREFIX + json.dumps(report), changed)

        namespace = {}
        exec(changed["job.py"][0], namespace)
        queue = namespace["queue"]

        class Adapter:
            def flush(self):
                raise OSError("flush failed")

        with self.assertRaisesRegex(OSError, "flush failed"):
            queue(Adapter(), lambda: None)

        def send():
            raise ValueError("send failed")

        with self.assertRaisesRegex(ValueError, "send failed"):
            queue(Adapter(), send)

    def test_port_repairs_preserve_mapping_order_and_exclude_booleans(self):
        text = """<<<FILE port.py>>>
def export(size):
    if not isinstance(size, int):
        raise ValueError('size')
    data = {'z': 1, 'a': 2}
    return [list(data.keys()), list(data.values())]
<<<END>>>
"""
        command = [sys.executable, "-c", """
import json
from port import export

def fail(kind, **fields):
    print('MICROFORGE_DIAGNOSTIC ' + json.dumps(dict(kind=kind, path='port.py', function='export', **fields)))
    raise SystemExit(1)

if export(1) != [['z', 1], ['a', 2]]:
    fail('mapping_columns_as_pairs')
try:
    export(True)
except ValueError:
    pass
else:
    fail('exact_integer_type', parameter='size')
"""]
        result = run({}, "Port an ordered mapping as pairs and accept integer size.", Replay([{"text": text}]),
                     command, "adaptive", Budget(attempts=1))
        self.assertEqual(result.status, "passed")
        self.assertEqual(result.events[0]["verified_repair_chain"], ["mapping_columns_repair", "integer_type_repair"])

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

    def test_bundle_is_replayable_and_stdout_omits_private_trace(self):
        manifest = Path(__file__).resolve().parents[1] / "benchmarks" / "smoke.json"
        with tempfile.TemporaryDirectory() as root:
            bundle = Path(root) / "test.zip"
            unpacked = Path(root) / "unpacked"
            with create_bundle(bundle) as archive:
                report = evaluate(manifest, "baseline", Budget(), 0, None, "mock", None,
                                  archive=archive, workers=3)
            self.assertEqual(report["workers"], 3)
            self.assertGreater(report["summary"]["wall_seconds"], 0)
            self.assertNotIn("replay", report["cases"][0])
            unpack_bundle(bundle, unpacked)
            saved = json.loads((unpacked / "report.private.json").read_text())
            replay = evaluate(unpacked / "manifest.json", "baseline", Budget(), 0, None,
                              "replay", None, replay_report=saved)
            self.assertEqual(replay["summary"]["successes"], 6)

    def test_external_judge_is_bundled_and_pinned_on_replay(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "case").mkdir()
            (root / "support").mkdir()
            judge = root / "support" / "judge.py"
            judge.write_text("from pathlib import Path\n"
                             "assert Path('output.txt').read_text() == 'correct'\n"
                             "assert not Path('support/judge.py').exists()\n")
            manifest = root / "suite.json"
            manifest.write_text(json.dumps({
                "version": 1,
                "support_files": ["support/judge.py"],
                "cases": [{
                    "id": "external-judge", "repo": "case", "task": "write the answer",
                    "accept": ["{python}", "{support}/judge.py"],
                    "replay": [reply("output.txt", None, "correct")],
                }],
            }))
            bundle = root / "suite.zip"
            with create_bundle(bundle) as archive:
                report = evaluate(manifest, "baseline", Budget(), 0, None, "mock", None,
                                  archive=archive)
            self.assertEqual(report["summary"]["successes"], 1)

            unpacked = root / "unpacked"
            unpack_bundle(bundle, unpacked)
            saved = json.loads((unpacked / "report.private.json").read_text())
            replay = evaluate(unpacked / "manifest.json", "baseline", Budget(), 0, None,
                              "replay", None, replay_report=saved)
            self.assertEqual(replay["summary"]["successes"], 1)
            (unpacked / "support" / "judge.py").write_text("raise SystemExit(0)\n")
            with self.assertRaisesRegex(ValueError, "Verifier support files changed"):
                evaluate(unpacked / "manifest.json", "baseline", Budget(), 0, None,
                         "replay", None, replay_report=saved)

    def test_benchmark_mock_roundtrips_trace(self):
        manifest = Path(__file__).resolve().parents[1] / "benchmarks" / "smoke.json"
        mocked = evaluate(manifest, "baseline", Budget(), 0, None, "mock", None, trace=True)
        replay = evaluate(manifest, "baseline", Budget(), 0, None, "replay", None, replay_report=mocked)
        self.assertEqual(mocked["summary"]["successes"], 6)
        self.assertEqual(replay["summary"]["successes"], 6)
        self.assertIsNone(replay["summary"]["output_tokens"])
        self.assertEqual(replay["evidence"], "replay")
        subset = evaluate(manifest, "baseline", Budget(), 0, None, "mock", None, case_ids=("clamp",))
        self.assertEqual([row["id"] for row in subset["cases"]], ["clamp"])
        with self.assertRaisesRegex(ValueError, "Unknown cases"):
            evaluate(manifest, "baseline", Budget(), 0, None, "mock", None, case_ids=("missing",))

    def test_benchmark_tracks_inference_before_checkpointing_a_case(self):
        manifest = Path(__file__).resolve().parents[1] / "benchmarks" / "smoke.json"
        events = []
        evaluate(manifest, "baseline", Budget(), 0, None, "mock", None, case_ids=("clamp",),
                 on_inference=events.append, progress=lambda case: events.append({"completed": case["id"]}))
        self.assertEqual([record.get("state") for record in events], ["started", "returned", None])
        self.assertEqual(events[0]["case"], "clamp")
        self.assertEqual(events[0]["attempt"], events[1]["attempt"])
        self.assertEqual(events[-1], {"completed": "clamp"})
        self.assertNotIn("text", events[1])


class KernelTests(unittest.TestCase):
    def test_in_flight_dispatch_survives_recovery_with_unknown_usage(self):
        class Interrupted:
            def complete_structured(self, messages, limit, timeout, seed, schema):
                raise KeyboardInterrupt

        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "agents.db"
            kernel = Kernel(path, Interrupted(), journal_dispatch=True)
            kernel.add(Agent("worker", "reader", "Find the entry point", max_tokens=8,
                             output_schema={"type": "object"}))
            with self.assertRaises(KeyboardInterrupt):
                kernel.dispatch(tokens=8, seconds=5, seed=12)
            kernel = Kernel(path, Replay([{"text": "{}", "output_tokens": 2}]), journal_dispatch=True)
            pending, = kernel.dispatch_history()
            self.assertEqual(pending["state"], "in_flight")
            self.assertIsNone(pending["output_tokens"])
            self.assertEqual(pending["reserved_tokens"], 8)
            self.assertTrue(kernel.transition("worker", "recover"))
            kernel.dispatch(tokens=8, seconds=5, seed=13)
            first, second = kernel.dispatch_history()
            self.assertEqual(first, pending)
            self.assertEqual((second["state"], second["seed"], second["output_tokens"]), ("completed", 13, 2))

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
