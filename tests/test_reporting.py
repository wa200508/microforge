"""Tests for typed report assembly and shared inference budgets."""

import json
import sys
import tempfile
import unittest
from pathlib import Path

from microforge.agent import Budget, run
from microforge.backend import Replay
from microforge.bench import evaluate


class Capture(Replay):
    def __init__(self, replies):
        super().__init__(replies)
        self.calls = []

    def complete(self, messages, limit, timeout, seed):
        self.calls.append((messages[-1]["content"], limit, seed))
        return super().complete(messages, limit, timeout, seed)


def contract(*, observes=False):
    return {"path": "report.json", "sections": [
        {"name": "purpose", "objective": "Determine the application category.",
         "fields": {"category": "string"}, "context_chars": 200, "output_tokens": 22},
        {"name": "measurements", "objective": "Report the number of queued entries.",
         "fields": {"queued": "integer", "labels": "strings"}, "context_chars": 240, "output_tokens": 30,
         "observes": observes},
    ]}


class ReportingTests(unittest.TestCase):
    def test_bindings_assemble_observed_data_without_inference(self):
        public = {"chars": 400, "seconds": 5, "steps": [
            {"name": "queue", "argv": ["{python}", "-c", 'print(\'{"count":2,"jobs":["a","b"]}\')'],
             "select": {"counts": "/count", "names": "/jobs"}},
            {"name": "rejected", "argv": ["{python}", "-c", "import sys; sys.exit(2)"], "expect": 2},
        ]}
        names = [{"step": "queue", "pointer": f"/data/names/{index}"} for index in range(2)]
        contract = {"path": "status.json", "sections": [{
            "name": "current", "objective": "Summarize the queue.",
            "fields": {"count": "integer", "labels": "strings", "missing": "boolean"},
            "context_chars": 400, "output_tokens": 0, "observes": True,
            "bindings": {"count": {"step": "queue", "pointer": "/data/counts"}, "labels": names,
                         "missing": {"step": "rejected", "pointer": "/exit", "equals": 2}},
        }]}
        backend = Capture([])
        result = run({}, "Describe the queue.", backend, strategy="structured-report",
                     report_contract=contract, observation_plan=public)
        self.assertEqual(json.loads(result.changed["status.json"][0]),
                         {"current": {"count": 2, "labels": ["a", "b"], "missing": True}})
        self.assertEqual(result.bound_sections, {"current": "bound"})
        self.assertEqual(backend.calls, [])
        names[1]["pointer"] = "/data/names/7"
        result = run({}, "Describe the queue.", backend, strategy="structured-report",
                     report_contract=contract, observation_plan=public)
        self.assertEqual(result.status, "incomplete_report")
        self.assertEqual(result.bound_sections, {"current": "invalid_observation"})
        self.assertFalse(result.patch)
        self.assertEqual(backend.calls, [])

    def test_sections_share_budget_and_only_assigned_section_sees_observations(self):
        inputs = {"README.md": (b"# Work orders\nThis application manages workshop job queues.\n", 0o644)}
        replies = [{"text": '{"category":"queue"}'}, {"text": '{"queued":2,"labels":["a","b"]}'}]
        backend = Capture(replies)
        plan = {"chars": 400, "seconds": 5, "steps": [{
            "name": "queue", "argv": ["{python}", "-c", "print('observed queue')"],
        }]}
        result = run(inputs, "Describe the work queue.", backend, strategy="structured-report",
                     budget=Budget(attempts=2, context_chars=440, output_tokens=52), seed=10,
                     observation_plan=plan, report_contract=contract(observes=True))
        self.assertEqual(result.status, "unchecked")
        self.assertEqual(json.loads(result.changed["report.json"][0]),
                         {"purpose": {"category": "queue"}, "measurements": {"queued": 2, "labels": ["a", "b"]}})
        self.assertEqual([(limit, seed) for _, limit, seed in backend.calls], [(22, 10), (30, 11)])
        self.assertNotIn("observed queue", backend.calls[0][0])
        self.assertIn("observed queue", backend.calls[1][0])
        self.assertEqual([event["phase"] for event in result.events], ["report/purpose", "report/measurements"])
        self.assertLessEqual(sum(event["evidence_chars"] for event in result.events), 440)

    def test_invalid_type_rejects_complete_artifact(self):
        replies = [{"text": '{"category":"queue"}'}, {"text": '{"queued":true,"labels":["a"]}'}]
        result = run({}, "Describe the work queue.", Replay(replies), strategy="structured-report",
                     report_contract=contract())
        self.assertEqual(result.status, "incomplete_report")
        self.assertEqual(result.events[-1]["status"], "invalid_report_section")
        self.assertFalse(result.patch)
        self.assertFalse(result.changed)

    def test_benchmark_verifies_the_assembled_artifact(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "repo").mkdir()
            manifest = root / "manifest.json"
            case = {
                "id": "queue", "repo": "repo", "task": "Describe the queue.",
                "report_contract": contract(), "artifacts": ["report.json"],
                "accept": [sys.executable, "-c",
                           "import json; from pathlib import Path; "
                           "r=json.loads(Path('report.json').read_bytes()); assert r['measurements']['queued']==2"],
                "replay": [{"text": '{"category":"queue"}'}, {"text": '{"queued":2,"labels":[]}'}],
            }
            manifest.write_text(json.dumps({"version": 1, "cases": [case]}), encoding="utf-8")
            report = evaluate(manifest, "structured-report", Budget(attempts=2), 0, None, "mock", None,
                              check_artifacts=True)
        self.assertEqual(report["summary"]["successes"], 1)
        self.assertEqual(report["summary"]["inference_calls"], 2)

    def test_rejects_contract_with_excessive_global_budget(self):
        with self.assertRaisesRegex(ValueError, "Combined report section limits"):
            run({}, "Describe the report.", Replay([]), strategy="structured-report",
                budget=Budget(attempts=2, output_tokens=40), report_contract=contract())


if __name__ == "__main__":
    unittest.main()
