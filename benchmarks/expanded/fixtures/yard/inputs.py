"""Validate scenario inputs and materialize optional seeded jobs."""
from random import Random


def integer(value, lower, upper):
    return type(value) is int and lower <= value <= upper


def identifier(value):
    return isinstance(value, str) and value and len(value) <= 40 and value.isascii() and value.isalnum()


def materialize(spec):
    if not isinstance(spec, dict) or not {"machines", "jobs"} <= spec.keys() <= {"machines", "jobs", "generator"}:
        raise ValueError("Expected machines and jobs")
    machines, jobs = spec["machines"], spec["jobs"]
    if not isinstance(machines, list) or not 1 <= len(machines) <= 50 or not isinstance(jobs, list):
        raise ValueError("Invalid machine or job list")
    machine_ids = set()
    for machine in machines:
        if (not isinstance(machine, dict) or machine.keys() != {"id", "outages"}
                or not identifier(machine["id"]) or machine["id"] in machine_ids
                or not isinstance(machine["outages"], list)):
            raise ValueError("Invalid machine")
        machine_ids.add(machine["id"])
        previous = -1
        for outage in machine["outages"]:
            if (not isinstance(outage, list) or len(outage) != 2
                    or not all(integer(tick, 0, 10**9) for tick in outage)
                    or not previous < outage[0] < outage[1]):
                raise ValueError("Overlapping, adjacent, or invalid outage")
            previous = outage[1]
    all_jobs = list(jobs)
    if "generator" in spec:
        generated = spec["generator"]
        bounds = {"seed": (0, 2**32 - 1), "jobs": (0, 500), "window": (0, 100), "maximum": (1, 40)}
        if (not isinstance(generated, dict) or generated.keys() != bounds.keys()
                or not all(integer(generated[key], *limits) for key, limits in bounds.items())):
            raise ValueError("Invalid generator")
        rng = Random(generated["seed"])
        for index in range(generated["jobs"]):
            all_jobs.append({"id": f"G{index:03}", "arrival": rng.randint(0, generated["window"]),
                             "duration": rng.randint(1, generated["maximum"]), "priority": rng.randrange(4)})
    ids = set()
    for job in all_jobs:
        if (not isinstance(job, dict) or job.keys() != {"id", "arrival", "duration", "priority"}
                or not identifier(job["id"]) or job["id"] in ids
                or not integer(job["arrival"], 0, 10**9)
                or not integer(job["duration"], 1, 10000)
                or not integer(job["priority"], 0, 3)):
            raise ValueError("Invalid job")
        ids.add(job["id"])
    return machines, all_jobs
