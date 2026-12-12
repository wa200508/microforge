import json
from pathlib import Path


def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def save(path, state):
    Path(path).write_text(json.dumps(state), encoding="utf-8")


def mark(path, job):
    state = load(path)
    state["completed"].append(job)
    save(path, state)
    return state["completed"]
