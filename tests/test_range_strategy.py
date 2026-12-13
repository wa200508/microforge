"""Exercise indexed line edits through the runtime and the verifier."""

import sys
import unittest

from microforge import retrieval
from microforge.agent import Budget, run
from microforge.backend import Replay


class RangeStrategyTests(unittest.TestCase):
    def submit(self, files, text, **kwargs):
        return run(files, "Update only the requested behavior.", Replay([{"text": text}]),
                   strategy="range-repair", budget=Budget(attempts=1, **kwargs))

    def test_line_addresses_distinguish_duplicate_text_and_preserve_crlf(self):
        files = {"work.py": (b"def alpha():\r\n    return 1\r\n\r\ndef beta():\r\n    return 1", 0o755)}
        response = ("<<<INSERT work.py:6>>>\n\n# EOF\n<<<END>>>\n"
                    "<<<REPLACE work.py:2-2>>>\n    return 2\n<<<END>>>")
        result = self.submit(files, response)
        self.assertEqual(result.status, "unchecked", result.events)
        self.assertEqual(result.changed["work.py"],
                         (b"def alpha():\r\n    return 2\r\n\r\ndef beta():\r\n    return 1\r\n\r\n# EOF\r\n", 0o755))

    def test_adjacent_spans_apply_against_original_and_can_create_files(self):
        files = {"data.txt": (b"one\ntwo\nthree\nfour\n", 0o644)}
        response = ("<<<REPLACE data.txt:3-4>>>\nlast\n<<<END>>>\n"
                    "<<<REPLACE data.txt:2-2>>>\n<<<END>>>\n"
                    "<<<FILE added.txt>>>\nadded\n<<<END>>>")
        result = self.submit(files, response)
        self.assertEqual(result.changed["data.txt"][0], b"one\nlast\n")
        self.assertEqual(result.changed["added.txt"][0], b"added\n")
        self.assertEqual(result.events[0]["line_edit_blocks"], 3)

    def test_rejects_unshown_lines_duplicate_addresses_and_partial_replies(self):
        files = {"data.txt": (b"short\n" + b"hidden " * 280 + b"\nnever shown\n", 0o644)}
        visible = {}
        rendered = retrieval.section_context(files, "short", 95, visible_lines=visible)
        self.assertEqual(visible, {"data.txt": {1, 3}})
        self.assertIn("1|short\n", rendered)
        self.assertLessEqual(len(rendered), 95)
        for response in (
            "<<<REPLACE data.txt:1-3>>>\nwhole\n<<<END>>>",
            "<<<INSERT data.txt:2>>>\nwrong\n<<<END>>>",
            "<<<REPLACE data.txt:1-1>>>\none\n<<<END>>>\n<<<INSERT data.txt:1>>>\ntwo\n<<<END>>>",
            "<<<REPLACE data.txt:1-1>>>\none\n<<<END>>>\n<<<FILE next.txt>>>\nunfinished",
            "<<<REPLACE data.txt:1-1>>>\n<<<FILE next.txt>>>\nonly one footer\n<<<END>>>",
            "<<<FILE data.txt>>>\nwhole\n<<<END>>>",
            "<<<FILE ../escape>>>\nwrong\n<<<END>>>",
        ):
            with self.subTest(response=response):
                result = self.submit(files, response, context_chars=95)
                self.assertEqual(result.events[0]["status"], "invalid_edit", result.events)
                self.assertEqual(result.changed, {})

    def test_traceback_locations_restore_a_hidden_excerpt_within_the_budget(self):
        files = {"calc.py": (b"def value():\n    return 1 / 0\n", 0o644),
                 "guide.md": (b"# Local temperature units\n" + b"Celsius " * 10 + b"\n", 0o644)}
        output = ('  File "<repo>/calc.py", line 2, in value\n'
                  '  File "<repo>\\calc.py", line 2, in value\n'
                  '  File "/other/calc.py", line 1, in value\n')
        locations = retrieval.traceback_locations(output, files)
        self.assertEqual(locations, (("calc.py", 2),))
        visible = {}
        retrieval.section_context(files, "Celsius temperature units", 160, visible_lines=visible)
        self.assertNotIn("calc.py", visible)
        rendered = retrieval.section_context(files, "Celsius temperature units", 160, visible_lines=visible,
                                             locations=locations)
        self.assertIn("2|    return 1 / 0", rendered)
        self.assertLessEqual(len(rendered), 160)

    def test_retained_candidate_is_renumbered_after_verification(self):
        class Capture(Replay):
            prompts = []

            def complete(self, messages, limit, timeout, seed):
                self.prompts.append(messages[-1]["content"])
                return super().complete(messages, limit, timeout, seed)

        backend = Capture([
            {"text": "<<<INSERT work.py:1>>>\nFACTOR = 3\n\n<<<END>>>\n"
                     "<<<REPLACE work.py:2-2>>>\n    return 2 * FACTOR\n<<<END>>>", "output_tokens": 40},
            {"text": "<<<REPLACE work.py:4-4>>>\n    return 3 * FACTOR\n<<<END>>>", "output_tokens": 20},
        ])
        files = {"work.py": (b"def run():\n    return 1\n", 0o644)}
        verifier = [sys.executable, "-c", "from work import run\nassert run() == 9, 'expected nine'"]
        result = run(files, "Calculate nine using a global multiplier.", backend, verifier,
                     "range-repair", Budget(attempts=2, output_tokens=100))
        self.assertEqual(result.status, "passed", result.events)
        self.assertEqual([step["refines_candidate"] for step in result.events], [False, True])
        self.assertIn("4|    return 2 * FACTOR", backend.prompts[1])
        self.assertIn("expected nine", backend.prompts[1])
        self.assertEqual(result.changed["work.py"][0], b"FACTOR = 3\n\ndef run():\n    return 3 * FACTOR\n")


if __name__ == "__main__":
    unittest.main()
