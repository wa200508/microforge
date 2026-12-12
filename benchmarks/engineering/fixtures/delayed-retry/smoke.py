from jobs import Job, Queue

queue = Queue()
queue.put(Job("upload", {"version": 1}), 10)
queue.put(Job("upload", {"version": 2}), 20)
assert queue.drain(10) == [], "superseded jobs must not run at their original deadline"
assert queue.drain(20) == [Job("upload", {"version": 2})]
