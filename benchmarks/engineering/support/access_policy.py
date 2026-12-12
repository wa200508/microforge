import csv
import io
import sys
from unittest.mock import patch

import exports
import filters

rows = [
    {"key": "1", "title": 'first, "quoted"', "workspace": "a", "owner": "me"},
    {"key": "2", "title": "published\nentry", "workspace": "a", "owner": "you", "published": True},
    {"key": "3", "title": "private", "workspace": "a", "owner": "you"},
    {"key": "4", "title": "deleted", "workspace": "a", "owner": "me", "deleted": True},
    {"key": "5", "title": "other workspace", "workspace": "b", "owner": "me", "published": True},
]
actor = {"workspace": "a", "id": "me"}


def exported(user):
    return list(csv.reader(io.StringIO(exports.export_csv(iter(rows), user))))


if sys.argv[1] == "regression":
    for user, indices in ((actor, (0, 1)), (actor | {"admin": True}, (0, 1, 2)),
                          (actor | {"id": "third"}, (1,))):
        assert filters.browse(iter(rows), user) == [rows[i]["key"] for i in indices]
        assert exported(user) == [["key", "title"]] + [[rows[i]["key"], rows[i]["title"]] for i in indices]
    assert exported(actor | {"workspace": "empty"}) == [["key", "title"]]
else:
    import policy

    assert [policy.can_view(row, actor) for row in rows] == [True, True, False, False, False]
    # Substitution proves both existing entry points use the shared decision.
    with patch.object(policy, "can_view", side_effect=lambda row, user: row["key"] == "3") as decision:
        assert filters.browse(iter(rows), actor) == ["3"]
        assert exported(actor) == [["key", "title"], ["3", "private"]]
        assert decision.call_count == 2 * len(rows)
