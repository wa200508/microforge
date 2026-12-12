"""Check queue semantics with barriers, durable restart and independent instances."""

import argparse
import hashlib
import json
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Barrier

FIXTURES = {'REQUIREMENTS.md': '60b4eb6eb2c6a7b65b7a4bf5b0c29bfa2a55f987592ca54f216a3498b78d1af3', 'runner.py': '1f1948b86d8787a18a0fb640719ce9abcbe7c861c5420002472c37c5b4604585', 'smoke.py': '01c25434605d2a452f0e5a392f329e69be8e4c1eb01f56fe68545241621e1df8'}


def expect_invalid(function, *args, **kwargs):
    try:
        function(*args, **kwargs)
    except ValueError:
        return
    raise AssertionError("invalid operation accepted")


def concurrent(path, Scheduler):
    limits = {"beam": 2, "bench": 1}
    queue = Scheduler(path, limits)
    queue.add("big", resources={"beam": 2, "bench": 1}, priority=10)
    queue.add("small-a", resources={"beam": 1}, priority=8)
    queue.add("small-b", resources={"beam": 1}, priority=8)
    queue.add("independent", priority=-4)
    queue.add("dependent", dependencies=("big",), priority=12)
    gate = Barrier(6)

    def claim(number):
        worker = f"w-{number}"
        local = Scheduler(path, limits)
        gate.wait(timeout=10)
        return worker, local.claim(worker)

    with ThreadPoolExecutor(max_workers=6) as pool:
        assignments = [(worker, value) for worker, value in pool.map(claim, range(6)) if value]
    assert len(assignments) == 2
    claims = {value["id"]: (worker, value["lease"]) for worker, value in assignments}

    assert claims.keys() == {"big", "independent"}, "concurrent claims exceeded capacity or missed independent work"
    assert queue.inspect()["dependent"]["state"] == "pending"
    worker, lease = claims["big"]
    expect_invalid(queue.finish, "not-owner", lease, success=True)
    assert queue.cancel("big") is True and queue.cancel("big") is False
    assert queue.inspect()["big"] == {"state": "cancelling", "attempts": 1, "worker": worker}
    assert queue.inspect()["dependent"]["state"] == "blocked"
    assert queue.claim(worker) is None, "in-flight cancellation must keep resources"
    queue.finish(worker, lease, success=True)
    assert queue.inspect()["big"]["state"] == "cancelled"
    assert queue.claim("w-extra")["id"] == "small-a"
    assert queue.claim("w-extra")["id"] == "small-b"
    assert queue.claim("w-extra") is None


def replays(path, Scheduler):
    limits = {"rig": 1}
    queue = Scheduler(path, limits)
    queue.add("job", resources={"rig": 1}, max_attempts=2)
    queue.add("child", dependencies=("job",))
    queue.add("grandchild", dependencies=("child",))
    proc = subprocess.run([
        sys.executable, "-c", "import json,sys; from scheduler import Scheduler; "
        "print(json.dumps(Scheduler(sys.argv[1], {'rig':1}).claim('departed')))", str(path),
    ], capture_output=True, text=True, timeout=10)
    assert proc.returncode == 0 and not proc.stderr
    abandoned = json.loads(proc.stdout)
    assert abandoned["id"] == "job" and abandoned["attempt"] == 1
    queue = Scheduler(path, limits)
    assert queue.claim("other") is None
    queue.recover()
    expect_invalid(queue.finish, "departed", abandoned["lease"], success=True)
    second = queue.claim("other")
    assert second["id"] == "job" and second["attempt"] == 2 and second["lease"] != abandoned["lease"]
    queue.finish("other", second["lease"], success=False)
    state = Scheduler(path, limits).inspect()
    assert {name: row["state"] for name, row in state.items()} == {
        "job": "failed", "child": "blocked", "grandchild": "blocked",
    }

    queue.add("hold", resources={"rig": 1}, max_attempts=3)
    current = queue.claim("other")
    assert current["id"] == "hold"
    queue.cancel("hold")
    queue.recover()
    expect_invalid(queue.finish, "other", current["lease"], success=True)
    assert queue.inspect()["hold"]["state"] == "cancelled"
    queue.recover()
    assert queue.inspect()["hold"]["attempts"] == 1


def capacity_and_retries(path, Scheduler):
    limits = {"beam": 4, "other": 2}
    queue = Scheduler(path, limits)
    queue.add("hold-top", resources={"beam": 3}, priority=10)
    queue.add("more", resources={"beam": 2}, priority=9)
    queue.add("filler", resources={"beam": 1}, priority=8, max_attempts=2)
    a = queue.claim("a")
    b = queue.claim("b")
    assert (a["id"], b["id"]) == ("hold-top", "filler")
    queue.finish("b", b["lease"], success=False)
    retry = queue.claim("b")
    assert retry["attempt"] == 2 and retry["id"] == "filler"
    assert queue.claim("c") is None
    queue.finish("b", retry["lease"], success=True)
    assert queue.claim("c") is None
    queue.finish("a", a["lease"], success=True)
    assert queue.claim("c")["id"] == "more"
    before = queue.inspect()
    expect_invalid(queue.add, "cycle", dependencies=("cycle",))
    expect_invalid(queue.add, "typo", dependencies=("missing",))
    expect_invalid(queue.add, "bound", resources={"beam": 5})
    expect_invalid(queue.add, "boolean", priority=True)
    expect_invalid(Scheduler, path, {"beam": 3, "other": 2})
    assert queue.inspect() == before


def regression():
    for name, checksum in FIXTURES.items():
        assert hashlib.sha256(Path(name).read_bytes()).hexdigest() == checksum, f"Fixture changed: {name}"
    from runner import WorkResult
    assert WorkResult("a", True).success


def accept():
    from scheduler import Scheduler

    with TemporaryDirectory() as directory:
        root = Path(directory)
        concurrent(root / "tasks.sqlite", Scheduler)
        replays(root / "restart.sqlite", Scheduler)
        capacity_and_retries(root / "capacity.sqlite", Scheduler)
    print("Crew acceptance passed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("regression", "accept"))
    if parser.parse_args().mode == "accept":
        accept()
    else:
        regression()
