"""Frozen local checkpoint screen with private journals and independent judging."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from microforge.agent import Budget
from microforge.backend import LocalBackend
from microforge.bench import command_args, digest, evaluate, read_support, runtime_fingerprint
from microforge.bundle import json_bytes, private_open
from microforge.journal import read_journal
from microforge.workspace import snapshot, verify


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_PROFILE = ROOT / "benchmarks/expanded/profiles/gemma-engineering-deployment.json"


def read(path):
    return json.loads(path.read_bytes())


def sha(data):
    return hashlib.sha256(data).hexdigest()


def write_new(path, data):
    with private_open(path) as stream:
        stream.write(json_bytes(data))


def runs(profile):
    pilot = profile["pilot"]
    yield "smoke-scaffold-s0", pilot["manifest"], pilot["strategy"], pilot["seed"], []
    panel = profile["engineering"]
    for seed in panel["seeds"]:
        for strategy in panel["strategies"]:
            yield f"engineering-{strategy}-s{seed}", panel["manifest"], strategy, seed, panel["cases"]


def identity(profile):
    inputs = {}
    for _, name, _, _, cases in runs(profile):
        manifest = ROOT / name
        spec = read(manifest)
        inputs[name] = {
            "manifest_sha256": sha(manifest.read_bytes()),
            "support_sha256": {k: sha(v) for k, v in read_support(manifest.parent, spec.get("support_files", [])).items()},
            "snapshots": {c["id"]: digest(snapshot(manifest.parent / c["repo"]))
                          for c in spec["cases"] if not cases or c["id"] in cases},
        }
    return {"profile": profile, "runtime_sha256": runtime_fingerprint(),
            "runner_sha256": sha(Path(__file__).read_bytes()), "inputs": inputs}


def freeze(profile_path, state, weights):
    profile = read(profile_path)
    with weights.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != profile["weight_sha256"]:
            raise ValueError("Weights differ from the frozen profile")
    frozen = identity(profile)
    frozen["source_base"] = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    state.mkdir(mode=0o700)
    write_new(state / "inputs.private.json", frozen)
    return frozen


def summarize(state, profile):
    completed = []
    for label, _, _, _, _ in runs(profile):
        path = state / f"{label}.private.json"
        if not path.exists():
            continue
        report = read(path)
        completed.append({"run": label, "evidence": report["evidence"],
                          "strategy": report["strategy"], "seed": report["seed"],
                          "summary": report["summary"], "trace_sha256": sha(path.read_bytes()),
                          "cases": [{key: row[key] for key in ("id", "success", "acceptance", "regression", "failure")}
                                    | {"length_capped": any(a.get("finish_reason") == "length" for a in row["attempts"]),
                                       "invalid_edit_attempts": sum(a["status"] == "invalid_edit" for a in row["attempts"])}
                                    for row in report["cases"]]})
    panel = profile["engineering"]
    milestone = {}
    for strategy in panel["strategies"]:
        rows = [r for r in completed if r["run"].startswith("engineering-") and r["strategy"] == strategy]
        milestone[strategy] = (len(rows) == len(panel["seeds"])
                               and all(len(r["cases"]) == len(panel["cases"])
                                       and all(c["success"] and c["regression"] == "passed" for c in r["cases"])
                                       for r in rows))
    return {"schema": 1, "evidence": completed[0]["evidence"] if completed else profile["evidence"], "model": profile["model"],
            "complete": len(completed) == len(list(runs(profile))), "milestone_met": milestone, "runs": completed}


def finish(state, label, name, strategy, seed, cases, profile, report):
    replay = evaluate(ROOT / name, strategy, Budget(**profile["budget"]), seed, None, "replay", None,
                      replay_report=report, case_ids=cases,
                      permissive_json=profile["permissive_json"], permissive_blocks=profile["permissive_blocks"])
    if [c["success"] for c in replay["cases"]] != [c["success"] for c in report["cases"]]:
        raise ValueError(f"Live/replay mismatch in {label}")
    if not (state / f"{label}-replay.json").exists():
        write_new(state / f"{label}-replay.json", replay)
    public = report | {"cases": [{k: v for k, v in row.items()
                                  if k not in ("replay", "patch", "public_failures", "judge_logs")}
                                 for row in report["cases"]]}
    if not (state / f"{label}.json").exists():
        write_new(state / f"{label}.json", public)


def run(state, *, mock=False):
    frozen = read(state / "inputs.private.json")
    profile = frozen["profile"]
    evidence = "mock" if mock else profile["evidence"]
    if {k: v for k, v in frozen.items() if k != "source_base"} != identity(profile):
        raise ValueError("Profile, runner, runtime or fixture changed since freezing; use a new state directory")
    for label, name, strategy, seed, cases in runs(profile):
        output = state / f"{label}.private.json"
        if output.exists():
            report = read(output)
            if report["evidence"] != evidence:
                raise ValueError("Saved report has a different evidence category")
            finish(state, label, name, strategy, seed, cases, profile, report)
            continue
        journals = sorted(state.glob(f"{label}-cases-*.private.jsonl"))
        restored = None
        for journal in journals:
            configuration, rows = read_journal(journal)
            if restored and restored[0] != configuration:
                raise ValueError("Journal configurations differ")
            restored = (configuration, (restored[1] if restored else {}) | rows)
        sequence = len(journals)
        with (private_open(state / f"{label}-cases-{sequence:03d}.private.jsonl") as journal,
              private_open(state / f"{label}-inference-{sequence:03d}.private.jsonl") as inference):
            def record(stream, row):
                stream.write((json.dumps(row) + "\n").encode())
                stream.flush()

            def start(configuration):
                record(journal, {"type": "microbench-run", "configuration": configuration})
                record(inference, {"type": "microbench-inference", "configuration": configuration})

            def progress(row):
                record(journal, row)
                print(f"{label} {row['id']}: {row['acceptance'] or row['failure']}", flush=True)

            report = evaluate(ROOT / name, strategy, Budget(**profile["budget"]), seed,
                              lambda: LocalBackend(profile["endpoint"], profile["model"], profile["api"], profile["temperature"]),
                              evidence, profile["model"], trace=True,
                              case_ids=cases, progress=progress, sampling=None if mock else {"temperature": profile["temperature"]},
                              resume=restored, on_start=start, on_inference=lambda event: record(inference, event),
                              permissive_json=profile["permissive_json"], permissive_blocks=profile["permissive_blocks"])
        write_new(output, report)
        finish(state, label, name, strategy, seed, cases, profile, report)
        print(f"FINISHED {label}: {report['summary']['successes']}/{len(report['cases'])}", flush=True)
    summary = summarize(state, profile)
    if not (state / "summary.json").exists():
        write_new(state / "summary.json", summary)
    return summary


def checks():
    profile = read(DEFAULT_PROFILE)
    manifest = ROOT / profile["engineering"]["manifest"]
    spec = read(manifest)
    support = read_support(manifest.parent, spec["support_files"])
    for case in spec["cases"]:
        if case["id"] in profile["engineering"]["cases"]:
            files = snapshot(manifest.parent / case["repo"])
            for phase, expected in (("accept", "failed"), ("regression", "passed")):
                result = verify(files, command_args(case[phase], manifest.parent, support), 30)
                assert result.status == expected, (case["id"], phase, result)
    with TemporaryDirectory(prefix="checkpoint-screen-controls-") as tmp:
        state = Path(tmp)
        write_new(state / "inputs.private.json", identity(profile))
        result = run(state, mock=True)
        assert result["evidence"] == "mock"
        assert result["complete"] and all(result["milestone_met"].values())
        assert sum(r["summary"]["cases"] for r in result["runs"]) == 14
        assert all(read(p)["evidence"] == "mock" for p in state.glob("*.private.json") if p.name != "inputs.private.json")
        # Completed calls are reused, and interrupted publication is repaired.
        (state / "engineering-scaffold-s1.json").unlink()
        assert run(state, mock=True) == result
        assert (state / "engineering-scaffold-s1.json").exists()
        # A changed profile must be rejected before any inference is attempted.
        changed = read(state / "inputs.private.json")
        changed["runtime_sha256"] = "stale"
        (state / "inputs.private.json").write_bytes(json_bytes(changed))
        try:
            run(state, mock=True)
        except ValueError:
            pass
        else:
            raise AssertionError("Changed frozen inputs were accepted")
    return {"evidence": "scripted_controls", "cases": 14, "milestone_met": result["milestone_met"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check-controls", action="store_true")
    parser.add_argument("--profile", type=Path, default=DEFAULT_PROFILE)
    parser.add_argument("--state", type=Path)
    parser.add_argument("--freeze", action="store_true")
    parser.add_argument("--weights", type=Path)
    args = parser.parse_args()
    if args.check_controls:
        result = checks()
    elif args.freeze:
        if not (args.state and args.weights):
            parser.error("Freezing requires --state and --weights")
        result = freeze(args.profile, args.state, args.weights)
    else:
        if not args.state:
            parser.error("Provide --state")
        result = run(args.state)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
