"""Simulate queueing jobs in the Yard maintenance shop."""
import argparse
import json
from pathlib import Path

from inputs import materialize


def simulate(machines, jobs):
    free = {machine["id"]: 0 for machine in machines}
    order = {"finish": 0, "arrive": 2, "start": 3}
    events = []
    for job in sorted(jobs, key=lambda entry: (entry["arrival"], entry["id"])):
        identity, arrival, duration = job["id"], job["arrival"], job["duration"]
        machine = min(free, key=lambda name: (free[name], name))
        start = max(arrival, free[machine])
        free[machine] = start + duration
        events.extend([[arrival, "arrive", identity],
                       [start, "start", identity, machine],
                       [free[machine], "finish", identity, machine]])
    return {"events": sorted(events, key=lambda entry: (entry[0], order[entry[1]], entry[-1])),
            "finished_at": max(free.values(), default=0)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scenario", type=Path)
    args = parser.parse_args()
    try:
        data = json.loads(args.scenario.read_text(encoding="utf-8"))
        print(json.dumps(simulate(*materialize(data)), sort_keys=True))
    except (OSError, TypeError, ValueError) as exc:
        parser.exit(2, f"{exc}\n")


if __name__ == "__main__":
    main()
