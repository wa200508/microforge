from yard import simulate


machines = [{"id": "A", "outages": []}]
jobs = [{"id": "J", "arrival": 2, "duration": 3, "priority": 1}]
assert simulate(machines, jobs) == {
    "events": [[2, "arrive", "J"], [2, "start", "J", "A"], [5, "finish", "J", "A"]],
    "finished_at": 5,
}
machines[0]["outages"] = [[3, 5]]
assert simulate(machines, jobs) == {
    "events": [[2, "arrive", "J"], [2, "start", "J", "A"], [3, "down", "A"], [5, "up", "A"], [7, "finish", "J", "A"]],
    "finished_at": 7,
}
