"""Check operational traces and source-grounded architectural facts."""
import argparse
import ast
import json
import sqlite3
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory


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
