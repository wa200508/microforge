"""Check the observable consequences of two source claims on the public Lendline fixture."""

from pathlib import Path
# Keep historical direct-file entry points working alongside python -m.
if not __package__:
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))


import hashlib
import io
import json
import sqlite3
import sys
from contextlib import closing, redirect_stdout
from time import monotonic
from unittest.mock import patch

from microforge.bench import digest
from microforge.workspace import snapshot, staged

from research.expanded.swarm_lendline import MANIFEST, ROOT, read


PREDICTIONS = {
    "stock": {"holder": "ari-req", "projection": True, "summary": True},
    "newest_first": {"holder": "bo-req", "projection": True, "summary": True},
    "no_queue_view": {"holder": "ari-req", "projection": True, "summary": True},
    "no_write": {"holder": "ari-req", "projection": False, "summary": True},
    "no_show": {"holder": "ari-req", "projection": True, "summary": False},
}


def experiment():
    started = monotonic()
    case, = read(MANIFEST)["cases"]
    files = snapshot(ROOT / case["repo"])
    results = {}
    with staged(files) as root:
        sys.path.insert(0, str(root))
        try:
            from lendline import cli, output, policy, report
        finally:
            sys.path.pop(0)

        for label, target, attribute, replacement in (
            ("stock", policy, "queue_order", policy.queue_order),
            ("newest_first", policy, "queue_order", lambda row, at: (-row["entered"], row["id"])),
            ("no_queue_view", report, "queue_view", None),
            ("no_write", output, "write", lambda document, path: None),
            ("no_show", cli, "show", lambda value, destination: None),
        ):
            db = root / (label + ".sqlite")
            projection = root / (label + ".json")
            stdout = io.StringIO()
            with patch.object(target, attribute, replacement), redirect_stdout(stdout):
                status = cli.main(["--db", str(db), "apply", str(root / "example.jsonl"),
                                   "--projection", str(projection)])
            if status:
                raise ValueError(f"{label} exited with status {status}")
            with closing(sqlite3.connect(db)) as conn:
                holders = conn.execute("SELECT request_id FROM holds ORDER BY request_id").fetchall()
            actual = {"holder": holders[0][0] if len(holders) == 1 else None,
                      "projection": projection.is_file(), "summary": bool(stdout.getvalue())}
            if actual != PREDICTIONS[label]:
                raise ValueError(f"{label} differed from the prediction: {actual}")
            results[label] = actual

    return {
        "evidence": "authored_controlled_interventions",
        "snapshot_sha256": digest(files),
        "probe_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "new_inference_calls": 0,
        "predictions": PREDICTIONS,
        "observations": results,
        "seconds": monotonic() - started,
    }


if __name__ == "__main__":
    print(json.dumps(experiment(), indent=2))
