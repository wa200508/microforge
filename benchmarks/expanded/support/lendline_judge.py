"""Check operational traces and source-grounded architectural facts."""
import argparse
import hashlib
import ast
import json
import sqlite3
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

FIXTURES = {
    'BRIEF.md': 'a6977cbeaeaa3b65665f7526482d93614def64da1ed5bc250202386cb5660227',
    'advance.jsonl': '3d699d244b82662b9a156d4d62077a9cc1709ae971e72deff788a3775edb69e2',
    'bad.jsonl': 'cf7043fc95107f199581b0dd3a7d822de08ecf22e77bf4fe11d382a9f31454d6',
    'example.jsonl': '5c95096dfb8c39e7f8cb9ae790cd45e6087425d41f637a1772859c7e89edfa38',
    'lendline/__init__.py': '90bb5c33b83705a800e63207a676c40979eb9595cdbe4fd86134db17395752a8',
    'lendline/allocation.py': '36aafdbe27c1d25aa03d002113db97e44fb3c9b4ea1adddacad75337f1192872',
    'lendline/audit.py': '7bd0ec4077a013c3d008958dde5849370d2c3e0079f079d308ff829444ec86aa',
    'lendline/catalog.py': '3161df38a75fe603f5c8da417444ffc51d7d0368ff4883f7cc448408d90d265e',
    'lendline/circulation.py': '1d213bfa567378e86f4ed6ac9237311b370b8ccadb7bf8a44a0d1da03931e5ca',
    'lendline/cli.py': '5ec4aa6a6cefff092e44c6961c840936cd5070ed29a85ef5aed7d8345380eec9',
    'lendline/delivery.py': 'b020dae3b35ccd7c6810fdec61b81bfb2109c8c3e3917f3a7e87e52b8621ba20',
    'lendline/history.py': '8e3a4f0f4e94c497461d151e3e24defc47eecd94d42ff97e8b5c531c1756fcc1',
    'lendline/ingest.py': '816672d2c75d81f94caa84215eab184ce36f2d87a7f3c21314964c2a774f3d9a',
    'lendline/output.py': '4dbd612d7c373b44c3af6bd3fbb36a814f195f8269023b53bf53d2a662b46617',
    'lendline/policy.py': '7e512ead42df533bd1394e40cb934cb586e206ace649883a556b64c640192ea4',
    'lendline/report.py': '424cb7cba3007927d7c3153c1ba9027740c81e0da3bd51b9ddef21923f170e42',
    'lendline/schema.py': '977dc2eaf4f2045b1eeab8f1a125ab9c03a3b124a3c9ae331392d9a170ff8f5f',
    'lendline/state.py': '3184330b78a4b0661c28d6401b0794f28dc89a52232483fb9393eba624680989',
    'lendline/types.py': 'a20054f53046452bcbe30603ce9ba44f8d39affd920966af3b549b18fab8e354',
    'lendline/workflow.py': '0b2b2888f2c8cee7cae639f1b23f0b49a3cea5bda0ca29249f037e1565b61217',
    'smoke.py': '35bc28c19d3f9192dcfff7c6e0a6b587c1c11653690b7ce30ea6f89a6755bb54',
}



SOURCES = {
    "entry": ("lendline/cli.py:main",),
    "normalization": ("lendline/types.py:document",),
    "intake": ("lendline/ingest.py:read_events",),
    "fingerprint": ("lendline/ingest.py:fingerprint",),
    "batch_boundary": ("lendline/workflow.py:apply_batch",),
    "write_lock": ("lendline/schema.py:transaction",),
    "dispatch": ("lendline/workflow.py:handle",),
    "availability": ("lendline/state.py:available",),
    "ordering": ("lendline/policy.py:queue_order",),
    "expiry": ("lendline/allocation.py:discard_expired",),
    "event_extension": ("lendline/workflow.py:OPERATIONS",),
    "durable_notices": ("lendline/state.py:notices",),
    "notice_handoff": ("lendline/delivery.py:pending", "lendline/cli.py:handoff"),
    "projection_write": ("lendline/output.py:put", "lendline/output.py:write"),
}


def call(db, *args, exit_code=0):
    result = subprocess.run(
        [sys.executable, "-m", "lendline.cli", "--db", str(db), *map(str, args)],
        capture_output=True, text=True, timeout=8,
    )
    assert result.returncode == exit_code, f"{args}: {result.returncode}: {result.stderr}"
    return json.loads(result.stdout) if exit_code == 0 else None


def trace(root):
    db = root / "desk.db"
    initial = call(db, "apply", "example.jsonl")
    assert initial["applied"] == 6
    before = call(db, "view")
    repeated = call(db, "apply", "example.jsonl")
    call(db, "apply", "advance.jsonl")
    call(db, "apply", "bad.jsonl", exit_code=2)
    after = call(db, "view")
    call(db, "member", "cy", exit_code=2)
    with sqlite3.connect(db) as store:
        stages = dict(store.execute("SELECT id, stage FROM requests"))
        exists = store.execute("SELECT 1 FROM members WHERE id = 'cy'").fetchone() is not None
    assert call(db, "audit") == {"ok": True, "violations": []}
    return {
        "initial_holder": before["pending_notices"][0]["subject"],
        "new_holder": after["pending_notices"][-1]["subject"],
        "expired_stage": stages["ari-req"],
        "dup_count": repeated["duplicates"],
        "pending_topics": [row["topic"] for row in after["pending_notices"]],
        "bad_batch_status": 2,
        "receipts_after_error": after["receipts"],
        "failed_member_present": exists,
    }


def prove_boundaries(root):
    db = root / "boundaries.db"
    call(db, "apply", "example.jsonl", "--projection", root / "missing" / "snapshot.json", exit_code=2)
    assert call(db, "view")["receipts"] == 6
    altered = root / "altered.jsonl"
    event = json.loads(Path("example.jsonl").read_text(encoding="utf-8").splitlines()[0])
    event["at"] = "2026-03-10T09:00:00+01:00"
    altered.write_text(json.dumps(event), encoding="utf-8")
    assert call(db, "apply", altered)["duplicates"] == 1
    event["data"]["display"] = "Unexpected change"
    altered.write_text(json.dumps(event), encoding="utf-8")
    call(db, "apply", altered, exit_code=2)
    replacement = root / "expiry.jsonl"
    replacement.write_text(
        '{"id":"go","at":"2026-03-14T14:30:00Z","kind":"borrow",'
        '"data":{"loan":"borrow-new","member":"bo","copy":"hand-drill"}}', encoding="utf-8"
    )
    call(db, "apply", replacement)
    state = call(db, "view")
    assert state["open_loans"][0]["member"] == "bo"
    assert [row["topic"] for row in state["pending_notices"]] == ["held", "released", "borrowed"]
    return {
        "same_event": "skipped", "changed_event": "rejected", "failed_batch": "rolled-back",
        "failed_projection": "committed", "lease_expiry": "before-action",
    }


def source_defined(reference):
    path, name = reference.split(":")
    module = ast.parse(Path(path).read_bytes())
    for node in module.body:
        if getattr(node, "name", None) == name:
            return True
        if isinstance(node, ast.Assign) and any(isinstance(n, ast.Name) and n.id == name for n in node.targets):
            return True
    return False


def validate(mode):
    for name, sha256 in FIXTURES.items():
        assert hashlib.sha256(Path(name).read_bytes()).hexdigest() == sha256, f"Fixture changed: {name}"
    with TemporaryDirectory() as temp:
        root = Path(temp)
        observed = trace(root)
        boundaries = prove_boundaries(root)
    if mode == "regression":
        assert observed == {
            "initial_holder": "ari-req", "new_holder": "bo-req", "expired_stage": "closed", "dup_count": 6,
            "pending_topics": ["held", "released", "held"], "bad_batch_status": 2,
            "receipts_after_error": 7, "failed_member_present": False,
        }
        return
    result = json.loads(Path("architecture.json").read_bytes())
    assert result["purpose"] == {"domain": "tool-lending", "runtime_boundary": "offline-cli",
                                 "durable_store": "sqlite"}, "incorrect purpose"
    assert result["trace"] == observed, "trace differs from executable scenario"
    assert result["boundaries"] == boundaries, "incorrect state boundary"
    for role, references in SOURCES.items():
        reference = result["sources"].get(role)
        assert reference in references and source_defined(reference), f"unsupported source for {role}"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("accept", "regression"))
    validate(parser.parse_args().mode)
