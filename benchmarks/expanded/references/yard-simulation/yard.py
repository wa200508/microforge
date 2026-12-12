"""Simulate queueing jobs in the Yard maintenance shop."""
import argparse
import json
from dataclasses import dataclass
from heapq import heappop, heappush
from pathlib import Path

from inputs import materialize


@dataclass
class Machine:
    online: bool = True
    job: str | None = None
    remaining: int = 0
    due: int | None = None


def simulate(machines, jobs):
    ranks = {"finish": 0, "down": 1, "up": 1, "arrive": 2}
    machines_by_name = {machine["id"]: Machine() for machine in sorted(machines, key=lambda item: item["id"])}
    upcoming, waiting, trace = [], [], []
    finish_time = 0
    sequence = 0

    def push(when, kind, key, payload=None):
        nonlocal sequence
        sequence += 1
        heappush(upcoming, (when, ranks[kind], key, sequence, kind, payload))

    for machine in machines:
        for start, end in machine["outages"]:
            push(start, "down", machine["id"])
            push(end, "up", machine["id"])
    for job in jobs:
        push(job["arrival"], "arrive", job["id"], job)

    while upcoming:
        now = upcoming[0][0]
        while upcoming and upcoming[0][0] == now:
            _, _, identity, _, kind, payload = heappop(upcoming)
            if kind == "arrive":
                heappush(waiting, (-payload["priority"], now, identity, payload["duration"]))
            else:
                machine = machines_by_name[identity]
                if kind == "finish":
                    if machine.due != now or machine.job != payload:
                        continue
                    trace.append([now, "finish", payload, identity])
                    finish_time = now
                    machine.job, machine.due = None, None
                    continue
                machine.online = kind == "up"
                if machine.job is not None:
                    if machine.online:
                        machine.due = now + machine.remaining
                        push(machine.due, "finish", identity, machine.job)
                    else:
                        machine.remaining = machine.due - now
                        machine.due = None
            trace.append([now, kind, identity])
        for identity, machine in machines_by_name.items():
            if not waiting:
                break
            if machine.online and machine.job is None:
                _, _, machine.job, duration = heappop(waiting)
                machine.due = now + duration
                push(machine.due, "finish", identity, machine.job)
                trace.append([now, "start", machine.job, identity])

    return {"events": trace, "finished_at": finish_time}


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
