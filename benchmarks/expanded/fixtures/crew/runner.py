"""An existing worker loop for the local laboratory queue."""
from dataclasses import dataclass


@dataclass(frozen=True)
class WorkResult:
    id: str
    success: bool


def advance(scheduler, worker, tasks):
    """Run one eligible job. An idle worker returns None."""
    claimed = scheduler.claim(worker)
    if claimed is None:
        return None
    succeeded = True
    try:
        tasks[claimed["id"]]()
    except Exception:
        succeeded = False
    scheduler.finish(worker, claimed["lease"], success=succeeded)
    return WorkResult(claimed["id"], succeeded)
