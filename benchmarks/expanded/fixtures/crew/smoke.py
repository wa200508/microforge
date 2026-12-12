from pathlib import Path
from tempfile import TemporaryDirectory

from runner import WorkResult, advance
from scheduler import Scheduler

with TemporaryDirectory() as directory:
    path = Path(directory) / "crew.db"
    scheduler = Scheduler(path, {"rig": 1})
    scheduler.add("setup", resources={"rig": 1})
    scheduler.add("scan", dependencies=("setup",), resources={"rig": 1}, priority=8)
    order = []
    tasks = {name: lambda step=name: order.append(step) for name in ("setup", "scan")}
    assert advance(scheduler, "one", tasks) == WorkResult("setup", True)
    assert advance(Scheduler(path, {"rig": 1}), "two", tasks) == WorkResult("scan", True)
    assert order == ["setup", "scan"]
