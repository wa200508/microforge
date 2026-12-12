"""Checks for bounded, snapshot-isolated command observations."""

import json
import sys
import tempfile
import unittest
from pathlib import Path
from time import monotonic

from microforge import observations
from microforge.agent import Budget, run
from microforge.backend import Replay
from microforge.bench import evaluate


def step(name, code, **fields):
    return {"name": name, "argv": ["{python}", "-c", code], **fields}


def plan(*steps, chars=600):
    return {"chars": chars, "seconds": 8, "steps": list(steps)}


class Capture(Replay):
    def complete(self, messages, limit, timeout, seed):
        self.prompt = messages[-1]["content"]
        return super().complete(messages, limit, timeout, seed)


class ObservationTests(unittest.TestCase):
    def test_command_sequence_shares_isolated_state_and_includes_selected_values(self):
        public = plan(
            step("write", "from pathlib import Path; Path('state.txt').write_text('ready')"),
            step("read", "import json; from pathlib import Path; "
                 "print(json.dumps({'a/b': {'xyz~': [Path('state.txt').read_text()]}, 'other': '!private!'}))",
                 select={"status": "/a~1b/xyz~0/0"}),
            step("expected-failure", "import sys; sys.exit(2)", expect=2),
        )
        starting = {"state.txt": (b"original", 0o644)}
        model = Capture([{"text": "<<<FILE answer.txt>>>\nready\n<<<END>>>"}])
        result = run(starting, "Write answer.txt", model, strategy="observed",
                     budget=Budget(attempts=1, context_chars=1000), observation_plan=public)
        self.assertEqual(starting["state.txt"][0], b"original")
        self.assertIn('"data":{"status":"ready"}', model.prompt)
        self.assertIn('"exit":2', model.prompt)
        self.assertNotIn("!private!", model.prompt)
        self.assertEqual(set(result.changed), {"answer.txt"})
        self.assertEqual(len(result.observations["steps"]), 3)
        self.assertTrue(all(row["included"] for row in result.observations["steps"]))

    def test_oversize_records_are_skipped_and_unexpected_exit_stops_sequence(self):
        public = observations.parse(plan(
            step("long", "print('x' * 600)"),
            step("small", "print(1)"),
            step("failed", "import sys; sys.exit(7)"),
            step("unused", "print('never run')"),
            chars=230,
        ), 800)
        rendered, info = observations.collect({}, public, monotonic() + 10)
        self.assertLessEqual(len(rendered), public.chars)
        self.assertEqual([(row["name"], row["included"]) for row in info["steps"]],
                         [("long", False), ("small", True), ("failed", True)])
        self.assertIn('"name":"failed","status":"unexpected_exit"', rendered)
        self.assertNotIn("never run", rendered)
        _, expired = observations.collect({}, public, monotonic() - 1)
        self.assertEqual(expired["steps"][0]["status"], "timeout")

    def test_validates_budget_and_projection_before_running(self):
        with self.assertRaisesRegex(ValueError, "context budget"):
            observations.parse(plan(step("read", "pass"), chars=800), 200)
        with self.assertRaisesRegex(ValueError, "valid JSON pointers"):
            observations.parse(plan(step("read", "pass", select={"bad": "/invalid~7"})), 1000)
        public = observations.parse(plan(step("read", "print('{}')", select={"missing": "/absent"})), 1000)
        _, info = observations.collect({}, public, monotonic() + 10)
        self.assertEqual(info["steps"][0]["status"], "invalid_output")

    def test_command_output_limit_drops_truncated_capture(self):
        public = observations.parse(plan(step("noisy", "print('tail' * 5000)")), 1000)
        rendered, info = observations.collect({}, public, monotonic() + 10)
        self.assertEqual(info["steps"][0]["status"], "output_limit")
        self.assertNotIn("tailtail", rendered)

    def test_benchmark_replay_checks_observation_digest(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "repo").mkdir()
            source = root / "trusted-source.txt"
            source.write_text("one", encoding="utf-8")
            manifest = root / "manifest.json"
            item = {
                "id": "case", "repo": "repo", "task": "Add proof.txt.",
                "public_observations": plan({
                    "name": "external-value", "argv": ["{python}", "-c",
                    "from pathlib import Path; import sys; print(Path(sys.argv[1]).read_text())", str(source)],
                }),
                "accept": [sys.executable, "-c", "from pathlib import Path; assert Path('proof.txt').is_file()"],
                "replay": [{"text": "<<<FILE proof.txt>>>\nready\n<<<END>>>"}],
            }
            manifest.write_text(json.dumps({"version": 1, "cases": [item]}), encoding="utf-8")
            budget = Budget(attempts=1)
            original = evaluate(manifest, "observed", budget, 0, None, "mock", None, trace=True)
            self.assertEqual(original["summary"]["successes"], 1)
            self.assertEqual(original["summary"]["observation_steps"], 1)
            matched = evaluate(manifest, "observed", budget, 0, None, "replay", None, replay_report=original)
            self.assertEqual(matched["summary"]["successes"], 1)
            source.write_text("two", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "Observation output changed"):
                evaluate(manifest, "observed", budget, 0, None, "replay", None, replay_report=original)


if __name__ == "__main__":
    unittest.main()
