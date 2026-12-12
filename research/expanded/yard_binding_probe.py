"""Check deterministic report binding against an unrelated Yard CLI scenario."""

import json
import sys
from hashlib import sha256
from pathlib import Path

from microforge.agent import Budget, run
from microforge.backend import Replay
from microforge.bench import digest, runtime_fingerprint
from microforge.workspace import snapshot


BASE = Path(__file__).resolve().parents[2] / "benchmarks" / "expanded"
SCENARIO = {
    "machines": [{"id": "A", "outages": [[2, 4]]}],
    "jobs": [
        {"id": "J", "arrival": 0, "duration": 3, "priority": 0},
        {"id": "K", "arrival": 1, "duration": 2, "priority": 3},
    ],
}
OBSERVATIONS = {"chars": 400, "seconds": 8, "steps": [{
    "name": "scenario", "argv": ["{python}", "yard.py", "report-scenario.json"],
    "select": {"time": "/finished_at", "first": "/events/5/2", "last": "/events/7/2"},
}]}
CONTRACT = {"path": "yard-report.json", "sections": [{
    "name": "schedule", "objective": "Record observed completion time and order.",
    "fields": {"finished_at": "integer", "completion_order": "strings"},
    "context_chars": 400, "output_tokens": 0, "observes": True,
    "bindings": {
        "finished_at": {"step": "scenario", "pointer": "/data/time"},
        "completion_order": [{"step": "scenario", "pointer": f"/data/{name}"} for name in ("first", "last")],
    },
}]}
CHECK = [sys.executable, "-c", "import json; from pathlib import Path; "
         "report=json.loads(Path('yard-report.json').read_bytes()); "
         "assert report['schedule']=={'finished_at':7,'completion_order':['J','K']}"]


def main():
    # J finishes at 5 after a two-tick suspension. K then runs for two ticks.
    stock = snapshot(BASE / "fixtures" / "yard")
    reference = snapshot(BASE / "references" / "yard-simulation")
    input_data = {"report-scenario.json": (json.dumps(SCENARIO).encode(), 0o644)}
    cases = []
    for name, files in (("starter", stock | input_data), ("authored_reference", stock | reference | input_data)):
        result = run(files, "Report the two jobs' completion order and the final tick.", Replay([]), CHECK,
                     "structured-report", Budget(attempts=1, output_tokens=1),
                     observation_plan=OBSERVATIONS, report_contract=CONTRACT)
        cases.append({"source": name, "snapshot_sha256": digest(files), "status": result.status,
                      "observation": result.observations["steps"][0]["status"],
                      "bound_sections": result.bound_sections, "inference_calls": len(result.events)})
        expected = "passed" if name == "authored_reference" else "incomplete_report"
        if result.status != expected or result.events:
            raise RuntimeError(f"Unexpected result for {name}: {result.status}")
    return {"evidence": "deterministic_authored_fixture", "runtime_sha256": runtime_fingerprint(),
            "probe_sha256": sha256(Path(__file__).read_bytes()).hexdigest(), "cases": cases}


if __name__ == "__main__":
    print(json.dumps(main(), indent=2))
