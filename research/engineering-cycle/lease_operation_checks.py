"""Public checks for operation-specific exception behavior from the Lease task."""

from pathlib import Path
import runpy
from unittest.mock import patch


def expect_propagation(drain, pool, send, error, operation):
    with patch.object(pool, "retry", side_effect=AssertionError(f"Errors from {operation} must not trigger retry")):
        try:
            drain(pool, send, limit=1)
        except type(error) as raised:
            assert raised is error, f"Propagate the original error from {operation}"
        else:
            raise AssertionError(f"Propagate {type(error).__name__} from {operation}")


def lease_operation_checks():
    from leasev2 import Pool, StaleLease
    from worker import drain

    pool = Pool(["document"])
    unavailable = OSError("acknowledgement unavailable")
    with patch.object(pool, "ack", side_effect=unavailable):
        expect_propagation(drain, pool, lambda payload: None, unavailable, "acknowledgement")

    pool = Pool(["report"])
    delivery_error = StaleLease("delivery callback failed")

    def send(payload):
        raise delivery_error

    with patch.object(pool, "ack", side_effect=AssertionError("Do not acknowledge a failed delivery")):
        expect_propagation(drain, pool, send, delivery_error, "delivery")


if __name__ == "__main__":
    runpy.run_path(str(Path(__file__).with_name("contract_checks.py")), run_name="__main__")
    lease_operation_checks()
