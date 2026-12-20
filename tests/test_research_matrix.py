import unittest
from pathlib import Path

from research.expanded.run_matrix import arm_budget, arm_directory, load, validate


class MatrixAllocationTests(unittest.TestCase):
    def setUp(self):
        root = Path(__file__).resolve().parents[1]
        self.plan = load(root / "benchmarks/expanded/profiles/small-model-allocation-cpu.json")

    def test_same_token_budget_has_distinct_attempt_journals(self):
        validate(self.plan)
        full, split = self.plan["arms"]
        self.assertEqual(arm_budget(self.plan, full) | {"attempts": 2}, arm_budget(self.plan, split))
        self.assertEqual(arm_directory(full), "baseline-29-a1")
        self.assertEqual(arm_directory(split), "baseline-29-a2")
        self.assertEqual(arm_directory({"strategy": "baseline", "seed": 29, "output_tokens": 1024}),
                         "baseline-29-1024t")

    def test_duplicate_effective_allocation_is_rejected(self):
        del self.plan["arms"][0]["attempts"]
        self.plan["arms"][1]["attempts"] = self.plan["budget"]["attempts"]
        with self.assertRaisesRegex(ValueError, "unique"):
            validate(self.plan)
