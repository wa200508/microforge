from bridge import convert

start = {
    "id": "plate-123", "at": 946684799, "mode": "detail",
    "cells": [[None, 0, "fault"], [8, 16, -8]],
}
answer = convert("south", start)
assert answer == {
    "data": {"plate": "P#123", "tick": -2, "profile": 2, "scan": [[-1, "!"], [2, 0], [1, "?"]]},
    "loss": [],
}
assert convert("north", answer["data"]) == {"data": start, "loss": []}
