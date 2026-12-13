"""Exercise declaration edits through the public agent pipeline."""

import json
import sys
import unittest

from microforge.agent import Budget, run
from microforge.backend import Replay


def generate(source, response, verify=()):
    return run({"tool.py": (source, 0o644)}, "Update the CLI output.", Replay([{"text": response}]),
               verify, "symbols", Budget(attempts=1))


class Capture(Replay):
    def __init__(self, replies):
        super().__init__(replies)
        self.calls = []

    def complete(self, messages, limit, timeout, seed):
        self.calls.append((messages[-1]["content"], limit))
        return super().complete(messages, limit, timeout, seed)


class SymbolStrategyTests(unittest.TestCase):
    def test_adaptive_symbols_repairs_the_candidate_and_preserves_other_changes(self):
        original = {"tool.py": (b"def run():\n    return 1\n", 0o644)}
        backend = Capture([
            {"text": "<<<PYTHON tool.py:run>>>\nfrom helper import value\ndef run():\n    return value() * 2\n<<<END>>>\n"
             "<<<FILE helper.py>>>\ndef value():\n    return 3\n<<<END>>>", "output_tokens": 42},
            {"text": "<<<PYTHON helper.py:value>>>\ndef value():\n    return 4\n<<<END>>>", "output_tokens": 12},
        ])
        verify = [sys.executable, "-c", "from tool import run; assert run() == 8, 'expected eight units'"]
        result = run(original, "Calculate eight units with a helper module.", backend, verify,
                     "adaptive-symbols", Budget(attempts=2, output_tokens=100))
        self.assertEqual(result.status, "passed", result.events)
        self.assertEqual([value for _, value in backend.calls], [75, 58])
        self.assertEqual([step["refines_candidate"] for step in result.events], [False, True])
        self.assertIn("expected eight units", backend.calls[1][0])
        self.assertIn("return value() * 2", backend.calls[1][0])
        self.assertEqual(set(result.changed), {"tool.py", "helper.py"})
        self.assertEqual(original, {"tool.py": (b"def run():\n    return 1\n", 0o644)})

    def test_invalid_retry_retains_diagnostic_and_never_returns_a_partial_patch(self):
        original = {"tool.py": (b"def run():\n    return 1\n", 0o644)}
        backend = Capture([
            {"text": "<<<PYTHON tool.py:run>>>\ndef run():\n    return 2\n<<<END>>>"},
            {"text": "<<<FILE tool.py>>>\ninvalid\n<<<END>>>"},
            {"text": "<<<PYTHON tool.py:run>>>\ndef run():\n    return 3\n<<<END>>>"},
        ])
        verify = [sys.executable, "-c", "from tool import run; assert run() == 8, 'still need eight units'"]
        result = run(original, "Calculate eight units.", backend, verify,
                     "adaptive-symbols", Budget(attempts=3, output_tokens=220))
        self.assertFalse(result.patch)
        self.assertEqual(result.changed, {})
        self.assertEqual([step["status"] for step in result.events], ["failed", "invalid_edit", "failed"])
        self.assertIn("still need eight units", backend.calls[2][0])
        self.assertIn("Rejected edit", backend.calls[2][0])
        self.assertIn("return 2", backend.calls[2][0])

    def test_adds_a_class_before_reversed_entry_guard_and_keeps_module_content(self):
        source = (b'"""CLI tools."""\r\nfrom __future__ import annotations\r\n\r\n'
                  b'def preserved():\r\n    return "unchanged"\r\n\r\n'
                  b'def run():\r\n    return "old"\r\n\r\n'
                  b'if "__main__" == __name__:\r\n    print(run())\r\n')
        response = """<<<PYTHON tool.py:run>>>
def run():
    return Formatter().render()
<<<END>>>
<<<PYTHON tool.py:Formatter>>>
import json
class Formatter:
    def render(self):
        return json.dumps({"value": 7})
<<<END>>>"""
        verify = [sys.executable, "-c",
                  "import json, subprocess, sys; "
                  "assert json.loads(subprocess.check_output([sys.executable, 'tool.py'])) == {'value': 7}"]
        result = generate(source, response, verify)
        self.assertEqual(result.status, "passed", result.events)
        edited = result.changed["tool.py"][0]
        self.assertIn(b'def preserved():\r\n    return "unchanged"\r\n', edited)
        self.assertIn(b'from __future__ import annotations\r\nimport json\r\n', edited)
        self.assertNotIn(b"\n", edited.replace(b"\r\n", b""))
        self.assertLess(edited.index(b"class Formatter"), edited.index(b'if "__main__" == __name__'))

    def test_rejects_existing_python_whole_file_and_anchored_edits(self):
        source = b"value = 1\n"
        responses = (
            "<<<FILE tool.py>>>\nvalue = 2\n<<<END>>>",
            json.dumps([{"path": "tool.py", "old": "1", "new": "2"}]),
        )
        for response in responses:
            with self.subTest(response=response):
                result = generate(source, response)
                self.assertFalse(result.patch)
                self.assertEqual(result.events[0]["status"], "invalid_edit")

    def test_rejects_overlapping_declarations_in_either_order(self):
        source = b"class Box:\n    def count(self):\n        return 0\n"
        whole = "<<<PYTHON tool.py:Box>>>\nclass Box:\n    def count(self):\n        return 1\n<<<END>>>\n"
        method = "<<<PYTHON tool.py:Box.count>>>\ndef count(self):\n    return 2\n<<<END>>>\n"
        for response in (whole + method, method + whole, method + method):
            result = generate(source, response)
            self.assertFalse(result.patch)
            self.assertIn("Overlapping edits", result.events[0]["detail"])

    def test_allows_new_files_with_existing_symbol_changes(self):
        source = b"def count():\n    return 1\n"
        response = ("<<<PYTHON tool.py:count>>>\ndef count():\n    return 2\n<<<END>>>\n"
                    "<<<FILE explain.txt>>>\nThe counter now returns two.\n<<<END>>>")
        result = generate(source, response)
        self.assertEqual(result.status, "unchecked", result.events)
        self.assertEqual(set(result.changed), {"tool.py", "explain.txt"})

    def test_module_fragment_applies_multiple_definitions_as_one_candidate(self):
        source = b"def execute():\n    return 0\n\nif __name__ == '__main__':\n    print(execute())\n"
        response = """<<<PYTHON tool.py>>>
from decimal import Decimal
class Scalar:
    def value(self):
        return Decimal("4.25")

def execute():
    return Scalar().value()
<<<END>>>"""
        verify = [sys.executable, "-c", "import subprocess, sys; "
                  "assert subprocess.check_output([sys.executable, 'tool.py']).strip() == b'4.25'"]
        result = generate(source, response, verify)
        self.assertEqual(result.status, "passed", result.events)
        self.assertIn(b"if __name__ == '__main__':\n    print(execute())\n", result.changed["tool.py"][0])

    def test_rejects_startup_code_and_unknown_python_module_targets(self):
        source = b"def keep():\n    return 1\n"
        cases = (
            ("<<<PYTHON tool.py>>>\ndef keep():\n    return 2\nkeep()\n<<<END>>>", "imports and declarations"),
            ("<<<PYTHON placeholder.py:keep>>>\ndef keep():\n    return 2\n<<<END>>>", "existing module path"),
        )
        for response, expected in cases:
            with self.subTest(expected=expected):
                result = generate(source, response)
                self.assertFalse(result.patch)
                self.assertIn(expected, result.events[0]["detail"])

    def test_completes_unambiguous_header_and_preserves_unchanged_entry_guard(self):
        source = b"def go():\n    return 1\n\nif __name__ == '__main__':\n    print(go())\n"
        response = "<<<PYTHON tool.py\ndef go():\n    return 2\nif __name__ == '__main__':\n    print(go())\n<<<END>>>"
        result = generate(source, response)
        self.assertEqual(result.status, "unchecked", result.events)
        self.assertTrue(result.events[0]["completed_module_header"])
        self.assertEqual(result.changed["tool.py"][0], source.replace(b"return 1", b"return 2"))
        for malformed in (response.removesuffix("<<<END>>>"), response.replace("tool.py", "unknown.py"),
                          response.replace("print(go())", "print('different startup')")):
            with self.subTest(malformed=malformed):
                rejected = generate(source, malformed)
                self.assertFalse(rejected.patch)
                self.assertEqual(rejected.events[0]["status"], "invalid_edit")


if __name__ == "__main__":
    unittest.main()
