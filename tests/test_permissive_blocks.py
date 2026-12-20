"""Exercise recovered edit envelopes through parsing, judging and both CLIs."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from microforge.agent import Budget, run
from microforge.backend import Replay
from microforge.bench import evaluate
from microforge.bundle import create_bundle, unpack_bundle
from microforge.scaffold import file_edits
from microforge.workspace import parse_edits


BLOCK = "<<<FILE core.py>>>\nvalue = 1\n<<<END>>>>"
WRAPPED = f"Here is the change:\n```\n{BLOCK}\n```\nDone."


class PermissiveBlockTests(unittest.TestCase):
    def setUp(self):
        self.files = {"core.py": (b"value = 0\n", 0o644)}

    def parse(self, text, **kwargs):
        return parse_edits(file_edits(text, self.files, set(self.files), permissive=True, **kwargs), self.files)

    def test_strict_rejects_prose_and_extra_terminator_character(self):
        for text in (WRAPPED, BLOCK, "Here:\n" + BLOCK.replace("END>>>>", "END>>>")):
            with self.subTest(text=text), self.assertRaises(ValueError):
                file_edits(text, self.files, set(self.files))
        ordinary = BLOCK.replace("END>>>>", "END>>>")
        self.assertEqual(file_edits(ordinary, self.files, set(self.files)),
                         file_edits(ordinary, self.files, set(self.files), permissive=True))

    def test_recovers_wrapped_and_unfenced_blocks(self):
        for text in (WRAPPED, BLOCK, "Here:\n" + BLOCK + "\nDone.", WRAPPED.replace("\n", "\r\n")):
            with self.subTest(text=text):
                self.assertEqual(self.parse(text)["core.py"][0].strip(), b"value = 1")

    def test_retains_every_block_across_separate_fences(self):
        second = "<<<FILE extra.py>>>\nvalue = 2\n<<<END>>>"
        for separator in ("\n", "\n```\n```python\n"):
            with self.subTest(separator=separator):
                changed = self.parse("Here:\n```\n" + BLOCK + separator + second + "\n```\nDone.")
                self.assertEqual(set(changed), {"core.py", "extra.py"})
                self.assertIn(b"value = 2", changed["extra.py"][0])

    def test_preserves_fenced_source_payload_and_existing_fenced_file_format(self):
        for text in ("<<<FILE core.py>>>\n```python\nvalue = 1\n```\n<<<END>>>>",
                     "core.py\n```python\nvalue = 1\n```\n<<<END>>>>"):
            with self.subTest(text=text):
                self.assertEqual(self.parse(text)["core.py"][0], b"value = 1\n")

    def test_rejects_incomplete_unknown_nested_and_duplicate_blocks(self):
        for text in ("<<<FILE broken.py>>>\nx = 1\n" + BLOCK,
                     BLOCK + "\n<<<FILE broken.py>>>\nx = 1",
                     "<<<UNKNOWN core.py>>>\nx = 1\n<<<END>>>\n" + BLOCK,
                     BLOCK + "\n" + BLOCK, BLOCK + "\nambiguous content\n" + BLOCK,
                     "```python\nvalue = 1\n```", BLOCK.replace("END>>>>", "END>>>>>")):
            with self.subTest(text=text), self.assertRaises(ValueError):
                self.parse(text)

    def test_keeps_path_visibility_and_symbol_restrictions(self):
        for target in ("../escape.py", ".env", "/absolute.py"):
            with self.subTest(target=target), self.assertRaises(ValueError):
                self.parse(WRAPPED.replace("core.py", target))
        with self.assertRaisesRegex(ValueError, "complete file"):
            file_edits(WRAPPED, self.files, set(), permissive=True)
        with self.assertRaisesRegex(ValueError, "named declaration"):
            self.parse(WRAPPED, symbol_only=True)

    def test_named_declarations_still_preserve_other_source(self):
        files = {"core.py": (b"value = 0\ndef f():\n    return 0\n", 0o644)}
        text = "Here:\n```\n<<<PYTHON core.py:f>>>\ndef f():\n    return 1\n<<<END>>>>\n```"
        edits = file_edits(text, files, set(), symbol_only=True, permissive=True)
        self.assertEqual(parse_edits(edits, files)["core.py"][0], b"value = 0\ndef f():\n    return 1\n")

    def test_agent_applies_option_and_still_rejects_invalid_python(self):
        for strategy in ("scaffold", "adaptive", "indexed-repair"):
            for enabled in (False, True):
                with self.subTest(strategy=strategy, enabled=enabled):
                    result = run(self.files, "Set value to 1", Replay([{"text": WRAPPED}]),
                                 strategy=strategy, budget=Budget(attempts=1), permissive_blocks=enabled)
                    self.assertEqual(bool(result.patch), enabled, result.events)
        result = run(self.files, "Set value to 1", Replay([{"text": WRAPPED.replace("value = 1", "def (")}]),
                     strategy="scaffold", budget=Budget(attempts=1), permissive_blocks=True)
        self.assertFalse(result.patch)


class PermissiveBlockBenchmarkTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)
        repo = self.root / "repo"
        repo.mkdir()
        (repo / "core.py").write_text("value = 0\n")
        self.manifest = self.root / "suite.json"
        self.manifest.write_text(json.dumps({"version": 1, "cases": [{
            "id": "value", "repo": "repo", "task": "Set value to 1",
            "accept": ["{python}", "-c", "import core; assert core.value == 1"],
            "replay": [{"text": WRAPPED}],
        }]}))
        self.budget = Budget(attempts=1)

    def evaluate(self, **kwargs):
        return evaluate(self.manifest, "scaffold", self.budget, 0, None, "mock", None, **kwargs)

    def test_benchmark_passes_option_and_records_both_parser_settings(self):
        strict = self.evaluate(trace=True)
        recovered = self.evaluate(trace=True, permissive_json=True, permissive_blocks=True)
        self.assertEqual(strict["summary"]["successes"], 0)
        self.assertEqual(recovered["summary"]["successes"], 1)
        self.assertTrue(recovered["permissive_blocks"])
        self.assertTrue(recovered["permissive_json"])
        replay = evaluate(self.manifest, "scaffold", self.budget, 0, None, "replay", None,
                          replay_report=recovered, permissive_json=True, permissive_blocks=True)
        self.assertEqual(replay["summary"]["successes"], 1)
        for flags in ({"permissive_json": True}, {"permissive_blocks": True}):
            with self.subTest(flags=flags), self.assertRaisesRegex(ValueError, "parser mode"):
                evaluate(self.manifest, "scaffold", self.budget, 0, None, "replay", None,
                         replay_report=recovered, **flags)
        legacy = {k: v for k, v in strict.items() if k not in ("permissive_json", "permissive_blocks")}
        replay = evaluate(self.manifest, "scaffold", self.budget, 0, None, "replay", None, replay_report=legacy)
        self.assertEqual(replay["summary"]["successes"], 0)

    def test_journal_requires_matching_block_mode(self):
        headers = []
        report = self.evaluate(permissive_blocks=True, on_start=headers.append)
        saved = (headers[0], {row["id"]: row for row in report["cases"]})
        resumed = self.evaluate(permissive_blocks=True, resume=saved)
        self.assertEqual(resumed["resumed_cases"], ["value"])
        with self.assertRaisesRegex(ValueError, "configuration does not match"):
            self.evaluate(resume=saved)

    def test_bundle_preserves_block_mode_for_replay(self):
        path = self.root / "run.zip"
        with create_bundle(path) as archive:
            self.evaluate(permissive_blocks=True, archive=archive)
        unpacked = self.root / "unpacked"
        unpack_bundle(path, unpacked)
        saved = json.loads((unpacked / "report.private.json").read_text())
        self.assertTrue(saved["permissive_blocks"])
        replay = evaluate(unpacked / "manifest.json", "scaffold", self.budget, 0, None, "replay", None,
                          replay_report=saved, permissive_blocks=True)
        self.assertEqual(replay["summary"]["successes"], 1)

    def test_both_cli_entry_points_apply_the_option(self):
        scripts = Path(sys.executable).parent
        replay = self.root / "replies.json"
        replay.write_text(json.dumps([{"text": WRAPPED}]))
        agent = subprocess.run([str(scripts / "microforge"), "Set value to 1", "--repo", str(self.root / "repo"),
                                "--replay", str(replay), "--strategy", "scaffold", "--attempts", "1",
                                "--permissive-blocks"], capture_output=True, text=True)
        self.assertEqual(agent.returncode, 0, agent.stderr)
        self.assertIn("+value = 1", agent.stdout)
        bench = subprocess.run([str(scripts / "microbench"), str(self.manifest), "--evidence", "mock",
                                "--strategy", "scaffold", "--attempts", "1", "--permissive-blocks"],
                               capture_output=True, text=True)
        self.assertEqual(bench.returncode, 0, bench.stderr)
        self.assertEqual(json.loads(bench.stdout)["summary"]["successes"], 1)


if __name__ == "__main__":
    unittest.main()
