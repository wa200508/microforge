import json


def reply(path, old, new):
    return {"text": json.dumps([{"path": path, "old": old, "new": new}])}
