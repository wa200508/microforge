import tempfile
import unittest
from pathlib import Path
from microforge.backend import Replay
from microforge.kernel import Agent, Kernel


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
