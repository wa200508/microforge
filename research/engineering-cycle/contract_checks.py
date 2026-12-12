"""Public contract checks for a repair run, beyond the one-path smoke checks."""
import csv
import io
import json
import re
import runpy
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch


def port_buckets():
    from buckets import bucketize

    try:
        bucketize([], True)
    except ValueError:
        return
    raise AssertionError("Python bool is not a valid integer span")


def earth_models():
    diagnosis = json.loads(Path("diagnosis.json").read_bytes())
    assert re.fullmatch("[A-Z]{3,6}", diagnosis.get("coordinate_system", "")), "Use a frame acronym"
    assert diagnosis.get("inputs") == ["geodetic_latitude_deg", "longitude_deg"], "inputs must be a list"
    assert diagnosis.get("units") == "m", "Use the SI symbol for metres"
    assert diagnosis.get("distance") in {"chord", "surface"}
    assert set(diagnosis["streams"]) == {"survey", "other"}


def access_policy():
    import policy
    from exports import export_csv
    from filters import browse

    actor = {"workspace": "elsewhere", "id": "person"}
    rows = [{"key": "visible-through-provider", "title": "example", "workspace": "local", "owner": "other"}]
    with patch.object(policy, "can_view", return_value=True):
        assert browse(rows, actor) == [rows[0]["key"]], "browse must look up policy.can_view at runtime"
        assert list(csv.reader(io.StringIO(export_csv(rows, actor))))[1:] == [
            [rows[0]["key"], rows[0]["title"]]
        ], "export_csv must look up policy.can_view at runtime"


def lease_api():
    from leasev2 import Pool
    from worker import drain

    def send(payload):
        if payload == "broken":
            raise OSError("send failed")

    assert drain(Pool(["ok", "broken", "expires"], stale_at_ack=(2,)), send, limit=2) == {
        "sent": 1, "retried": 1, "stale": 1
    }, "Distinguish retry and lease loss from successful acknowledgement"


def sqlite_store():
    script = """
    const {open} = require('./counters.cjs');
    const assert = require('node:assert/strict');
    const store = open(':memory:');
    try {
      assert.throws(() => store.apply([{key:'example', delta:9}, {key:'no', delta:0.5}]), TypeError);
      assert.equal(store.get('example'), 0, 'failed batch must roll back its first update');
    } finally { store.close(); }
    """
    subprocess.run(["node", "-e", script], check=True)


def partial_refunds():
    scope = runpy.run_path("smoke.py")
    shop, dispatch = scope["shop"], scope["dispatch"]
    same = {"action": "refund", "id": "10", "key": "refund", "cents": 75}
    assert dispatch(shop, same) == {"refunded": 75}, "repeat the existing refund"
    assert shop.ledger.balance("10") == 425, "retry must not change the balance"


def checkpoint_upgrade():
    import checkpoint

    with TemporaryDirectory() as temp:
        file = Path(temp) / "state.json"
        prior = '{"version":2,"jobs":{"a":"pending","b":"done"}}'
        file.write_text(prior, encoding="utf-8")
        with patch("os.replace", side_effect=OSError("replace failed")):
            try:
                checkpoint.mark(file, "a")
            except OSError:
                pass
            else:
                raise AssertionError("Write the change by atomically replacing the destination")
        assert file.read_text(encoding="utf-8") == prior, "a failed write changes no bytes"
        assert list(Path(temp).iterdir()) == [file], "clean up the staging file after a failed write"


CONTRACTS = {
    "port-buckets": port_buckets, "earth-models": earth_models, "access-policy": access_policy,
    "lease-api": lease_api, "sqlite-store": sqlite_store, "partial-refunds": partial_refunds,
    "checkpoint-upgrade": checkpoint_upgrade,
}
if __name__ == "__main__":
    case = sys.argv[1]
    first_checks = runpy.run_path(str(Path(__file__).with_name("public_checks.py")))["CHECKS"]
    if case in first_checks:
        first_checks[case]()
    CONTRACTS[case]()
