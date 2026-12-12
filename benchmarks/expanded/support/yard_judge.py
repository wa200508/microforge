"""Independent tick oracle and analytic sparse-time controls for Yard."""
import json
import random
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory


def command(folder, scenario, expected=0):
    path = folder / "scenario.json"
    path.write_text(json.dumps(scenario), encoding="utf-8")
    run = subprocess.run([sys.executable, "yard.py", str(path)], capture_output=True, text=True, timeout=5)
    assert run.returncode == expected, run.stderr
    if run.returncode:
        assert run.stdout == ""
        return None
    return json.loads(run.stdout)


def job(identity, arrival, duration, priority=0):
    return {"id": identity, "arrival": arrival, "duration": duration, "priority": priority}


def machine(identity, outages=()):
    return {"id": identity, "outages": [list(span) for span in outages]}


def oracle(scenario):
    """Evaluate short scenarios at each integral time, independently of an event queue."""
    machines = {entry["id"]: entry["outages"] for entry in scenario["machines"]}
    ids = sorted(machines)
    arrivals = scenario["jobs"][:]
    if "generator" in scenario:
        settings = scenario["generator"]
        randomizer = random.Random(settings["seed"])
        for index in range(settings["jobs"]):
            arrivals.append(job(f"G{index:03}", randomizer.randint(0, settings["window"]),
                                randomizer.randint(1, settings["maximum"]), randomizer.randrange(4)))
    blocked_until = max((end for intervals in machines.values() for _, end in intervals), default=0)
    latest = max([blocked_until, *(row["arrival"] for row in arrivals)])
    online = dict.fromkeys(ids, True)
    active = dict.fromkeys(ids)
    remaining = dict.fromkeys(ids, 0)
    pending, trace = [], []
    finished_at = 0
    for tick in range(latest + sum(row["duration"] for row in arrivals) + 1):
        for key in ids:
            if active[key] is not None and online[key]:
                remaining[key] -= 1
                if remaining[key] == 0:
                    trace.append([tick, "finish", active[key], key])
                    active[key] = None
                    finished_at = tick
        for key in ids:
            available = not any(start <= tick < end for start, end in machines[key])
            if online[key] != available:
                trace.append([tick, "up" if available else "down", key])
                online[key] = available
        for row in sorted(arrivals, key=lambda item: item["id"]):
            if row["arrival"] == tick:
                trace.append([tick, "arrive", row["id"]])
                pending.append(row)
        for key in ids:
            if pending and online[key] and active[key] is None:
                row = min(pending, key=lambda item: (-item["priority"], item["arrival"], item["id"]))
                pending.remove(row)
                active[key], remaining[key] = row["id"], row["duration"]
                trace.append([tick, "start", row["id"], key])
        if tick >= latest and not pending and all(value is None for value in active.values()):
            return {"events": trace, "finished_at": finished_at}
    raise AssertionError("Oracle horizon exceeded")


def regression(folder):
    one = {"machines": [machine("M")], "jobs": [job("J", 2, 3)]}
    assert command(folder, one) == oracle(one)
    empty = {"machines": [machine("M")], "jobs": []}
    assert command(folder, empty) == oracle(empty)
    for invalid in (
        {"machines": [], "jobs": []},
        {"machines": [machine("M")], "jobs": [job("J", True, 3)]},
        {"machines": [machine("M")], "jobs": [job("J", 0, 0)]},
        {"machines": [machine("M", [(1, 4), (3, 5)])], "jobs": []},
    ):
        command(folder, invalid, expected=2)


def check_invariants(scenario, result):
    arrivals, starts, finishes = {}, {}, {}
    for time, kind, identity, *resource in result["events"]:
        phases = {"arrive": arrivals, "start": starts, "finish": finishes}
        if kind in phases:
            assert identity not in phases[kind]
            phases[kind][identity] = (time, resource)
    assert arrivals.keys() == starts.keys() == finishes.keys()
    outages = {row["id"]: row["outages"] for row in scenario["machines"]}
    for row in scenario["jobs"]:
        identity = row["id"]
        start, resource = starts[identity]
        finish, finished_resource = finishes[identity]
        assert resource == finished_resource and start >= row["arrival"]
        downtime = sum(max(0, min(end, finish) - max(begin, start)) for begin, end in outages[resource[0]])
        assert finish - start - downtime == row["duration"]


def accept(folder):
    hand = [
        {"machines": [machine("M", [(2, 4), (7, 8)])],
         "jobs": [job("A", 0, 2), job("B", 1, 1), job("C", 2, 5, 3), job("D", 4, 3, 3)]},
        {"machines": [machine("B", [(0, 10)]), machine("A", [(4, 6)])],
         "jobs": [job("F", 0, 9), job("W", 1, 1, 1), job("Q", 5, 2, 3), job("H", 5, 2, 3)]},
        {"machines": [machine("A", [(0, 1)]), machine("B", [(3, 6)])], "jobs": []},
    ]
    for seed in (0, 1, 55, 96, 144, 301):
        rng = random.Random(seed)
        chosen = [machine(name, [(offset, offset + rng.randrange(1, 5)), (12, 14)])
                  for offset, name in enumerate(("Z", "L", "D"))]
        hand.append({"machines": chosen, "jobs": [],
                     "generator": {"seed": seed, "jobs": 15, "window": 13, "maximum": 10}})
    for scenario in hand:
        result = command(folder, scenario)
        assert result == oracle(scenario), (scenario, result)
        check_invariants(scenario, result)
        if "generator" in scenario:
            assert command(folder, scenario) == result
    tick = 900_000_000
    sparse = {"machines": [machine("A", [(tick + 2, tick + 8)])],
              "jobs": [job("J", tick, 3)]}
    expected = {"finished_at": tick + 9, "events": [[tick, "arrive", "J"], [tick, "start", "J", "A"],
                [tick + 2, "down", "A"], [tick + 8, "up", "A"], [tick + 9, "finish", "J", "A"]]}
    assert command(folder, sparse) == expected


if __name__ == "__main__":
    with TemporaryDirectory() as temp:
        folder = Path(temp)
        regression(folder)
        if sys.argv[1] == "accept":
            accept(folder)
