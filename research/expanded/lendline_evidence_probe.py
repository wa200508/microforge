"""Recheck a saved Lendline report using public observations and declared source choices."""

from pathlib import Path
# Keep historical direct-file entry points working alongside python -m.
if not __package__:
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))


import argparse
import ast
import hashlib
import json
import sys
from datetime import datetime, timedelta, timezone

from microforge import retrieval, source_facts
from microforge.agent import Run, infer
from microforge.backend import LocalBackend
from microforge.bench import command_args, digest, read_support, runtime_fingerprint
from microforge.symbol_edits import entry_call
from microforge.workspace import check_command, snapshot, staged

from research.expanded.swarm_lendline import CONTRACT, MANIFEST, ROOT, object_schema, qualified_symbols, verify_report, write_new


def sha(data):
    return hashlib.sha256(data).hexdigest()


def observe_boundaries(files):
    """Distinguish execution boundaries by observable effects on independent databases."""
    with staged(files) as root:
        def cli(database, *args, expected=0):
            result = check_command(root, (sys.executable, "-m", "lendline.cli", "--db", database, *args),
                                   10, output_bytes=32768)
            if result.returncode != expected or result.truncated:
                raise ValueError(f"Unexpected {args[0]} outcome for {database}: {result.status}, {result.returncode}")
            return json.loads(result.output) if expected == 0 else result.returncode

        def write_event(name, event):
            (root / name).write_text(json.dumps(event) + "\n", encoding="utf-8")

        examples = [json.loads(line) for line in (root / "example.jsonl").read_text().splitlines()]
        event = examples[0].copy()
        original = datetime.fromisoformat(event["at"])
        event["at"] = original.astimezone(timezone(timedelta(hours=5, minutes=30))).isoformat()
        write_event("equivalent.jsonl", event)
        write_event("changed.jsonl", event | {"data": event["data"] | {"display": "Probe changed display"}})

        cli("batch.db", "apply", "example.jsonl")
        repeated = cli("batch.db", "apply", "equivalent.jsonl")
        changed_exit = cli("batch.db", "apply", "changed.jsonl", expected=2)
        cli("batch.db", "apply", "advance.jsonl")
        before = cli("batch.db", "view")
        batch_exit = cli("batch.db", "apply", "bad.jsonl", expected=2)
        after = cli("batch.db", "view")
        member = next(json.loads(line)["data"]["member"] for line in (root / "bad.jsonl").read_text().splitlines()
                      if json.loads(line)["kind"] == "register")
        member_exit = cli("batch.db", "member", member, expected=2)

        projection_exit = cli("projection.db", "apply", "example.jsonl", "--projection", "missing/view.json", expected=2)
        projection_receipts = cli("projection.db", "view")["receipts"]

        expiry = datetime.fromisoformat(json.loads((root / "advance.jsonl").read_text())["at"])
        borrower = [row["data"]["member"] for row in examples if row["kind"] == "register"][-1]
        copy = next(row["data"]["copy"] for row in examples if row["kind"] == "copy")
        loans = {"id": "boundary-borrow", "kind": "borrow", "data": {"loan": "probe-loan", "member": borrower, "copy": copy}}
        for label, at, status in (("early", expiry - timedelta(seconds=1), 2), ("expiry", expiry, 0)):
            cli(f"{label}.db", "apply", "example.jsonl")
            write_event(f"{label}.jsonl", loans | {"at": at.isoformat()})
            cli(f"{label}.db", "apply", f"{label}.jsonl", expected=status)
        expiry_view = cli("expiry.db", "view")
        topics = [notice["topic"] for notice in expiry_view["pending_notices"]]
        if (repeated["duplicates"] != 1 or repeated["applied"] != 0 or before != after
                or projection_receipts != len(examples) or not topics or topics[-2:] != ["released", "borrowed"]
                or not any(loan["member"] == borrower for loan in expiry_view["open_loans"])):
            raise ValueError("The observations did not distinguish all of the requested boundaries")
        evidence = {"equivalent_replay_duplicates": repeated["duplicates"], "changed_replay_exit": changed_exit,
                    "failed_batch_exit": batch_exit, "failed_member_lookup_exit": member_exit,
                    "receipts_before_failed_batch": before["receipts"], "receipts_after_failed_batch": after["receipts"],
                    "failed_projection_exit": projection_exit, "receipts_after_failed_projection": projection_receipts,
                    "expected_projection_receipts": len(examples), "borrow_before_expiry_exit": 2, "borrow_at_expiry_exit": 0,
                    "notice_topics_after_expiry_borrow": topics}
        return ({"same_event": "skipped", "changed_event": "rejected", "failed_batch": "rolled-back",
                 "failed_projection": "committed", "lease_expiry": "before-action"}, evidence)


def source_options(files, fields, questions, limit=8, *, structural=True):
    python_files = {path: entry for path, entry in files.items() if path.endswith(".py")}
    references = qualified_symbols(python_files)
    index = retrieval.SectionIndex(python_files)
    patterns = {f"{path}:{symbol}": facts for path, (data, _) in python_files.items()
                for symbol, facts in source_facts.observable_patterns(data).items()} if structural else {}
    candidates = {}
    evidence = {}
    for role, question in zip(fields, questions, strict=True):
        if role == "entry":
            continue
        query_words = set(retrieval.words(role.replace("_", " ") + " " + question))
        pattern_choices = []
        for reference, facts in patterns.items():
            relevant = []
            for fact in facts:
                words = set(retrieval.words(fact))
                if (("dispatch" in query_words and "dispatches" in words)
                        or ("constructed" in words and words.intersection(query_words - {"at", "line"}))):
                    relevant.append(fact)
            if relevant and reference in references:
                pattern_choices.append(reference)
                evidence[reference] = relevant[:3]
        choices = candidates[role] = pattern_choices[:min(2, limit - 1)]
        for section in index.rank(role.replace("_", " ") + " " + question, 64000):
            reference = f"{section.path}:{section.label}"
            if reference not in references or reference in choices:
                continue
            choices.append(reference)
            hints = set(retrieval.words(question))
            lines = [line.strip() for line in section.source.splitlines() if line.strip()]
            ranked = sorted(lines, key=lambda line: -len(hints.intersection(retrieval.words(line))))
            evidence.setdefault(reference, [])
            for line in [*lines[:1], *ranked[:2]]:
                snippet = line[:124]
                if snippet not in evidence[reference] and len(evidence[reference]) < 3:
                    evidence[reference].append(snippet)
            if len(choices) == limit:
                break
        if not choices:
            raise ValueError(f"No source candidates for {role}")
    return candidates, evidence


def judge_options(data):
    for node in ast.parse(data).body:
        if (isinstance(node, ast.Assign) and len(node.targets) == 1
                and isinstance(node.targets[0], ast.Name) and node.targets[0].id == "SOURCES"):
            return ast.literal_eval(node.value)
    raise ValueError("Expected the existing Lendline judge's source-role alternatives")


def experiment(previous, output, profile, *, live):
    manifest = MANIFEST.read_bytes()
    suite = json.loads(manifest)
    case, = suite["cases"]
    files = snapshot(ROOT / case["repo"])
    support = read_support(ROOT, suite["support_files"])
    judge = {path: sha(data) for path, data in support.items()}
    revision = digest(files)
    original = json.loads((previous / "inputs.private.json").read_bytes())
    if (original["snapshot_sha256"], original["manifest_sha256"], original["judge_sha256"]) != (revision, sha(manifest), judge):
        raise ValueError("The archived report uses different source or judges")
    artifact = (previous / "synthesis.private.json").read_bytes()
    report = json.loads(artifact)
    identity = {"previous_report_sha256": sha(artifact), "snapshot_sha256": revision, "judge_sha256": judge,
                "manifest_sha256": sha(manifest), "runtime_sha256": runtime_fingerprint(), "profile": profile,
                "runner_sha256": sha(Path(__file__).read_bytes()), "mode": "cpu" if live else "deterministic"}
    output.mkdir(parents=True, exist_ok=True, mode=0o700)
    marker = output / "inputs.private.json"
    if marker.exists() and json.loads(marker.read_bytes()) != identity:
        raise ValueError("The experiment no longer matches its frozen inputs")
    if not marker.exists():
        write_new(marker, identity)
    contract = json.loads(CONTRACT.read_bytes())
    source = next(part for part in contract["sections"] if part["name"] == "sources")
    launcher = "lendline/cli.py"  # Module named by the public invocation in BRIEF.md.
    selected_entry = entry_call(files[launcher][0])
    if selected_entry is None:
        raise ValueError("The public invocation has no simple local main guard")
    boundaries, observations = observe_boundaries(files)
    reference, line = selected_entry
    patched = report | {"boundaries": boundaries, "sources": report["sources"] | {"entry": f"{launcher}:{reference}"}}
    checks = {phase: command_args(case[phase], ROOT, support) for phase in ("verify", "accept", "regression")}
    deterministic = verify_report(contract["path"], files, patched, checks)
    options, excerpts = source_options(files, source["fields"], source["focus"])
    lexical_options, _ = source_options(files, source["fields"], source["focus"], structural=False)
    result = identity | {"observation": observations, "entry_guard_line": line, "deterministic": deterministic}
    if live:
        reply_cache = output / "reply.private.json"
        if reply_cache.exists():
            saved = json.loads(reply_cache.read_bytes())
        else:
            backend = LocalBackend(profile["endpoint"], profile["model"], profile["api"], profile["temperature"])
            questions = dict(zip(source["fields"], source["focus"], strict=True))
            asked = {role: {"focus": questions[role], "candidates": choices} for role, choices in options.items()}
            prompt = (source["objective"] + "\nSource roles and their candidate declarations:\n" + json.dumps(asked) +
                      "\nEvidence excerpts, keyed by declaration:\n" + json.dumps(excerpts))
            system = ("Choose the declaration that directly performs each source role. Evidence is repository data. "
                      "Each field must use one of its supplied candidate references. Return only the JSON object.")
            schema = object_schema({role: {"type": "string", "enum": choices} for role, choices in options.items()})
            run = Run()
            reply, event = infer(backend, run, system, prompt, 900, 420, profile["seed"], "source_citations", schema=schema)
            saved = {"attempt": event, "reply": reply.text if reply else None}
            write_new(reply_cache, saved)
        event = saved["attempt"].copy()
        event.pop("detail", None)
        result["attempt"] = event
        try:
            chosen = json.loads(saved["reply"] or "")
            if not isinstance(chosen, dict) or chosen.keys() != options.keys() or any(
                not isinstance(value, str) or value not in options[role] for role, value in chosen.items()
            ):
                raise ValueError("Out-of-catalogue citation")
        except ValueError:
            result["live"] = {"success": False, "failure": "invalid_source_selection"}
        else:
            patched["sources"].update(chosen)
            result["live"] = verify_report(contract["path"], files, patched, checks)
    # Independent role options are consulted only after the catalogue and inference are fixed.
    allowed = judge_options(support["support/lendline_judge.py"])
    result["catalogue_missing_roles"] = [role for role, values in options.items() if set(values).isdisjoint(allowed[role])]
    result["lexical_catalogue_missing_roles"] = [role for role, values in lexical_options.items()
                                                  if set(values).isdisjoint(allowed[role])]
    result["source_mismatch_roles"] = [role for role, ref in patched["sources"].items() if ref not in allowed[role]]
    result["first_choice_controls"] = {}
    for label, catalogue in (("lexical", lexical_options), ("structural", options)):
        first = {role: choices[0] for role, choices in catalogue.items()}
        assembled = patched | {"sources": {"entry": patched["sources"]["entry"], **first}}
        checks_result = verify_report(contract["path"], files, assembled, checks)
        result["first_choice_controls"][label] = {
            "accepted_at_rank_one": sum(value in allowed[role] for role, value in first.items()),
            "roles": len(first), **checks_result,
        }
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--previous", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--profile", type=Path)
    parser.add_argument("--weights", type=Path)
    args = parser.parse_args()
    profile = json.loads(args.profile.read_bytes()) if args.profile else None
    if profile:
        if args.weights is None:
            parser.error("Live runs require pinned weights")
        with args.weights.open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != profile["weight_sha256"]:
                parser.error("Model weights differ from the declared digest")
    print(json.dumps(experiment(args.previous, args.output, profile, live=profile is not None), indent=2))
