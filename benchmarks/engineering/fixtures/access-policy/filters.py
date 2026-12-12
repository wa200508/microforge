def browse(rows, actor):
    visible = []
    for row in rows:
        if row["workspace"] != actor["workspace"] or row.get("deleted", False):
            continue
        if actor.get("admin") or row["owner"] == actor["id"] or row.get("published"):
            visible.append(row["key"])
    return visible
