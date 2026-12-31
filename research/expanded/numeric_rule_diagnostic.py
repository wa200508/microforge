"""Separate arithmetic expression and label-projection errors on Spread."""

from pathlib import Path
# Keep historical direct-file entry points working alongside python -m.
if not __package__:
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))


import argparse
import hashlib
import json
import math
import sqlite3
from collections import Counter
from contextlib import closing

from microforge.backend import LocalBackend
from microforge.bench import digest, runtime_fingerprint
from microforge.kernel import Kernel
from microforge.workspace import snapshot

from research.expanded.causal_cases import ROOT
from research.expanded.causal_collaboration import account
from research.expanded.prediction_rules import compile_rule, evaluate
from research.expanded.prediction_study import UNKNOWN, assess
from research.expanded.rule_cases import PARAMETERS, observe, probes, public_packet, reference
from research.expanded.rule_prediction_study import MAX_SECONDS, MAX_TOKENS, get_rules, score
from research.expanded.swarm_lendline import read, sha, write_new


NAME = "spread"
GOAL = ("Return one Python arithmetic expression string per hypothesis to compute the numeric population "
        "variance under that hypothesis. Use left and right as binary64 inputs. "
        "The runtime classifies zero and positive variance, so return a number or None for unspecified. "
        "Use scalar arithmetic, conditional expressions, comparisons, **2, abs(x), round(x[, digits]), "
        "and min or max with two arguments. Use multiplication for binary64 squaring when overflow needs "
        "to behave as it does for floating-point multiplication.")


def predictions(source, group, *, accept_labels=False):
    compiled = {}
    rejected = []
    for claim, expression in source.items():
        try:
            compiled[claim] = compile_rule(expression, PARAMETERS[NAME], numerical=True)
        except (SyntaxError, ValueError):
            rejected.append(claim)
    table = {}
    errors = Counter()
    for name, inputs in probes(NAME, group).items():
        row = dict.fromkeys(("a", "b", "c"), UNKNOWN)
        for claim, tree in compiled.items():
            try:
                value = evaluate(tree, inputs, numerical=True)
                if value is None:
                    continue
                if accept_labels and type(value) is str and value in ("zero", "positive"):
                    row[claim] = value
                elif type(value) in (int, float) and math.isfinite(value) and value >= 0:
                    row[claim] = "positive" if value > 0 else "zero"
                else:
                    errors["invalid_variance"] += 1
            except (ArithmeticError, TypeError, ValueError) as exc:
                errors[type(exc).__name__] += 1
        table[name] = row
    return table, rejected, dict(errors)


def read_previous(previous, files):
    report_path = previous / "report.json"
    report = read(report_path)
    if (report["case"] != NAME or report["snapshot_sha256"] != digest(files)
            or report["public_packet_sha256"] != sha(json.dumps(public_packet(NAME)).encode())):
        raise ValueError("Archived Spread run has different fixture inputs")
    database = (previous / "findings.sqlite").resolve()
    with closing(sqlite3.connect(database.as_uri() + "?mode=ro", uri=True)) as connection:
        row = connection.execute("SELECT output FROM agents WHERE id='rules' AND state='completed'").fetchone()
    source = json.loads(row[0]) if row else {}
    source = source if isinstance(source, dict) and source.keys() == {"a", "b", "c"} else {}
    return report["profile"], source, sha(report_path.read_bytes())


def study(state, profile, backend=None, previous=None):
    files = snapshot(ROOT / "fixtures" / NAME)
    packet = public_packet(NAME) | {"output": "Return numeric population variance."}
    source = {}
    previous_sha = None
    if previous:
        profile, source, previous_sha = read_previous(previous, files)
    identity = {"case": NAME, "profile": profile, "snapshot_sha256": digest(files),
                "public_packet_sha256": sha(json.dumps(packet).encode()), "archived_report_sha256": previous_sha,
                "transfer_inputs_sha256": sha(json.dumps(probes(NAME, "transfer")).encode()),
                "runtime_sha256": runtime_fingerprint(),
                "diagnostic_sha256": sha(Path(__file__).read_bytes()),
                "interpreter_sha256": sha(Path(compile_rule.__code__.co_filename).read_bytes()),
                "probe_source_sha256": sha(Path(observe.__code__.co_filename).read_bytes()),
                "protocol_sha256": sha(Path(get_rules.__code__.co_filename).read_bytes()),
                "tokens_per_call": MAX_TOKENS, "seconds_per_call": MAX_SECONDS}
    state.mkdir(parents=True, exist_ok=True, mode=0o700)
    marker = state / "inputs.private.json"
    if marker.exists() and read(marker) != identity:
        raise ValueError("Numeric diagnostic inputs differ from the saved run")
    if not marker.exists():
        write_new(marker, identity)
    history = []
    if backend:
        kernel = Kernel(state / "findings.sqlite", backend, journal_dispatch=True, max_context_chars=12000)
        for agent, attempt in kernel.results().items():
            if attempt["state"] == "running":
                kernel.transition(agent, "cancel")
        source = get_rules(kernel, NAME, packet, profile["seed"], GOAL)
        history = kernel.dispatch_history()
    results = {}
    for group in ("public", "transfer"):
        table, rejected, errors = predictions(source, group, accept_labels=bool(previous))
        results[group] = score(NAME, group, state, files, table) | {
            "rejected_rules": rejected, "invalid_evaluations": errors,
        }
    result = identity | {"evidence": "fresh_numeric_diagnostic" if backend else "saved_rule_diagnostic",
                         "resources": account(history, bool(backend)), "rules_submitted": len(source),
                         **results, "observed_probes": [read(path) for path in sorted(state.glob("probe-*.private.json"))]}
    write_new(state / "report.json", result)
    return result


def controls():
    source = {
        "a": "(round(left) - round(right))**2 / 4",
        "b": "max(0.0, (left*left + right*right)/2 - ((left+right)/2)*((left+right)/2))",
        "c": "((left-(left+right)/2)**2 + (right-(left+right)/2)**2) / 2",
    }
    results = {}
    for group in ("public", "transfer"):
        table, rejected, errors = predictions(source, group)
        expected = {probe: reference(NAME, inputs) for probe, inputs in probes(NAME, group).items()}
        results[group] = assess(table, expected)
        if rejected or errors or results[group]["matches"] != 3 * len(expected):
            raise ValueError("Authored numeric prediction control failed")
    return {"evidence": "authored_numeric_control", "prediction_scores": results}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check-controls", action="store_true")
    for name in ("state", "profile", "weights", "previous"):
        parser.add_argument(f"--{name}", type=Path)
    args = parser.parse_args()
    if args.check_controls:
        if any((args.state, args.profile, args.weights, args.previous)):
            parser.error("The authored control takes no live or saved inputs")
        result = controls()
    elif args.previous and args.state and not (args.profile or args.weights):
        result = study(args.state, None, previous=args.previous)
    elif args.state and args.profile and args.weights and not args.previous:
        profile = read(args.profile)
        with args.weights.open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != profile["weight_sha256"]:
                parser.error("Weights differ from the declared digest")
        backend = LocalBackend(profile["endpoint"], profile["model"], profile["api"], profile["temperature"])
        result = study(args.state, profile, backend)
    else:
        parser.error("Supply a state with a saved run or a live profile and weights")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
