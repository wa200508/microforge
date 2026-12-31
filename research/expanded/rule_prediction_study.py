"""Compare direct predictions and reusable rules with the same probe selector."""

from pathlib import Path
# Keep historical direct-file entry points working alongside python -m.
if not __package__:
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))


import argparse
import hashlib
import json
from time import monotonic

from microforge.backend import LocalBackend
from microforge.bench import digest, runtime_fingerprint
from microforge.kernel import Agent, Kernel
from microforge.workspace import snapshot, staged

from research.expanded.causal_cases import ROOT
from research.expanded.causal_collaboration import account, ask, choices
from research.expanded.prediction_cases import DIAGNOSES, PANEL
from research.expanded.prediction_rules import compile_rule, evaluate
from research.expanded.prediction_study import UNKNOWN, assess, resolve, survivors
from research.expanded.rule_cases import NAMES, PARAMETERS, labels, observe, probes, public_packet, reference
from research.expanded.swarm_lendline import object_schema, read, sha, write_new


MAX_TOKENS = 1536
MAX_SECONDS = 540
DIRECT = ("Predict the outcome of each named probe under each of the hypotheses separately. "
          "Field names identify a probe and then a hypothesis. Return an allowed outcome as a string, "
          "or unknown if the hypothesis does not determine it. No probes have been run.")
RULES = ("Provide one executable Python expression string per hypothesis, general over the declared input fields. "
         "Each expression predicts the probe output if that hypothesis were true. Use the field names as variables, "
         "without a function wrapper. Allowed syntax is scalar constants, arithmetic + - * /, comparisons, "
         "boolean operators, conditional expressions, and round(x) with ties to even. "
         "Use multiplication for squares and None for unspecified outcomes.")


def get_rules(kernel, name, packet, seed, goal=RULES):
    schema = object_schema({claim: {"type": "string"} for claim in PANEL[name].choices})
    if "rules" not in kernel.results():
        kernel.add(Agent("rules", "reviewer", goal, packet, max_tokens=MAX_TOKENS,
                         max_seconds=MAX_SECONDS, output_schema=schema))
    if kernel.results()["rules"]["state"] == "pending":
        kernel.dispatch(tokens=MAX_TOKENS, seconds=MAX_SECONDS, seed=seed, identity="rules")
    attempt = kernel.results()["rules"]
    value = attempt["output"] if attempt["state"] == "completed" else None
    return value if isinstance(value, dict) and value.keys() == PANEL[name].choices.keys() else {}


def compile_rules(name, source):
    compiled = {}
    for claim, expression in source.items():
        try:
            compiled[claim] = compile_rule(expression, PARAMETERS[name])
        except (SyntaxError, ValueError):
            continue
    return compiled


def predictions_from_rules(name, inputs, compiled):
    predictions = {}
    invalid = 0
    for probe, values in inputs.items():
        row = {}
        for claim in PANEL[name].choices:
            value = None
            if claim in compiled:
                try:
                    result = evaluate(compiled[claim], values)
                    if result is not None:
                        allowed_type = int if name == "quarry" else str
                        if type(result) is not allowed_type or str(result) not in labels(name, values):
                            raise ValueError("Rule outcome is outside the declared domain")
                        value = str(result)
                except (ArithmeticError, TypeError, ValueError):
                    invalid += 1
            row[claim] = value if value is not None else UNKNOWN
        predictions[probe] = row
    return predictions, invalid


def measure(name, group, state, files, probe):
    path = state / f"probe-{group}-{probe}.private.json"
    if not path.exists():
        started = monotonic()
        with staged(files) as root:
            observation = observe(name, group, probe, root)
        if observation["outcome"] not in labels(name, probes(name, group)[probe]):
            raise ValueError("Probe outcome is outside the declared domain")
        write_new(path, {"observation": observation, "seconds": monotonic() - started})
    return read(path)["observation"]


def score(name, group, state, files, table):
    inputs = probes(name, group)
    implications = {probe: reference(name, values) for probe, values in inputs.items()}
    outcomes = sorted({label for values in inputs.values() for label in labels(name, values)})
    chosen = resolve(table, PANEL[name].choices, outcomes, lambda probe: measure(name, group, state, files, probe))
    compatible = list(PANEL[name].choices)
    for row in chosen["observations"]:
        expected = {claim: value or UNKNOWN for claim, value in implications[row["probe"]].items()}
        compatible = survivors(compatible, expected, row["outcome"])
    return chosen | {"prediction_scores": assess(table, implications), "case_count": len(inputs),
                     "correct": chosen["decision"] == DIAGNOSES[name],
                     "reference_compatible_hypotheses": compatible,
                     "evidence_distinguishes_decision": compatible == [chosen["decision"]]}


def study(name, state, profile, backend):
    files = snapshot(ROOT / "fixtures" / name)
    packet = public_packet(name)
    source_paths = (Path(__file__), Path(compile_rule.__code__.co_filename), Path(observe.__code__.co_filename))
    identity = {"case": name, "profile": profile, "runtime_sha256": runtime_fingerprint(),
                "source_sha256": {path.name: sha(path.read_bytes()) for path in source_paths},
                "snapshot_sha256": digest(files), "public_packet_sha256": sha(json.dumps(packet).encode()),
                "transfer_inputs_sha256": sha(json.dumps(probes(name, "transfer")).encode()),
                "tokens_per_call": MAX_TOKENS, "seconds_per_call": MAX_SECONDS}
    state.mkdir(parents=True, exist_ok=True, mode=0o700)
    marker = state / "inputs.private.json"
    if marker.exists() and read(marker) != identity:
        raise ValueError("Frozen rule experiment differs from this run")
    if not marker.exists():
        write_new(marker, identity)
    kernel = Kernel(state / "findings.sqlite", backend, journal_dispatch=True, max_context_chars=12000)
    for name_of_agent, attempt in kernel.results().items():
        if attempt["state"] == "running":
            kernel.transition(name_of_agent, "cancel")

    public = probes(name, "public")
    schema = object_schema({f"{probe}__{claim}": choices((*labels(name, values), UNKNOWN))
                            for probe, values in public.items() for claim in PANEL[name].choices})
    direct = ask(kernel, "direct", "reviewer", DIRECT, packet, schema, MAX_TOKENS, MAX_SECONDS, profile["seed"])
    direct_table = ({probe: {claim: direct[f"{probe}__{claim}"] for claim in PANEL[name].choices}
                     for probe in public} if direct is not None else None)
    proposed = get_rules(kernel, name, packet, profile["seed"])
    compiled = compile_rules(name, proposed)
    public_table, public_errors = predictions_from_rules(name, public, compiled)
    transfer_table, transfer_errors = predictions_from_rules(name, probes(name, "transfer"), compiled)
    history = kernel.dispatch_history()
    resources = {key: account([row for row in history if row["id"] == key], True) for key in ("direct", "rules")}
    result = identity | {
        "evidence": "fresh_live", "rules_submitted": len(proposed), "rules_compiled": len(compiled),
        "direct": score(name, "public", state, files, direct_table) | {"resources": resources["direct"]},
        "rules": score(name, "public", state, files, public_table) | {
            "resources": resources["rules"], "invalid_rule_results": public_errors,
        },
        "transfer": score(name, "transfer", state, files, transfer_table) | {
            "new_inference_calls": 0, "invalid_rule_results": transfer_errors,
        },
        "observed_probes": [read(path) for path in sorted(state.glob("probe-*.private.json"))],
    }
    write_new(state / "report.json", result)
    return result


AUTHORED = {
    "quarry": {"a": "rows * 2 if past_commit else rows",
               "b": "rows * 2 if past_commit and not past_publish else rows",
               "c": "None if past_publish else rows"},
    "spread": {"a": "'positive' if round(left) != round(right) else 'zero'",
               "b": "'positive' if (left*left + right*right)/2 > ((left+right)/2)*((left+right)/2) else 'zero'",
               "c": "'positive' if ((left-(left+right)/2)*(left-(left+right)/2) + "
                    "(right-(left+right)/2)*(right-(left+right)/2))/2 > 0 else 'zero'"},
}


def controls():
    checked = {}
    for name in NAMES:
        inputs = probes(name, "public") | probes(name, "transfer")
        reference_table = {probe: reference(name, params) for probe, params in inputs.items()}
        authored = compile_rules(name, AUTHORED[name])
        predicted, errors = predictions_from_rules(name, inputs, authored)
        checked[name] = assess(predicted, reference_table)
        if errors or checked[name]["matches"] != len(inputs) * len(PANEL[name].choices):
            raise ValueError(f"Authored predictions differ from the reference for {name}")
        files = snapshot(ROOT / "fixtures" / name)
        for group in ("public", "transfer"):
            for probe in probes(name, group):
                with staged(files) as root:
                    actual = observe(name, group, probe, root)
                if actual["outcome"] != reference_table[probe][DIAGNOSES[name]]:
                    raise ValueError(f"Independent probe outcome differs for {name}/{probe}")
    escaped = compile_rules("spread", {"a": "left.real", "b": "left * 'positive'", "c": "round(right, 2)"})
    _, errors = predictions_from_rules("spread", probes("spread", "public"), escaped)
    if escaped.keys() != {"b"} or errors != len(probes("spread", "public")):
        raise ValueError("Expression validation control failed")
    return {"evidence": "authored_controls", "prediction_scores": checked, "validation_passed": True}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check-controls", action="store_true")
    parser.add_argument("--case", choices=NAMES)
    for option in ("state", "profile", "weights"):
        parser.add_argument(f"--{option}", type=Path)
    args = parser.parse_args()
    if args.check_controls:
        if any((args.case, args.state, args.profile, args.weights)):
            parser.error("The authored control takes no live inputs")
        result = controls()
    else:
        if not all((args.case, args.state, args.profile, args.weights)):
            parser.error("Supply a case, state, profile and weights")
        profile = read(args.profile)
        with args.weights.open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != profile["weight_sha256"]:
                parser.error("Weights differ from the declared digest")
        backend = LocalBackend(profile["endpoint"], profile["model"], profile["api"], profile["temperature"])
        result = study(args.case, args.state, profile, backend)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
