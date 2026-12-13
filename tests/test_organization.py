import tempfile
import unittest
from pathlib import Path

from microforge.backend import Replay
from microforge.kernel import Agent, Kernel
from microforge.organization import ExceptionPolicy, Organization


GLOBAL = "/blackboard/global"
LEFT = "/blackboard/engineering/left"
RIGHT = "/blackboard/engineering/right"
EVIDENCE = "/blackboard/research/left"


def worker(name, supervisor="executive", *, output=LEFT + "/patch", reads=(GLOBAL,), tokens=25, requires=()):
    return {"op": "assign", "assignment": {
        "identity": name, "role": "engineer", "supervisor": supervisor, "objective": "Repair assigned component",
        "tokens": tokens, "requires": requires, "reads": reads, "grants": (output,), "output": output,
    }}


class OrganizationTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "state.sqlite"
        self.backend = Replay([{"text": '{"content":"repair"}', "output_tokens": 2}])
        self.kernel = Kernel(self.path, self.backend, journal_dispatch=True)
        self.org = self.open(self.kernel)

    def open(self, kernel):
        return Organization(kernel, quota=120, executive_tokens=20,
                            read_scope=(GLOBAL, LEFT, RIGHT, EVIDENCE), write_scope=(LEFT, RIGHT, EVIDENCE))

    def test_rejects_cross_department_access_and_privilege_delegation(self):
        left = {"op": "assign", "assignment": {
            "identity": "left", "role": "manager", "supervisor": "executive", "objective": "Manage left component",
            "tokens": 10, "delegation_tokens": 30, "reads": (GLOBAL, LEFT), "grants": (LEFT,),
        }}
        self.org.apply("executive", 0, [left, worker("left-worker", "left"), worker("right-worker", output=RIGHT + "/patch")])
        self.org.observe(RIGHT + "/interface", {"secret": 1}, provenance={"path": "right.py"})
        self.org.observe(GLOBAL + "/task", "Recover the queue", provenance={"case": "queue"})
        self.assertEqual(len(self.org.context("left-worker", [GLOBAL + "/task"])), 1)
        self.assertEqual(self.org.context("left-worker", [GLOBAL + "/task"], chars=2), [])
        for action in (
            lambda: self.org.context("left-worker", [RIGHT + "/interface"]),
            lambda: self.org.context("left-worker", [GLOBAL + "/../engineering/right"]),
            lambda: self.org.submit("left-worker", RIGHT + "/patch", {"content": "bad"}, provenance={}),
            lambda: self.org.apply("left", 1, [worker("intruder", "left", reads=(RIGHT,))]),
            lambda: self.org.apply("left", 1, [worker("right-worker", "left")]),
            lambda: self.org.apply("left", 1, [worker("over-budget", "left", output=LEFT + "/another", tokens=10)]),
        ):
            with self.assertRaises(ValueError):
                action()
        self.assertEqual(self.org.inspect()[0], 1)

    def test_invalid_batches_roll_back_and_stale_revisions_are_refused(self):
        for operations in (
            [worker("first"), worker("second", output=LEFT + "/patch/nested")],
            [worker("first"), worker("first", output=LEFT + "/different")],
            [worker("first", reads=(LEFT, RIGHT), requires=("second",)),
             worker("second", output=RIGHT + "/patch", reads=(LEFT, RIGHT), requires=("first",))],
            [worker("first", tokens=101)],
        ):
            with self.assertRaises(ValueError):
                self.org.apply("executive", 0, operations)
            with self.assertRaises(ValueError):
                self.org.preview("executive", 0, operations)
            self.assertEqual(set(self.org.inspect()[1]), {"executive"})
        self.org.apply("executive", 0, [worker("first")])
        with self.assertRaisesRegex(ValueError, "Stale"):
            self.org.apply("executive", 0, [])

    def test_preview_does_not_reserve_budget_or_bind_stale_staffing(self):
        options = (
            [worker("first", tokens=100)],
            [worker("second", tokens=100, output=RIGHT + "/patch")],
        )
        for operations, expected in zip(options, ("first", "second")):
            projected = self.org.preview("executive", 0, operations)
            self.assertEqual(set(projected), {"executive", expected})
        self.assertEqual(set(self.org.inspect()[1]), {"executive"})
        self.assertEqual(self.org.events(), [])
        self.assertEqual(self.org.dispatch_accounting(), [])
        self.org.apply("executive", 0, options[0])
        with self.assertRaisesRegex(ValueError, "Stale"):
            self.org.apply("executive", 0, options[1])
        self.assertEqual(set(self.org.inspect()[1]), {"executive", "first"})

    def test_selective_dispatch_and_reservations_are_persistent(self):
        self.org.apply("executive", 0, [worker("repair", tokens=8)])
        self.kernel.add(Agent("other", "reader", "Do not consume this inference slot", priority=99))
        self.org.observe(GLOBAL + "/task", "Test", provenance={"case": "queue"})
        output = self.org.call("repair", (GLOBAL + "/task",), tokens=6, seconds=5, seed=0,
                               schema={"type": "object"})
        self.assertEqual(output, {"content": "repair"})
        self.assertEqual(self.kernel.results()["other"]["state"], "pending")
        reopened = self.open(Kernel(self.path, self.backend, journal_dispatch=True))
        self.assertEqual(reopened.available_tokens("repair"), 2)
        with self.assertRaises(ValueError):
            reopened.call("repair", (), tokens=3, seconds=5, seed=0, schema={"type": "object"})
        reopened.submit("repair", LEFT + "/patch", output, provenance={"case": "queue"})
        reopened.outcome("repair", "verified", "acceptance", evidence={"accepted": True})
        self.assertEqual(reopened.inspect()[1]["repair"].state, "completed")

    def test_interrupted_requests_keep_reservations_and_unknown_usage(self):
        class Interrupted:
            def complete_structured(self, *_):
                raise KeyboardInterrupt

        self.kernel.backend = Interrupted()
        self.org.apply("executive", 0, [worker("repair", tokens=8)])
        with self.assertRaises(KeyboardInterrupt):
            self.org.call("repair", (), tokens=6, seconds=5, seed=0, schema={"type": "object"})
        reopened = self.open(Kernel(self.path, self.backend, journal_dispatch=True))
        reservation, = reopened.dispatch_accounting()
        self.assertEqual(reservation["reserved_tokens"], 6)
        self.assertEqual(reservation["attempts"][0]["state"], "in_flight")
        self.assertIsNone(reservation["attempts"][0]["output_tokens"])
        self.assertEqual(reopened.available_tokens("repair"), 2)

    def test_exception_policy_needs_observations_and_respects_cooldown(self):
        self.org.apply("executive", 0, [worker("repair")])
        policy = ExceptionPolicy(failures=2, cooldown=2)
        self.org.outcome("repair", "recoverable", "parse", evidence={"attempt": 1})
        for attempt in (2, 3):
            self.org.outcome("repair", "behavior_failure", "out-of-order", evidence={"attempt": attempt})
            self.assertEqual(self.org.exception("repair", policy) is not None, attempt == 3)
        event = self.org.exception("repair", policy)
        self.org.record_intervention("repair", event["sequence"], {"action": "investigate"})
        with self.assertRaisesRegex(ValueError, "already"):
            self.org.record_intervention("repair", event["sequence"], {"action": "retain"})
        self.assertIsNone(self.org.exception("repair", policy))
        self.org.outcome("repair", "evidence_required", "source", evidence={"attempt": 4})
        self.assertIsNone(self.org.exception("repair", policy))
        self.org.outcome("repair", "conflict", "source", evidence={"attempt": 5})
        self.assertEqual(self.org.exception("repair", policy)["data"]["status"], "conflict")

    def test_evidence_request_checks_the_blackboard_revision_and_scope(self):
        self.org.apply("executive", 0, [worker("repair")])
        key = GLOBAL + "/task"
        old = self.org.observe(key, "Original requirement", provenance={"case": "queue"})
        current = self.org.observe(key, "Revised requirement", provenance={"case": "queue"})
        request = {"kind": "evidence", "detail": "Need a trace before choosing a repair", "address": key, "digest": current}
        with self.assertRaisesRegex(ValueError, "current"):
            self.org.request("repair", request | {"digest": old})
        with self.assertRaisesRegex(ValueError, "scope"):
            self.org.request("repair", request | {"address": RIGHT + "/trace"})
        self.org.request("repair", request)
        self.assertEqual(self.org.exception("repair")["data"]["evidence"], request)

    def test_dependency_context_uses_published_results_and_retirement_preserves_history(self):
        analyst = {"op": "assign", "assignment": {
            "identity": "analysis", "role": "analyst", "supervisor": "executive", "objective": "Investigate",
            "tokens": 20, "reads": (GLOBAL,), "grants": (EVIDENCE,), "output": EVIDENCE + "/result",
        }}
        self.org.apply("executive", 0, [worker("repair", reads=(GLOBAL, EVIDENCE), requires=("analysis",)), analyst])
        with self.assertRaises(ValueError):
            self.org.call("repair", (), tokens=1, seconds=5, seed=0, schema={"type": "object"})
        self.org.submit("analysis", EVIDENCE + "/result", {"content": "observed"}, provenance={"source": "trace"})
        self.org.outcome("analysis", "verified", "envelope", evidence={"validation": "shape"})
        self.assertEqual(self.org.call("repair", (), tokens=8, seconds=5, seed=0, schema={"type": "object"}),
                         {"content": "repair"})
        revision = self.org.inspect()[0]
        self.org.apply("executive", revision, [worker("repair", reads=(GLOBAL, EVIDENCE)),
                                               {"op": "lifecycle", "identity": "analysis", "state": "retired"}])
        self.assertEqual(self.org.context("repair", [EVIDENCE + "/result"])[0]["author"], "analysis")
        self.assertEqual(self.org.inspect()[1]["analysis"].state, "retired")
