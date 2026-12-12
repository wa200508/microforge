from dataclasses import dataclass
from heapq import heappop, heappush
from itertools import count


@dataclass(frozen=True)
class Job:
    key: str
    payload: dict


class Queue:
    def __init__(self):
        self.heap = []
        self.sequence = count()
        self.scheduled = {}

    def put(self, job, at):
        entry = (at, next(self.sequence), job)
        self.scheduled[job.key] = entry
        heappush(self.heap, entry)

    def cancel(self, key):
        return self.scheduled.pop(key, None) is not None

    def drain(self, now):
        ready = []
        while self.heap and self.heap[0][0] <= now:
            entry = heappop(self.heap)
            job = entry[2]
            if job.key not in self.scheduled:
                continue
            self.scheduled.pop(job.key)
            ready.append(job)
        return ready
