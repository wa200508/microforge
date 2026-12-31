"""Test probe selection and diagnosis using pre-observation predictions."""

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
from microforge.kernel import Kernel
from microforge.workspace import snapshot, staged

from research.expanded.causal_cases import ROOT
from research.expanded.causal_collaboration import account, ask, choices
from research.expanded.prediction_cases import CONTROL_OUTCOMES, DIAGNOSES, PANEL, REFERENCE, observe_probe
from research.expanded.swarm_lendline import object_schema, read, sha, write_new


UNKNOWN = "unknown"
PROBE_LIMIT = 2
MAX_SECONDS = 420
MAX_TOKENS = 1024

PREDICT = ("Predict the observable result of each test if each stated hypothesis were true. "
           "Treat the hypotheses as separate counterfactuals. Use unknown wherever the hypothesis "
           "does not determine the outcome. Field names identify the probe and then the hypothesis.")
INDEPENDENT = ("Work through one hypothesis at a time and compare its consequences across the probes. "
               "Check whether the action changes the underlying operation or only its timing.")
DECIDE = ("Select the hypothesis supported by the observations. Weigh every measured outcome. "
          "Treat the prediction table as fallible. Select uncertain when the evidence is insufficient.")


def prediction_schema(case, hypothesis_first=False):
    labels = choices((*case.outcomes, UNKNOWN))
    if hypothesis_first:
        labels_by_cell = {f"{probe}__{claim}": labels for claim in case.choices for probe in case.probes}
    else:
        labels_by_cell = {f"{probe}__{claim}": labels for probe in case.probes for claim in case.choices}
    return object_schema(labels_by_cell)


def table(case, answer):
    if answer is None:
        return None
    return {probe: {claim: answer[f"{probe}__{claim}"] for claim in case.choices} for probe in case.probes}


def consensus(first, second):
    if first is None or second is None:
        return None
    return {probe: {claim: value if value == second[probe][claim] else UNKNOWN
                    for claim, value in row.items()}
            for probe, row in first.items()}


def survivors(claims, row, outcome):
    return [claim for claim in claims if row[claim] in (outcome, UNKNOWN)]


def resolve(predictions, claims, outcomes, measure, limit=PROBE_LIMIT):
    """Choose the probe with the largest guaranteed elimination from a model table."""
    possible = list(claims)
    observations = []
    if predictions is None:
        return {"state": "invalid_prediction", "observations": [], "survivors": possible, "decision": None}
    pending = dict(predictions)
    state = "probe_limit"
    for _ in range(limit):
        scores = {probe: len(possible) - max(len(survivors(possible, row, outcome)) for outcome in outcomes)
                  for probe, row in pending.items()}
        if not scores or max(scores.values()) == 0:
            state = "no_discriminating_probe"
            break
        selected = max(scores, key=scores.get)
        observed = measure(selected)
        observations.append(observed)
        possible = survivors(possible, pending.pop(selected), observed["outcome"])
        if not possible:
            state = "all_predictions_refuted"
            break
        if len(possible) == 1:
            claim = possible[0]
            supported = any(predictions[row["probe"]][claim] == row["outcome"] for row in observations)
            state = "selected" if supported else "unconfirmed_survivor"
            break
    return {"state": state, "observations": observations, "survivors": possible,
            "decision": possible[0] if state == "selected" else None}


def measure_probe(name, state, files, probe, outcomes):
    path = state / f"probe-{probe}.private.json"
    if not path.exists():
        started = monotonic()
        with staged(files) as root:
            observed = observe_probe(name, root, probe)
        if observed["outcome"] not in outcomes:
            raise ValueError("Probe returned an undeclared outcome")
        write_new(path, {"observation": observed, "seconds": monotonic() - started})
    return read(path)["observation"]


def assess(predictions, reference):
    if predictions is None:
        return None
    matched = false_known = omitted = 0
    for probe, row in reference.items():
        for claim, expected in row.items():
            actual = predictions[probe][claim]
            if actual == (expected or UNKNOWN):
                matched += 1
            elif actual == UNKNOWN:
                omitted += 1
            else:
                false_known += 1
    return {"matches": matched, "incorrect_concrete_predictions": false_known, "declined_known_predictions": omitted}


def study(name, state, backend, profile):
    case = PANEL[name]
    files = snapshot(ROOT / "fixtures" / case.fixture)
    packet = case.inputs(files)
    seed = profile["seed"]
    identity = {
        "case": name, "profile": profile, "snapshot_sha256": digest(files),
        "packet_sha256": sha(json.dumps(packet).encode()), "runtime_sha256": runtime_fingerprint(),
        "study_sha256": sha(Path(__file__).read_bytes()),
        "probe_source_sha256": sha(Path(observe_probe.__code__.co_filename).read_bytes()),
        "reference_sha256": sha(json.dumps(REFERENCE[name], sort_keys=True).encode()),
        "seed": seed, "probe_limit_per_arm": PROBE_LIMIT, "tokens_per_call": MAX_TOKENS,
        "seconds_per_call": MAX_SECONDS,
    }
    state.mkdir(parents=True, exist_ok=True, mode=0o700)
    marker = state / "inputs.private.json"
    if marker.exists() and read(marker) != identity:
        raise ValueError("Frozen experiment inputs differ from the saved journal")
    if not marker.exists():
        write_new(marker, identity)

    kernel = Kernel(state / "findings.sqlite", backend, journal_dispatch=True, max_context_chars=12000)
    for agent, attempt in kernel.results().items():
        if attempt["state"] == "running":
            kernel.transition(agent, "cancel")
    first = table(case, ask(kernel, "predict", "reviewer", PREDICT, packet, prediction_schema(case),
                            MAX_TOKENS, MAX_SECONDS, seed))
    second = table(case, ask(kernel, "independent", "independent investigator", PREDICT + " " + INDEPENDENT,
                             packet, prediction_schema(case, hypothesis_first=True), MAX_TOKENS, MAX_SECONDS, seed + 1))
    joint = consensus(first, second)

    def measure(probe):
        return measure_probe(name, state, files, probe, case.outcomes)

    single = resolve(first, case.choices, case.outcomes, measure)
    paired = resolve(joint, case.choices, case.outcomes, measure)
    followup = None
    if first is not None:
        inputs = packet | {"predictions": first, "observations": single["observations"]}
        followup = ask(kernel, "judge", "reviewer", DECIDE, inputs,
                       object_schema({"diagnosis": choices((*case.choices, "uncertain"))}),
                       MAX_TOKENS, MAX_SECONDS, seed + 1)
    model_decision = followup["diagnosis"] if followup and followup["diagnosis"] != "uncertain" else None
    history = kernel.dispatch_history()
    arms = {
        "single_table": single,
        "model_judgment": {"state": "selected" if model_decision else "abstained" if followup else "invalid_judgment",
                           "decision": model_decision, "observations": single["observations"]},
        "independent_agreement": paired,
    }
    recorded = [read(path) for path in sorted(state.glob("probe-*.private.json"))]
    measured = {row["observation"]["probe"]: row for row in recorded}
    for arm, phases in (("single_table", ("predict",)), ("model_judgment", ("predict", "judge")),
                        ("independent_agreement", ("predict", "independent"))):
        arms[arm]["resources"] = account([row for row in history if row["id"] in phases], True)
    for result in arms.values():
        result["correct"] = result["decision"] == DIAGNOSES[name]
        compatible = list(case.choices)
        for row in result["observations"]:
            implications = {claim: value or UNKNOWN for claim, value in REFERENCE[name][row["probe"]].items()}
            compatible = survivors(compatible, implications, row["outcome"])
        result["reference_compatible_hypotheses"] = compatible
        result["evidence_distinguishes_decision"] = compatible == [result["decision"]]
        result["probe_seconds"] = sum(measured[row["probe"]]["seconds"] for row in result["observations"])
    result = identity | {
        "evidence": "fresh_live", "arms": arms,
        "prediction_scores": {phase: assess(value, REFERENCE[name])
                              for phase, value in (("first", first), ("independent", second), ("agreement", joint))},
        "probes_executed": list(measured.values()),
    }
    write_new(state / "report.json", result)
    return result


def controls():
    results = {}
    correlated = None
    for name, case in PANEL.items():
        files = snapshot(ROOT / "fixtures" / case.fixture)
        measured = {}
        for probe, outcome in CONTROL_OUTCOMES[name].items():
            with staged(files) as root:
                observed = observe_probe(name, root, probe)
            if observed["outcome"] != outcome:
                raise ValueError(f"Authored workload expectation failed for {name}/{probe}")
            measured[probe] = observed
        known = {probe: {claim: value or UNKNOWN for claim, value in row.items()}
                 for probe, row in REFERENCE[name].items()}
        result = resolve(known, case.choices, case.outcomes, measured.__getitem__)
        if result["decision"] != DIAGNOSES[name]:
            raise ValueError(f"Authored predictions failed to distinguish {name}")
        results[name] = result
        if name == "quarry":
            faulty = {probe: row | {"a": row["b"], "b": row["a"]} for probe, row in known.items()}
            correlated = resolve(consensus(faulty, faulty), case.choices, case.outcomes, measured.__getitem__)

    # Shared errors can survive agreement. Swapped Quarry predictions
    # induce a wrong result even though the observations are accurate.
    ambiguous = resolve({"contrast": {"first": "pass", "second": UNKNOWN}},
                        ("first", "second"), ("pass", "fail"),
                        lambda probe: {"probe": probe, "outcome": "pass"})
    if correlated["decision"] != "b" or ambiguous["state"] != "no_discriminating_probe":
        raise ValueError("Agreement or uncertainty control failed")
    return {"evidence": "authored_controls", "observed_diagnoses": results,
            "correlated_fault_control": correlated, "unknown_prediction_control": ambiguous}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check-controls", action="store_true")
    parser.add_argument("--case", choices=PANEL)
    for flag in ("state", "profile", "weights"):
        parser.add_argument(f"--{flag}", type=Path)
    args = parser.parse_args()
    if args.check_controls:
        if any((args.case, args.state, args.profile, args.weights)):
            parser.error("Run the controls without a live profile")
        result = controls()
    else:
        if not all((args.case, args.state, args.profile, args.weights)):
            parser.error("Supply a live case, state directory, profile and weights")
        profile = read(args.profile)
        with args.weights.open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != profile["weight_sha256"]:
                parser.error("Weights differ from the declared digest")
        backend = LocalBackend(profile["endpoint"], profile["model"], profile["api"], profile["temperature"])
        result = study(args.case, args.state, backend, profile)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
