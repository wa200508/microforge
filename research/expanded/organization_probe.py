"""Compare staffing and supervision on an existing, independently judged repair."""

from pathlib import Path
# Keep historical direct-file entry points working alongside python -m.
if not __package__:
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))


import argparse
import hashlib
import json
from time import monotonic

from microforge.backend import LocalBackend, Replay
from microforge.bench import command_args, digest, read_support, runtime_fingerprint, total_known
from microforge.kernel import Kernel
from microforge.organization import ExceptionPolicy, Organization
from microforge.workspace import parse_edits, snapshot, verify

from research.expanded.semantic_edit_probe import Catalogue
from research.expanded.swarm_lendline import write_new


ROOT = Path(__file__).resolve().parents[2] / "benchmarks" / "engineering"
BASE = "/blackboard"
GLOBAL = BASE + "/global"
ENGINEERING = BASE + "/engineering/queue"
RESEARCH = BASE + "/research/queue"
REQ = GLOBAL + "/requirements"
SOURCE = ENGINEERING + "/source"
FEEDBACK = ENGINEERING + "/feedback"
PUBLIC_CHECK = ENGINEERING + "/public-check"
PATCH = ENGINEERING + "/patch"
FINDING = RESEARCH + "/finding"
QUOTA = 1280
EXECUTIVE = 256
WORKER = 192
INVESTIGATOR = 160
REVIEW = 128
SEED = 29
ARMS = ("single", "executive", "fixed-supervision", "exception-only")
DIAGNOSIS_ARMS = ("single", "descriptive-team", "causal-team")
REPAIR_OBJECTIVE = "Repair the delayed job queue using the task and verifier evidence"
DESCRIPTION_OBJECTIVE = "Identify what the queue's heap and scheduled mapping represent"
CAUSAL_OBJECTIVE = "Explain the first failing public assertion by tracing the decision that produced the result"


def schema(fields):
    return {"type": "object", "properties": fields, "required": list(fields), "additionalProperties": False}


TEXT = {"type": "string"}
PATCH_SCHEMA = schema({"old": TEXT, "new": TEXT})
LINE = {"type": "string", "pattern": r"^[^\r\n]+$"}
LINE_SCHEMA = schema({"old": LINE, "new": LINE})
FINDING_SCHEMA = schema({"content": TEXT})
DECISION_SCHEMA = schema({"action": {"type": "string", "enum": ["retain", "investigate"]}, "objective": TEXT})
PLAN_SCHEMA = schema({"assignments": {"type": "array", "minItems": 1, "maxItems": 3, "items": schema({
    "identity": {"type": "string", "enum": ["repair", "analysis", "lead"]},
    "role": {"type": "string", "enum": ["engineer", "analyst", "manager"]},
    "objective": TEXT,
    "supervisor": {"type": "string", "enum": ["executive", "lead"]},
    "requires": {"type": "array", "maxItems": 1, "items": {"type": "string", "enum": ["analysis"]}},
})}})
SLOT_PROPERTIES = PLAN_SCHEMA["properties"]["assignments"]["items"]["properties"]
COMPACT_PLAN = schema({"assignments": {"type": "array", "minItems": 1, "maxItems": 3, "items": schema({
    name: SLOT_PROPERTIES[name] for name in ("identity", "supervisor", "requires")
})}})


def assign(identity, role, objective, supervisor="executive", requires=(), *, worker_tokens=WORKER):
    if role == "engineer":
        scopes, grants, tokens, output, delegable = (GLOBAL, ENGINEERING, RESEARCH), (PATCH,), worker_tokens * 3, PATCH, 0
    elif role == "analyst":
        scopes, grants, tokens, output, delegable = (GLOBAL, ENGINEERING), (FINDING,), INVESTIGATOR, FINDING, 0
    else:
        scopes, grants, tokens, output, delegable = (GLOBAL, ENGINEERING, RESEARCH), (PATCH, FINDING), REVIEW, None, worker_tokens * 3 + INVESTIGATOR
    return {"op": "assign", "assignment": dict(identity=identity, role=role, supervisor=supervisor, objective=objective,
                                                tokens=tokens, reads=scopes, grants=grants, requires=requires,
                                                output=output, delegation_tokens=delegable)}


def install(org, actor, operations):
    return org.apply(actor, org.inspect()[0], operations)


def proposed_staff(output, *, compact=False, worker_tokens=WORKER):
    if not isinstance(output, dict) or output.keys() != {"assignments"} or not isinstance(output["assignments"], list):
        raise ValueError("Missing the executable staffing plan")
    roles = {"repair": "engineer", "analysis": "analyst", "lead": "manager"}
    objectives = {"repair": REPAIR_OBJECTIVE,
                  "analysis": DESCRIPTION_OBJECTIVE,
                  "lead": "Reassess the repair only after an escalated failure"}
    entries = output["assignments"]
    identities = [entry.get("identity") for entry in entries if isinstance(entry, dict)]
    if len(identities) != len(entries) or identities.count("repair") != 1 or len(set(identities)) != len(entries):
        raise ValueError("The plan needs exactly one repair owner and unique assignments")
    commands = []
    for entry in entries:
        if compact:
            if entry.keys() != {"identity", "supervisor", "requires"} or entry["identity"] not in roles:
                raise ValueError("Unsupported compact staffing slot")
            entry = entry | {"role": roles[entry["identity"]], "objective": objectives[entry["identity"]]}
        if entry.get("role") != roles.get(entry.get("identity")) or entry.keys() != {
            "identity", "role", "objective", "supervisor", "requires"
        }:
            raise ValueError("Unsupported staffing slot")
        commands.append(assign(**entry, worker_tokens=worker_tokens))
    return commands


def staffing_options(org, revision, worker_tokens):
    candidates = {
        "repair": (False, False),
        "investigate": (True, False),
        "delegate": (False, True),
        "delegate_and_investigate": (True, True),
    }
    choices, descriptions = {}, {}
    for name, (analyst, manager) in candidates.items():
        supervisor = "lead" if manager else "executive"
        entries = [dict(identity="repair", supervisor=supervisor, requires=["analysis"] if analyst else [])]
        if manager:
            entries.append(dict(identity="lead", supervisor="executive", requires=[]))
        if analyst:
            entries.append(dict(identity="analysis", supervisor=supervisor, requires=[]))
        operations = proposed_staff({"assignments": entries}, compact=True, worker_tokens=worker_tokens)
        try:
            org.preview("executive", revision, operations)
        except ValueError:
            continue
        choices[name] = operations
        descriptions[name] = entries
    return choices, descriptions


def select_staffing(org, worker_tokens, seed):
    revision, _ = org.inspect()
    choices, descriptions = staffing_options(org, revision, worker_tokens)
    if not choices:
        raise ValueError("No staffing option fits the current organization")
    reply = org.call("executive", (REQ, SOURCE, FEEDBACK), tokens=EXECUTIVE, seconds=140, seed=seed,
                     schema=schema({"plan": {"type": "string", "enum": list(choices)}}),
                     extra={"plans": descriptions,
                            "decision": "Choose the least costly plan that supplies the roles needed for this task."})
    if (not isinstance(reply, dict) or reply.keys() != {"plan"}
            or not isinstance(reply["plan"], str) or reply["plan"] not in choices):
        raise ValueError("Missing a valid staffing option")
    selected = reply["plan"]
    org.apply("executive", revision, choices[selected])
    return selected


def review(org, actor, extra, seed):
    return org.call(actor, (REQ, FEEDBACK), tokens=REVIEW, seconds=95, seed=seed + 1,
                    schema=DECISION_SCHEMA, extra={"decision": "retain or commission one investigation", **extra})


def intervene(org, issue, reason, seed):
    _, plan = org.inspect()
    coordinator = plan["repair"].supervisor
    if org.available_tokens(coordinator) < REVIEW:
        org.record_intervention("repair", issue, {"action": "retain", "reason": "supervisor_budget"})
        return
    decision = review(org, coordinator, {"reason": reason, "issue": issue}, seed)
    org.record_intervention("repair", issue, decision or {"action": "invalid"})
    if (isinstance(decision, dict) and decision.get("action") == "investigate" and "analysis" not in plan
            and isinstance(decision.get("objective"), str) and decision["objective"].strip()):
        changed = {**vars(plan["repair"]), "requires": ("analysis",)}
        install(org, coordinator, [assign("analysis", "analyst", decision["objective"], coordinator),
                                   {"op": "assign", "assignment": changed}])
        investigate(org, "analysis", seed)


def edit_request(line_contract, catalogue, target_format):
    if catalogue is not None:
        targets = catalogue.text
        instruction = ("Replace one expression. Targets list [ID, path, line, expression]. "
                       "Return its ID and a Python replacement expression.")
        if target_format == "text":
            targets = "\n".join(f"{identity} {entry.path}:{entry.first} {entry.expression}"
                                for identity, entry in catalogue.targets.items())
            instruction = ("Replace one expression. Each target shows its ID, source location, and current expression. "
                           "Return the target ID and one standalone Python replacement expression.")
        return catalogue.schema(), {"targets": targets, "format": instruction}
    wire = ("Replace a short exact expression within one physical line. Return just its old and new text."
            if line_contract else "Provide a unique exact old source fragment and its replacement new.")
    return LINE_SCHEMA if line_contract else PATCH_SCHEMA, {"file": "jobs.py", "format": wire}


def repair_edits(files, reply, line_contract, catalogue):
    if catalogue is not None:
        return catalogue.apply(files, reply)
    if not isinstance(reply, dict) or reply.keys() != {"old", "new"}:
        raise ValueError("Missing edit fields")
    if line_contract and any(not isinstance(value, str) or not value or "\n" in value or "\r" in value
                             for value in reply.values()):
        raise ValueError("Expected two nonempty fragments from a physical line")
    return parse_edits(json.dumps([{"path": "jobs.py", **reply}]), files)


def conduct(folder, arm, backend, case, files, checks, *, injected_failure, line_contract,
            staffing_choices, worker_tokens, catalogue, diagnosis_trial, seed, authored_diagnosis=None,
            target_format="jsonl"):
    start = monotonic()
    folder.mkdir(mode=0o700)
    kernel = Kernel(folder / "organization.sqlite", backend, journal_dispatch=True)
    org = Organization(kernel, quota=QUOTA + 3 * (worker_tokens - WORKER), executive_tokens=EXECUTIVE + REVIEW,
                       read_scope=(GLOBAL, ENGINEERING, RESEARCH), write_scope=(PATCH, FINDING))
    org.observe(REQ, case["task"], provenance={"manifest_case": case["id"]})
    org.observe(SOURCE, files["jobs.py"][0].decode(), provenance={"snapshot_sha256": digest(files), "path": "jobs.py"})
    initial = verify(files, checks["verify"], 15)
    org.observe(FEEDBACK, initial.output, provenance={"phase": "starting_snapshot", "status": initial.status})
    evidence = (REQ, SOURCE, FEEDBACK)
    if diagnosis_trial:
        org.observe(PUBLIC_CHECK, files["smoke.py"][0].decode(),
                    provenance={"path": "smoke.py", "snapshot_sha256": digest(files)})
        evidence += (PUBLIC_CHECK,)
    final = {"success": False, "public": None, "acceptance": None, "regression": None}
    selected = None
    finding_status = None
    attempts = []
    seen = set()
    compact = line_contract or catalogue is not None
    try:
        if arm in DIAGNOSIS_ARMS[1:]:
            objective = CAUSAL_OBJECTIVE if arm == "causal-team" else DESCRIPTION_OBJECTIVE
            worker = assign("repair", "engineer", REPAIR_OBJECTIVE, requires=("analysis",), worker_tokens=worker_tokens)
            install(org, "executive", [worker, assign("analysis", "analyst", objective)])
            try:
                investigate(org, "analysis", seed, evidence=evidence, catalogue=catalogue, causal=arm == "causal-team",
                            authored=authored_diagnosis)
            except ValueError as exc:
                org.outcome("analysis", "recoverable", "diagnosis-rejected", evidence={"reason": str(exc)})
                worker["assignment"]["requires"] = ()
                install(org, "executive", [worker, {"op": "lifecycle", "identity": "analysis", "state": "retired"}])
                finding_status = "rejected"
            else:
                finding_status = "authored_hypothesis_delivered" if authored_diagnosis else "hypothesis_delivered"
        elif arm == "executive" and staffing_choices:
            selected = select_staffing(org, worker_tokens, seed)
        elif arm == "executive":
            raw = org.call("executive", (REQ, SOURCE, FEEDBACK), tokens=EXECUTIVE, seconds=140, seed=seed,
                           schema=COMPACT_PLAN if compact else PLAN_SCHEMA,
                           extra={"slots": {"repair": "engineer", "analysis": "analyst", "lead": "manager"},
                                  "constraint": "A small task can use only the repair engineer."})
            install(org, "executive", proposed_staff(raw, compact=compact, worker_tokens=worker_tokens))
        else:
            objective = REPAIR_OBJECTIVE if staffing_choices or diagnosis_trial else "Correct the queue while preserving its public interface"
            install(org, "executive", [assign("repair", "engineer", objective, worker_tokens=worker_tokens)])
        _, plan = org.inspect()
        if "analysis" in plan and not diagnosis_trial:
            investigate(org, plan["analysis"].identity, seed)
        org.outcome("repair", "recoverable", "starting-snapshot", evidence={"public": initial.status})
        if arm == "fixed-supervision":
            intervene(org, org.events()[-1]["sequence"], "fixed supervisor checkpoint", seed)
        edit_schema, request = edit_request(line_contract, catalogue, target_format)
        repair_evidence = evidence + (PATCH,) if diagnosis_trial else evidence
        for attempt in range(3):
            trial = {"attempt": attempt + 1, "public": None, "acceptance": None, "regression": None}
            reply = org.call("repair", repair_evidence, tokens=worker_tokens, seconds=worker_deadline(worker_tokens), seed=seed + attempt,
                             schema=edit_schema, extra=request)
            try:
                edits = repair_edits(files, reply, line_contract, catalogue)
            except (ValueError, TypeError, SyntaxError, RecursionError) as exc:
                outcome = "recoverable"
                detail = f"Edit rejected: {exc}"
                fingerprint = "invalid-source-edit"
            else:
                snapshot_files = files | edits
                candidate = digest(snapshot_files)
                trial["candidate_sha256"] = candidate
                if diagnosis_trial and candidate in seen:
                    outcome, fingerprint = "recoverable", "duplicate-candidate"
                    detail = "Candidate repeats an earlier failed patch. Propose a different change."
                else:
                    seen.add(candidate)
                    org.submit("repair", PATCH, {"content": json.dumps(reply)}, provenance={"attempt": attempt + 1})
                    public = verify(snapshot_files, checks["verify"], 15)
                    accepted = verify(snapshot_files, checks["accept"], 15) if public.status == "passed" else None
                    preserved = verify(snapshot_files, checks["regression"], 15) if accepted else None
                    final = {"public": public.status, "acceptance": accepted.status if accepted else None,
                             "regression": preserved.status if preserved else None,
                             "success": bool(accepted and preserved and accepted.status == preserved.status == "passed")}
                    trial.update(final)
                    outcome = "verified" if final["success"] else "behavior_failure"
                    detail = (public.output or "Public check passed. Independent verification rejected the candidate.").strip()
                    fingerprint = hashlib.sha256(detail.encode()).hexdigest()
            trial.update(status=outcome, fingerprint=fingerprint)
            attempts.append(trial)
            org.observe(FEEDBACK, detail[:1500], provenance={"attempt": attempt + 1, "source": "verification"})
            org.outcome("repair", outcome, fingerprint, evidence={"attempt": attempt + 1, "public": trial["public"]})
            if outcome == "verified":
                break
            issue = org.exception("repair", ExceptionPolicy(failures=2, cooldown=2))
            if arm in ("exception-only", "executive") and issue is not None and attempt < 2:
                intervene(org, issue["sequence"], issue["data"]["status"], seed)
    except (ValueError, KeyError, TypeError) as exc:
        final["failure"] = str(exc)[:240]
    revision, plan = org.inspect()
    log = org.events()
    usage = []
    for event in log:
        if event["kind"] == "dispatch":
            for dispatch in event["data"]["events"]:
                usage.append({key: value for key, value in dispatch.items() if key != "error"}
                             | {"agent": event["agent"], "role": plan[event["agent"]].role})
    management = [row for row in usage if row["role"] in ("executive", "manager")]
    analysis = [row for row in usage if row["role"] == "analyst"]
    return {"arm": arm, "success": final["success"], "verification": final, "revision": revision,
            "finding_status": finding_status, "repair_attempts": attempts,
            "staffing_selected": selected, "repair_staffed": "repair" in plan,
            "assignments": {name: dict(role=entry.role, state=entry.state, supervisor=entry.supervisor, requires=entry.requires)
                            for name, entry in plan.items()},
            "registered_agents": len(plan), "activated_agents": len({row["agent"] for row in usage}), "inference_calls": len(usage),
            "managerial_calls": len(management), "investigation_calls": len(analysis),
            "managerial_output_tokens": total_known(row.get("output_tokens") for row in management),
            "managerial_input_tokens": total_known(row.get("input_tokens") for row in management),
            "managerial_seconds": sum(row.get("inference_and_decode_seconds", 0) for row in management),
            "interventions": sum(event["kind"] == "intervention" for event in log),
            "total_output_tokens": total_known(row.get("output_tokens") for row in usage),
            "total_input_tokens": total_known(row.get("input_tokens") for row in usage),
            "processed_input_tokens": total_known(row.get("processed_input_tokens") for row in usage),
            "reserved_tokens": sum(row["reserved_tokens"] for row in usage), "seconds": monotonic() - start,
            "dispatch": usage, "scripted_repeated_failure": injected_failure}


def investigate(org, identity, seed, *, evidence=(REQ, SOURCE, FEEDBACK), catalogue=None, causal=False, authored=None):
    response_schema = FINDING_SCHEMA
    request = {"requirement": "Provide a focused source-grounded diagnosis."}
    if catalogue is not None:
        request["targets"] = catalogue.text
    if causal:
        bounded_text = {"type": "string", "minLength": 1, "maxLength": 160}
        response_schema = schema({"target": catalogue.schema()["properties"]["target"],
                                  "observed": bounded_text, "required": bounded_text})
        request["requirement"] = ("Pick the expression that permits the observed failure. State what it checks now and "
                                  "what it must distinguish for the public assertion to pass. One sentence per claim.")
    finding = authored if authored is not None else org.call(identity, evidence, tokens=INVESTIGATOR, seconds=95,
                                                             seed=seed + 2, schema=response_schema, extra=request)
    if not isinstance(finding, dict) or finding.keys() != set(response_schema["required"]):
        raise ValueError("Investigation did not produce a finding")
    if any(not isinstance(value, str) or not value.strip() for value in finding.values()):
        raise ValueError("Investigation produced an empty or non-text claim")
    if causal:
        if finding["target"] not in catalogue.targets or any(len(finding[key]) > 160 for key in ("observed", "required")):
            raise ValueError("Diagnosis requires a current expression and bounded claims")
        provenance = {"source_ref": SOURCE, "snapshot_sha256": catalogue.revision,
                      "public_check_ref": PUBLIC_CHECK, "verification": "target_and_envelope"}
        if authored is not None:
            provenance["origin"] = "authored_control"
        org.submit(identity, FINDING, {"content": json.dumps(finding, sort_keys=True)}, provenance=provenance)
    else:
        org.submit(identity, FINDING, finding, provenance={"source_ref": SOURCE, "verification": "typed_envelope"})
    org.outcome(identity, "verified", "finding-envelope", evidence={"verification": "typed_envelope_only"})


def scripted(arm, repeat, *, compact, staffing_choices, catalogue):
    bad = {"old": "if job.key not in self.scheduled:", "new": "if self.scheduled.get(job.key) is None:"}
    correct = {"old": bad["old"], "new": "if self.scheduled.get(job.key) is not entry:"}
    if catalogue is not None:
        target, = (identity for identity, entry in catalogue.targets.items() if entry.expression == bad["old"][3:-1])
        bad = {"target": target, "replacement": bad["new"][3:-1]}
        correct = {"target": target, "replacement": correct["new"][3:-1]}
    plan = {"assignments": [{"identity": "repair", "role": "engineer", "supervisor": "executive",
                             "objective": "Fix the pending-entry identity check", "requires": []}]}
    if staffing_choices:
        plan = {"plan": "delegate" if repeat else "repair"}
    elif compact:
        plan["assignments"] = [{"identity": "repair", "supervisor": "executive", "requires": []}]
    replies = [plan] if arm == "executive" else []
    if arm == "descriptive-team":
        replies.append({"content": "The heap contains due entries and the key map tracks the active entry."})
    elif arm == "causal-team":
        replies.append({"target": target, "observed": "The key check also accepts a stale entry.",
                        "required": "Check whether the popped entry is the current entry under that key."})
    if arm == "fixed-supervision":
        replies.append({"action": "retain", "objective": "Credit current verification"})
    if repeat:
        replies.extend([bad, bad])
        if arm in ("exception-only", "executive"):
            replies.extend([{"action": "investigate", "objective": "Check stale heap entry identity"},
                            {"content": "Compare the popped entry to the exact current value in scheduled."}])
    replies.append(correct)
    return Replay({"text": json.dumps(reply), "input_tokens": 60, "output_tokens": 24} for reply in replies)


def worker_deadline(tokens):
    return max(120, 45 + tokens // 3)


def authored_causal_finding(case, catalogue):
    """Provide the rule in prose for a diagnostic arm with a live engineer."""
    edit, = json.loads(case["replay"][0]["text"])
    expression = edit["old"].removeprefix("if ").removesuffix(":")
    target, = (name for name, entry in catalogue.targets.items() if entry.expression == expression)
    return {"target": target, "observed": "A stale heap entry can pass the key check because a newer pending entry uses the same key.",
            "required": "Skip the popped entry unless it is the same entry currently stored in the map for its key."}


def experiment(args):
    manifest = (ROOT / "suite.json").read_bytes()
    suite = json.loads(manifest)
    case = next(case for case in suite["cases"] if case["id"] == "delayed-retry")
    files = snapshot(ROOT / case["repo"])
    catalogue = None
    if args.expression_contract or args.diagnosis_trial:
        source = files["jobs.py"][0]
        catalogue = Catalogue(files, {"jobs.py": set(range(1, len(source.splitlines()) + 1))}, case["task"])
    support = read_support(ROOT, suite["support_files"])
    checks = {key: command_args(case[key], ROOT, support) for key in ("verify", "accept", "regression")}
    profile = json.loads(args.profile.read_bytes()) if args.profile else None
    if profile:
        with args.weights.open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != profile["weight_sha256"]:
                raise ValueError("Wrong model weights for the selected profile")
        backend = LocalBackend(profile["endpoint"], profile["model"], profile["api"], profile["temperature"])
    arms = args.arm or (DIAGNOSIS_ARMS if args.diagnosis_trial else ARMS)
    authored = authored_causal_finding(case, catalogue) if args.authored_diagnosis else None
    evidence = "live_worker_with_authored_diagnosis" if authored else "cpu" if profile else "scripted_controls"
    meta = {"evidence": evidence, "profile": profile,
            "case": case["id"], "snapshot_sha256": digest(files), "manifest_sha256": hashlib.sha256(manifest).hexdigest(),
            "runtime_sha256": runtime_fingerprint(), "runner_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            "judge_sha256": {key: hashlib.sha256(value).hexdigest() for key, value in support.items()},
            "global_token_cap": QUOTA + 3 * (args.worker_tokens - WORKER), "seed": args.seed,
            "worker_token_cap": args.worker_tokens, "worker_deadline_seconds": worker_deadline(args.worker_tokens),
            "backend_instances_per_run": 1, "max_inference_concurrency": 1,
            "edit_contract": ("expression_target" if catalogue is not None else
                              "line_fragment" if args.line_contract else "source_fragment"),
            "staffing_contract": ("fixed_diagnosis_teams" if args.diagnosis_trial else
                                  "validated_options" if args.staffing_choices else
                                  "slot_references" if args.line_contract or catalogue else "objectives_and_assignments"),
            "arms": list(arms)}
    if catalogue is not None:
        _, request = edit_request(args.line_contract, catalogue, args.target_format)
        meta["expression_catalogue"] = {"entries": len(catalogue.targets),
                                        "presentation": args.target_format,
                                        "sha256": hashlib.sha256(request["targets"].encode()).hexdigest()}
    if authored is not None:
        meta["authored_diagnosis_sha256"] = hashlib.sha256(json.dumps(authored, sort_keys=True).encode()).hexdigest()
    args.output.mkdir(parents=True, mode=0o700, exist_ok=True)
    marker = args.output / "inputs.private.json"
    if marker.exists() and json.loads(marker.read_bytes()) != meta:
        raise ValueError("Saved experiment does not match these inputs")
    if not marker.exists():
        write_new(marker, meta)
    rows = []
    for repeat in (False,) if profile else (False, True):
        for arm in arms:
            label = arm + ("-repeated" if repeat else "")
            result_path = args.output / f"{label}.private.json"
            if result_path.exists():
                rows.append(json.loads(result_path.read_bytes()))
                continue
            folder = args.output / label
            suffix = 0
            while folder.exists():
                suffix += 1
                folder = args.output / f"{label}-retry-{suffix}"
            trial_backend = backend if profile else scripted(arm, repeat, compact=args.line_contract or catalogue is not None,
                                                             staffing_choices=args.staffing_choices, catalogue=catalogue)
            result = conduct(folder, arm, trial_backend, case, files, checks, injected_failure=repeat,
                             line_contract=args.line_contract, staffing_choices=args.staffing_choices,
                             worker_tokens=args.worker_tokens, catalogue=catalogue, diagnosis_trial=args.diagnosis_trial,
                             seed=args.seed, authored_diagnosis=authored, target_format=args.target_format)
            result["unfinished_invocations"] = suffix
            write_new(result_path, result)
            rows.append(result)
    print(json.dumps(meta | {"results": rows}, indent=2))
    return all(row["success"] for row in rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--profile", type=Path)
    parser.add_argument("--weights", type=Path)
    parser.add_argument("--arm", action="append", choices=ARMS + DIAGNOSIS_ARMS[1:])
    edits = parser.add_mutually_exclusive_group()
    edits.add_argument("--line-contract", action="store_true", help="Use a single-line edit schema for a diagnostic arm")
    edits.add_argument("--expression-contract", action="store_true", help="Use snapshot-scoped expression IDs")
    edits.add_argument("--diagnosis-trial", action="store_true", help="Compare descriptive and causal investigation handoffs")
    parser.add_argument("--staffing-choices", action="store_true", help="Select an independently validated staffing graph")
    parser.add_argument("--worker-tokens", type=int, default=WORKER, help="Generated token limit per repair attempt")
    parser.add_argument("--seed", type=int, default=SEED, help="Base inference seed shared by all selected arms")
    parser.add_argument("--authored-diagnosis", action="store_true", help="Supply a known diagnosis to a live worker as a diagnostic")
    parser.add_argument("--target-format", choices=("jsonl", "text"), default="jsonl",
                        help="Presentation of expression targets in the worker prompt")
    parser.add_argument("--require-pass", action="store_true", help="Exit nonzero when any arm fails its independent checks")
    args = parser.parse_args()
    if bool(args.profile) != bool(args.weights) or (args.arm and len(args.arm) != len(set(args.arm))):
        parser.error("Use unique arms and supply live profile and weights together")
    if not 1 <= args.worker_tokens <= 4096:
        parser.error("Worker token limit must be between 1 and 4096")
    if not 0 <= args.seed <= 2**31 - 3:
        parser.error("Seed must permit two subsequent signed 32-bit seed offsets")
    valid_arms = DIAGNOSIS_ARMS if args.diagnosis_trial else ARMS
    if set(args.arm or ()) - set(valid_arms) or (args.diagnosis_trial and args.staffing_choices):
        parser.error("Use diagnosis comparison arms only in a fixed-team diagnosis trial")
    if args.authored_diagnosis and not (args.diagnosis_trial and args.profile and args.arm == ["causal-team"]):
        parser.error("An authored diagnosis requires a live causal-team diagnosis trial")
    if args.target_format != "jsonl" and not (args.diagnosis_trial or args.expression_contract):
        parser.error("Target format requires an expression catalogue")
    passed = experiment(args)
    if args.require_pass and not passed:
        raise SystemExit(1)
