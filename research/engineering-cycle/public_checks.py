"""Reduced local checks, maintained separately from the acceptance judges."""
import json
import subprocess
import sys
from math import hypot, isclose
from pathlib import Path
from tempfile import TemporaryDirectory


def port_buckets():
    from buckets import bucketize

    assert bucketize([{"ts": 0, "series": "x", "delta": 7},
                      {"ts": -1, "series": "a", "delta": -2},
                      {"ts": 1, "series": "x", "delta": 1}], 2) == [
        [-2, [["a", -2]]], [0, [["x", 8]]]
    ], "check negative bins and within-bucket accumulation"


def earth_models():
    import track

    probes = {name: [hypot(*convert(lat, 20)) for lat in (0, 90)]
              for name, convert in (("track.w", track.w), ("track.z", track.z))}
    output = Path("diagnosis.json")
    assert output.is_file(), f"Missing diagnosis.json. Equator and pole norms from the source: {probes}"
    diagnosis = json.loads(output.read_text(encoding="utf-8"))
    for name, actual in probes.items():
        dimensions = diagnosis["models"][name]
        reported = [dimensions["equator_radius_m"], dimensions["pole_radius_m"]]
        assert all(isclose(a, b, rel_tol=1e-9) for a, b in zip(actual, reported)), (
            f"{name} equator and pole norms from the existing conversion are {actual}"
        )


def access_policy():
    from filters import browse
    from policy import can_view

    owner = {"id": "me", "workspace": "A"}
    item = {"key": "1", "workspace": "A", "owner": "me", "published": False}
    assert can_view(item, owner) is True
    assert can_view(item | {"deleted": True}, owner) is False
    assert browse(iter([item]), owner) == ["1"]


def lease_api():
    from leasev2 import Pool
    from worker import drain

    delivered = []
    stats = drain(Pool(["alpha", "beta"]), delivered.append, limit=1)
    assert delivered == ["alpha", "beta"]
    assert stats == {"sent": 2, "retried": 0, "stale": 0}


def sqlite_store():
    script = """
    const {open} = require('./counters.cjs');
    const assert = require('node:assert/strict');
    const path = process.argv[1];
    const first = open(path);
    first.apply([{key: 'lake', delta: 11}]);
    first.close();
    const next = open(path);
    assert.equal(next.get('lake'), 11, 'counts must survive closing and reopening');
    next.close();
    """
    with TemporaryDirectory() as temp:
        subprocess.run(["node", "-e", script, str(Path(temp) / "data.sqlite")], check=True)


def release_history():
    from assemble import assemble

    with TemporaryDirectory() as temp:
        repo = Path(temp)

        def git(*args):
            return subprocess.run(["git", "-C", temp, *args], capture_output=True, text=True,
                                  check=True).stdout.strip()

        git("init", "-b", "main")
        git("config", "user.name", "Public check")
        git("config", "user.email", "test@example.invalid")
        git("config", "commit.gpgsign", "false")
        git("config", "tag.gpgsign", "false")
        git("commit", "--allow-empty", "-m", "Base")
        git("branch", "release/1.4")
        git("tag", "v1.4.0")
        git("switch", "-c", "hotfix/rounding")
        (repo / "scale.txt").write_text("fixed\n", encoding="utf-8")
        git("add", "scale.txt")
        git("commit", "-m", "Apply fix")
        git("switch", "main")
        assemble(repo)
        assert git("cat-file", "-t", "v1.4.1") == "tag"
        assert git("show", "v1.4.1:scale.txt") == "fixed"
        assert git("branch", "--show-current") == "main"


def checkpoint_upgrade():
    with TemporaryDirectory() as temp:
        file = Path(temp) / "state.json"
        file.write_text('{"completed":["first"]}', encoding="utf-8")
        result = subprocess.run([sys.executable, "cli.py", str(file), "--mark", "second"],
                                check=True, text=True, capture_output=True)
        assert json.loads(result.stdout) == ["first", "second"], "preserve CLI result shape"
        assert json.loads(file.read_bytes())["version"] == 2, "write the upgraded format"


CHECKS = {
    "port-buckets": port_buckets,
    "earth-models": earth_models,
    "access-policy": access_policy,
    "lease-api": lease_api,
    "sqlite-store": sqlite_store,
    "release-history": release_history,
    "checkpoint-upgrade": checkpoint_upgrade,
}
if __name__ == "__main__":
    CHECKS[sys.argv[1]]()
