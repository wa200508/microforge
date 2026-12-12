def drain(source, send, limit=10):
    stats = {"sent": 0}
    while (message := source.get()) is not None:
        send(message)
        stats["sent"] += 1
    return stats
