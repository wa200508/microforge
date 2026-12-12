import csv
import io


def export_csv(rows, actor):
    stream = io.StringIO(newline="")
    writer = csv.writer(stream)
    writer.writerow(["key", "title"])
    for row in rows:
        if row.get("deleted", False) or actor["workspace"] != row["workspace"]:
            continue
        if not (row.get("published") or actor["id"] == row["owner"] or actor.get("admin")):
            continue
        writer.writerow([row["key"], row["title"]])
    return stream.getvalue()
