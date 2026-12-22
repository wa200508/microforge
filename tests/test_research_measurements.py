import unittest

from microforge.agent import Budget, run
from microforge.backend import Replay
from research.measurement_audit import case_result, check_pair


class CompletionMeasurementTests(unittest.TestCase):
    def test_smoke_result_without_support_is_exportable(self):
        report = {"cases": [{"id": "sample", "success": True, "attempts": []}],
                  "budget": {}, "summary": {"successes": 1},
                  "runtime_sha256": "runtime", "manifest_sha256": "manifest"}
        result = case_result(report)
        self.assertTrue(result["case"]["success"])
        self.assertEqual(result["support_sha256"], {})
        self.assertIsNone(result["sampling"])

    def test_capped_reply_can_still_produce_an_edit(self):
        files = {"value.txt": (b"old", 0o644)}
        reply = '[{"path":"value.txt","old":"old","new":"new"}]'
        result = run(files, "Update the value", Replay([{"text": reply, "finish_reason": "length"}]),
                     budget=Budget(attempts=1))
        event, = result.events
        self.assertEqual(event["completion_boundary"], "reported_length")
        self.assertTrue(event["edit_applied"])
        self.assertEqual(result.changed["value.txt"][0], b"new")

    def test_usage_at_limit_without_stop_reason_is_uncertain(self):
        files = {"value.txt": (b"old", 0o644)}
        result = run(files, "Update the value", Replay([{"text": "[", "output_tokens": 8}]),
                     budget=Budget(attempts=1, output_tokens=8))
        event, = result.events
        self.assertEqual(event["completion_boundary"], "possible_limit")
        self.assertEqual(event["failure_stage"], "invalid_response_syntax")

    def test_length_stop_does_not_explain_an_invalid_opening(self):
        files = {"value.txt": (b"old", 0o644)}
        result = run(files, "Update the value", Replay([{"text": "Here is an edit", "finish_reason": "length"}]),
                     budget=Budget(attempts=1))
        event, = result.events
        self.assertEqual(event["completion_boundary"], "reported_length")
        self.assertEqual(event["failure_stage"], "invalid_response_syntax")

    def test_only_a_verified_same_request_continuation_confirms_the_loss(self):
        short = {"snapshot_sha256": "snapshot", "acceptance": None,
                 "attempts": [{"request_sha256": "request", "seed": 3, "status": "invalid_edit",
                               "reserved_output_tokens": 8, "completion_boundary": "reported_length"}]}
        wide = {"snapshot_sha256": "snapshot", "acceptance": "passed", "regression": "passed",
                "attempts": [{"request_sha256": "request", "seed": 3, "reserved_output_tokens": 16}]}
        self.assertTrue(check_pair(short, wide, "prefix", "prefix suffix")["confirmed_loss_from_truncation"])
        for control in (wide | {"acceptance": "failed"}, wide | {"snapshot_sha256": "other"},
                        wide | {"attempts": [wide["attempts"][0] | {"request_sha256": "different"}]}):
            self.assertFalse(check_pair(short, control, "prefix", "prefix suffix")["confirmed_loss_from_truncation"])
        self.assertFalse(check_pair(short, wide, "prefix", "unrelated")["confirmed_loss_from_truncation"])
