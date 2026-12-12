import unittest
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from lendline.ingest import read_events
from lendline.schema import connect
from lendline.types import document
from lendline.workflow import apply_batch


class CheckoutAtExpiry(unittest.TestCase):
    def test_another_member_can_borrow_at_exact_expiration(self):
        with TemporaryDirectory() as temp, closing(connect(Path(temp) / "desk.db")) as db:
            apply_batch(db, read_events(Path("example.jsonl")))
            checkout = document({
                "id": "at-expiry", "at": "2026-03-14T14:30:00Z", "kind": "borrow",
                "data": {"loan": "loan-bo", "member": "bo", "copy": "hand-drill"},
            })
            outcome = apply_batch(db, [checkout])
            self.assertEqual(outcome.applied, 1)
            self.assertEqual(db.execute("SELECT member_id FROM loans WHERE id='loan-bo'").fetchone()[0], "bo")


if __name__ == "__main__":
    unittest.main()
