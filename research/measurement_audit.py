"""Audit completion and verification without regrading historical verdicts."""

from collections import Counter
import hashlib
import json

from microforge.backend import completion_boundary


ATTEMPT_FIELDS = {
    "attempt", "id", "seed", "request_sha256", "phase", "prompt_chars", "prompt_seconds",
    "reserved_output_tokens", "reserved_tokens", "input_tokens", "output_tokens", "processed_input_tokens",
    "inference_seconds", "inference_and_decode_seconds", "finish_reason", "status", "state", "failure_stage",
    "final_reply_chars", "empty_final_reply", "response_parsed", "edit_applied", "files_changed",
    "verification_seconds", "validation_seconds",
}


def attempt_summary(event, reply=None):
    row = {key: value for key, value in event.items() if key in ATTEMPT_FIELDS}
    limit = event.get("reserved_output_tokens", event.get("reserved_tokens"))
    row["completion_boundary"] = event.get("completion_boundary") or completion_boundary(
        event.get("finish_reason"), event.get("output_tokens"), limit)
    if isinstance(reply, dict) and isinstance(reply.get("text"), str):
        row["final_reply_chars"] = len(reply["text"])
        row["empty_final_reply"] = not reply["text"].strip()
    return row


def walked_attempts(value):
    if isinstance(value, dict):
        is_attempt = ("output_tokens" in value and ("attempt" in value or "id" in value) and
                      ("status" in value or "state" in value) and
                      any(key in value for key in ("inference_seconds", "reserved_tokens", "reserved_output_tokens")))
        if is_attempt:
            yield attempt_summary(value)
            return
        for key, child in value.items():
            if key not in ("replay", "raw_replies", "trace"):
                yield from walked_attempts(child)
    elif isinstance(value, list):
        for child in value:
            yield from walked_attempts(child)


def checked_disagreements(value):
    if isinstance(value, dict):
        checks = value.get("checks")
        if isinstance(checks, dict):
            public = checks.get("public", checks.get("verify"))
            accepted = checks.get("accept", checks.get("acceptance"))
            if (public, accepted) == ("passed", "failed"):
                yield "public_pass_acceptance_fail"
            elif (public, accepted) == ("failed", "passed"):
                yield "public_fail_acceptance_pass"
        for key, child in value.items():
            if key not in ("replay", "raw_replies", "trace"):
                yield from checked_disagreements(child)
    elif isinstance(value, list):
        for child in value:
            yield from checked_disagreements(child)


def case_summary(row):
    replies = iter(row.get("replay", []))
    attempts = [attempt_summary(event, None if event.get("status") == "backend_error" else next(replies, None))
                for event in row["attempts"]]
    summary = {key: row.get(key) for key in ("id", "success", "failure", "agent_status", "acceptance", "regression",
                                            "snapshot_sha256", "total_seconds")} | {"attempts": attempts}
    if "replay" in row:
        texts = [reply["text"] for reply in row["replay"]]
        summary["returned_replies"] = len(texts)
        summary["distinct_final_replies"] = len(set(texts))
    return summary


def case_result(report):
    """Export one evaluated case, including manifests without support files."""
    case, = report["cases"]
    return {
        "case": case_summary(case),
        "budget": report["budget"],
        "summary": report["summary"],
        "manifest_sha256": report["manifest_sha256"],
        "runtime_sha256": report["runtime_sha256"],
        "support_sha256": report.get("support_sha256", {}),
        "sampling": report.get("sampling"),
    }


def check_pair(short, wide, first_short, first_wide):
    """Require the same actual request and verified continuation before attributing a loss to truncation."""
    left = short["attempts"][0] if short["attempts"] else {}
    right = wide["attempts"][0] if wide["attempts"] else {}
    paired = bool(left.get("request_sha256")) and left["request_sha256"] == right.get("request_sha256") and (
        left.get("seed") is not None and left["seed"] == right.get("seed"))
    same_snapshot = bool(short.get("snapshot_sha256")) and short["snapshot_sha256"] == wide.get("snapshot_sha256")
    left_cap, right_cap = left.get("reserved_output_tokens"), right.get("reserved_output_tokens")
    higher_cap = type(left_cap) is int and type(right_cap) is int and left_cap < right_cap
    texts = isinstance(first_short, str) and isinstance(first_wide, str)
    prefix = bool(texts and first_short and first_short != first_wide and first_wide.startswith(first_short))
    wide_verified = (wide.get("acceptance") == "passed" and wide.get("regression") == "passed"
                     and len(wide["attempts"]) == 1)
    capped = left.get("completion_boundary") == "reported_length"
    no_candidate = short.get("acceptance") is None and left.get("status") == "invalid_edit"
    return {"same_request_and_seed": paired, "same_snapshot": same_snapshot, "higher_requested_cap": higher_cap,
            "short_reply_reported_length": capped,
            "wide_first_attempt_verified": wide_verified, "short_is_strict_prefix": prefix,
            "byte_identical_final_replies": bool(texts and first_short == first_wide),
            "confirmed_loss_from_truncation": (paired and same_snapshot and higher_cap and capped and prefix
                                              and no_candidate and wide_verified)}


def historical(paths, root):
    reports = []
    for path in paths:
        data = path.read_bytes()
        result = json.loads(data)
        attempts = list(walked_attempts(result))
        cases = result.get("cases", []) if isinstance(result, dict) else []
        comparable = [row for row in cases if isinstance(row, dict) and "acceptance" in row]
        declared = result.get("evidence") if isinstance(result, dict) else None
        reports.append({"path": path.relative_to(root).as_posix(), "sha256": hashlib.sha256(data).hexdigest(),
                        "declared_evidence": declared if isinstance(declared, str) else None,
                        "visible_attempt_records": len(attempts),
                        "completion_boundaries": dict(Counter(row["completion_boundary"] for row in attempts)),
                        "paired_check_disagreements": dict(Counter(checked_disagreements(result))),
                        "length_with_no_model_output_measurement": sum(
                            row["completion_boundary"] == "reported_length" and row.get("final_reply_chars") is None
                            for row in attempts),
                        "attempts_exact_usage_unknown": sum(row.get("output_tokens") is None for row in attempts),
                        "microbench_cases_without_independent_judging": sum(row["acceptance"] is None for row in comparable),
                        "public_pass_independent_failure": sum(row.get("agent_status") == "passed" and
                                                               row["acceptance"] == "failed" for row in comparable)})
    return {"kind": "historical_metadata_audit", "new_inference_calls": 0, "reports": reports,
            "denominator": "Files may overlap, so attempt records are kept per source file."}
