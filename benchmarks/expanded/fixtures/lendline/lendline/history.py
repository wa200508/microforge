from collections import Counter
from datetime import datetime, timezone

from .types import DeskError, rendered


def timeline(db, start=None, stop=None):
    if start is not None and stop is not None and start > stop:
        raise DeskError("start after stop")
    rows = db.execute(
        """SELECT id, at, command FROM receipts WHERE (? IS NULL OR at >= ?) AND (? IS NULL OR at <= ?)
           ORDER BY at, id""",
        (start, start, stop, stop),
    )
    return [{"id": row["id"], "time": rendered(row["at"]), "kind": row["command"]} for row in rows]


def by_day(db):
    counts = {}
    for row in db.execute("SELECT at, command FROM receipts ORDER BY at, id"):
        date = datetime.fromtimestamp(row["at"], timezone.utc).date().isoformat()
        counts.setdefault(date, Counter()).update([row["command"]])
    return [{"date": date, "total": sum(days.values()), "counts": dict(sorted(days.items()))}
            for date, days in sorted(counts.items())]


def queue_duration(db):
    rows = db.execute(
        """SELECT requests.id, requests.entered, requests.item_id, MIN(outbox.at) AS offered
           FROM requests JOIN outbox ON outbox.subject = requests.id AND outbox.topic = 'held'
           GROUP BY requests.id ORDER BY requests.item_id, requests.id"""
    )
    buckets = {}
    for row in rows:
        buckets.setdefault(row["item_id"], []).append(row["offered"] - row["entered"])
    result = []
    for item_id, values in sorted(buckets.items()):
        ordered = sorted(values)
        mid = len(ordered) // 2
        median = ordered[mid] if len(ordered) % 2 else (ordered[mid - 1] + ordered[mid]) / 2
        result.append({"item": item_id, "count": len(ordered), "min_seconds": ordered[0],
                       "median_seconds": median, "max_seconds": ordered[-1]})
    return result


def usage(db, start, stop):
    if start >= stop:
        raise DeskError("empty usage interval")
    rows = db.execute(
        """SELECT copies.item_id, loans.issued, loans.ended
           FROM loans JOIN copies ON loans.copy_id = copies.id
           WHERE loans.issued < ? AND (loans.ended IS NULL OR loans.ended > ?)
           ORDER BY copies.item_id, loans.issued, loans.id""",
        (stop, start),
    )
    counters = {}
    for row in rows:
        # Unreturned loans are active through the report boundary.
        lower = max(start, row["issued"])
        upper = min(stop, row["ended"]) if row["ended"] is not None else stop
        counters.setdefault(row["item_id"], Counter()).update({"seconds": upper - lower, "loans": 1})
    return [{"item": item_id, "occupied_seconds": data["seconds"], "intersecting_loans": data["loans"]}
            for item_id, data in sorted(counters.items())]
