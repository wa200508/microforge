import sys

from jobs import Job, Queue

queue = Queue()
first = Job("same", {"version": 1})
second = Job("same", {"version": 2})
other = Job("other", {})

if sys.argv[1] == "regression":
    queue.put(first, 5)
    queue.put(other, 5)
    assert queue.drain(4) == []
    assert queue.drain(5) == [first, other]
    queue.put(other, 5)
    assert queue.cancel("other") and not queue.cancel("other")
    assert queue.drain(5) == []
else:
    queue.put(first, 1)
    queue.put(second, 9)
    queue.put(other, 4)
    assert queue.drain(4) == [other]
    assert queue.drain(9) == [second]
    queue.put(first, 14)
    assert queue.cancel("same")
    queue.put(second, 14)
    assert queue.drain(14) == [second] and queue.drain(99) == []
    queue.put(first, 22)
    queue.put(second, 20)
    assert queue.drain(20) == [second] and queue.drain(22) == []
