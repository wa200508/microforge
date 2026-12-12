"""Public diagnostics for preserving interfaces, state, and local Git history."""
import json
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch


def diagnostic(kind, **details):
    print("MICROFORGE_DIAGNOSTIC " + json.dumps({"kind": kind, **details}), flush=True)


def partial_refunds():
    from api import dispatch
    from shop import Shop

    shop = Shop({"tile": 2}, {"tile": 80})

    def send(action, **fields):
        return dispatch(shop, {"action": action, "id": "9", **fields})

    send("open", customer="public", lines={"tile": 1})
    send("reserve")
    send("charge", key="sale")
    send("ship")
    expected = {"refunded": 80}
    for stage in ("first refund", "retry of the identical refund"):
        order = shop.orders.get("9")
        prior_balance = shop.ledger.balance("9")
        prior_entry = shop.ledger.by_key.get("return")
        try:
            actual = send("refund", key="return", cents=80)
        except (ValueError, KeyError, TypeError, AttributeError) as exc:
            raise AssertionError(
                f"{stage} should succeed. Existing state: status={order.status}, charged={order.charged}, "
                f"ledger balance={prior_balance}, key 'return'={prior_entry!r}. "
                f"Refund amount=80. Got {type(exc).__name__}: {exc}"
            ) from None
        if type(actual) is int and actual == expected["refunded"]:
            diagnostic("wrap_return_value", path="api.py", function="dispatch",
                       callee="shop.refund", field="refunded")
        assert actual == expected, f"{stage} response expected {expected!r}, got {actual!r}"
        balance = shop.ledger.balance("9")
        assert balance == 0, f"balance must stay at 0 after refund and retry, got {balance!r}"


def checkpoint_upgrade():
    import checkpoint

    def cli(*args):
        command = [sys.executable, "cli.py", str(file), *args]
        call = subprocess.run(command, text=True, capture_output=True)
        assert call.returncode == 0, (
            f"Preserve the CLI argument contract. {command[1:]!r} exited {call.returncode}.\n"
            f"stdout: {call.stdout}\nstderr: {call.stderr}"
        )
        return json.loads(call.stdout)

    with TemporaryDirectory() as temp:
        file = Path(temp) / "state.json"
        original = '{"completed":["previous","previous"]}'
        file.write_text(original, encoding="utf-8")
        actual = cli()
        assert actual == ["previous"], f"read-only CLI should preserve order and remove duplicates, got {actual!r}"
        assert file.read_text(encoding="utf-8") == original, "read-only CLI changed the checkpoint"
        actual = cli("--mark", "next")
        assert actual == ["previous", "next"], f"--mark JOB should still print a list, got {actual!r}"
        expected = {"version": 2, "jobs": {"previous": "done", "next": "done"}}
        disk = json.loads(file.read_bytes())
        assert disk == expected, f"on-disk v2 checkpoint expected {expected!r}, got {disk!r}"

        prior = file.read_bytes()
        with patch("os.replace", side_effect=OSError("replace failed")) as replace:
            try:
                checkpoint.mark(file, "subsequent")
            except OSError:
                pass
            else:
                raise AssertionError("mark must atomically replace the destination and propagate replacement errors")
            staged, destination = map(Path, replace.call_args.args[:2])
            assert destination == file and staged.parent == file.parent, (
                "The replace source must be the staged file and the destination the existing checkpoint"
            )
        assert file.read_bytes() == prior and list(Path(temp).iterdir()) == [file]


def lease_api():
    from leasev2 import Pool, StaleLease
    from worker import drain

    class ObservedPool(Pool):
        def __init__(self):
            super().__init__(["ready", "retry", "lost"], stale_at_ack=(2,))
            self.batches = []

        def acquire(self, *, limit):
            items = super().acquire(limit=limit)
            self.batches.append([item.payload for item in items])
            return items

    sent = []
    pool = ObservedPool()

    def send(payload):
        sent.append(payload)
        if payload == "retry":
            raise OSError("send failed")

    try:
        stats = drain(pool, send, limit=1)
    except (AttributeError, NameError, OSError, TypeError) as exc:
        if isinstance(exc, (AttributeError, TypeError)) and not pool.batches:
            diagnostic("use_injected_dependency", path="worker.py", function="drain",
                       parameter="source", method="acquire")
        raise AssertionError(
            f"The supplied Pool uses leasev2.StaleLease for lease loss. "
            f"Observed acquire batches={pool.batches!r}, attempted deliveries={sent!r}. "
            f"Drain raised {type(exc).__name__}: {exc}"
        ) from None
    if len(pool.batches) == 1:
        diagnostic("exhaust_batches", path="worker.py", function="drain", acquire="acquire")
    if not pool.batches:
        diagnostic("use_injected_dependency", path="worker.py", function="drain",
                   parameter="source", method="acquire")
    assert pool.batches == [["ready"], ["retry"], ["lost"], []], (
        f"Drain must acquire until an empty batch. Observed batches={pool.batches!r}, deliveries={sent!r}"
    )
    assert sent == ["ready", "retry", "lost"], f"Observed delivery attempts={sent!r}"
    expected = {"sent": 1, "retried": 1, "stale": 1}
    assert stats == expected, f"Expected {expected!r}, got {stats!r}"

    class FailingAck(Pool):
        def ack(self, lease):
            raise OSError("ack failed")

    def lose_during_send(_payload):
        raise StaleLease("send failed")

    for source, deliver, error, origin in (
        (FailingAck(["ack"]), lambda payload: None, OSError, "ack"),
        (Pool(["send"]), lose_during_send, StaleLease, "send"),
    ):
        try:
            drain(source, deliver)
        except error:
            continue
        diagnostic("scope_exception_handlers", path="worker.py", function="drain",
                   calls=["send", "ack"], exceptions=["OSError", "StaleLease"])
        raise AssertionError(f"{error.__name__} from {origin} must propagate")


def sqlite_store():
    script = """
    const assert = require('node:assert/strict');
    const { join } = require('node:path');
    const { DatabaseSync } = require('node:sqlite');
    const { open } = require('./counters.cjs');
    const key = "pilot's counter";
    function withStore(file, check) {
      const store = open(file);
      try { check(store); } finally { store.close(); }
    }
    function probe(name, check) {
      try { check(join(process.argv[1], `${name}.sqlite`)); }
      catch (error) {
        const message = String(error.message).replace(/\\s+/g, ' ').slice(0, 360);
        console.log(`${name}: ${error.name}: ${message}`);
        process.exitCode = 1;
      }
    }
    probe('accumulation', file => withStore(file, store => {
      store.apply([{key, delta: 8}, {key, delta: -3}]);
      assert.equal(store.get(key), 5, 'apply must add every delta when the key repeats');
    }));
    probe('validation', file => withStore(file, store => {
      assert.throws(() => store.apply([{key: '', delta: 1}]), TypeError, 'empty key must fail');
      assert.throws(() => store.apply([{key, delta: 2 ** 53}]), TypeError, 'unsafe integer must fail');
    }));
    probe('atomicity', file => withStore(file, store => {
      store.apply([{key, delta: 8}]);
      assert.throws(() => store.apply([{key, delta: 90}, {key: 'overflow', delta: 2 ** 53}]), TypeError);
      assert.equal(store.get(key), 8, 'a rejected batch must roll back the earlier write');
    }));
    probe('storage-error', file => withStore(file, store => {
      store.apply([{key, delta: 8}]);
      const setup = new DatabaseSync(file);
      try {
        setup.exec(`CREATE TRIGGER reject_sample BEFORE INSERT ON counters
                    WHEN NEW.key = 'sample' BEGIN SELECT RAISE(ABORT, 'write refused'); END`);
      } finally { setup.close(); }
      assert.throws(() => store.apply([{key, delta: 7}, {key: 'sample', delta: 1}]), /write refused/);
      assert.equal(store.get(key), 8, 'a storage error must roll back the earlier write');
    }));
    probe('durability', file => {
      withStore(file, store => store.apply([{key, delta: 8}]));
      withStore(file, store => {
        assert.equal(store.get(key), 8, 'counts must survive reopening the database');
        assert.equal(store.get('absent'), 0, 'missing keys read as zero');
      });
    });
    """
    with TemporaryDirectory() as temp:
        call = subprocess.run(["node", "--disable-warning=ExperimentalWarning", "-e", script, temp],
                              capture_output=True, text=True)
        if call.returncode:
            summary = call.stdout.strip() or call.stderr[-750:].strip()
            hints = []
            if "Cannot call constructor without `new`" in summary:
                hints.append("DatabaseSync is a constructor. Create the connection with new.")
            if "Unknown named parameter '0'" in summary:
                hints.append("Statement.run takes positional bind values as separate arguments, not one array.")
            if ".transaction is not a function" in summary:
                hints.append("DatabaseSync supports BEGIN, COMMIT and ROLLBACK through exec. "
                             "Place batch writes inside that explicit transaction.")
            if any(detail in summary for detail in (".get is not a function", ".run is not a function",
                                                    "NOT NULL constraint")):
                hints.append("DatabaseSync.exec accepts only SQL. Bind data on a prepared statement with get or run.")
            if "unsafe integer must fail" in summary:
                hints.append("Number.isSafeInteger checks both integrality and the safe numeric range.")
            raise AssertionError("\n".join([summary, *hints]))


def release_history():
    from assemble import assemble

    with TemporaryDirectory() as temp:
        repo = Path(temp)

        def git(*args):
            result = subprocess.run(["git", "-C", temp, *args], capture_output=True, text=True, check=True)
            return result.stdout.strip()

        def commit(path, text):
            (repo / path).write_bytes(text.encode())
            git("add", path)
            git("commit", "-m", path)
            return git("rev-parse", "HEAD")

        git("init", "-b", "main")
        git("config", "user.name", "Public check")
        git("config", "user.email", "test@example.invalid")
        git("config", "commit.gpgsign", "false")
        git("config", "tag.gpgsign", "false")
        git("config", "core.hooksPath", str(repo / "no-hooks"))
        base = commit("counter.txt", "truncate\n")
        main = commit("main.txt", "unreleased\n")
        git("switch", "-c", "release/1.4", base)
        release = commit("release.txt", "released\n")
        git("tag", "v1.4.0")
        git("switch", "-c", "hotfix/rounding", base)
        fix = commit("counter.txt", "round\n")
        git("switch", "main")
        try:
            assemble(repo)
        except subprocess.CalledProcessError:
            diagnostic("linear_git_backport", path="assemble.py", function="assemble")
            raise
        updated = git("rev-parse", "release/1.4")
        assert updated != release, "advance the existing release/1.4 branch"
        parents = git("rev-list", "--parents", "-n", "1", updated).split()[1:]
        if parents != [release]:
            diagnostic("linear_git_backport", path="assemble.py", function="assemble")
        assert parents == [release], (
            "release/1.4 must receive exactly one commit atop its old tip"
        )
        assert git("show", f"{updated}:counter.txt") == "round"
        assert git("cat-file", "-t", "v1.4.1") == "tag"
        assert git("rev-parse", "v1.4.1^{}") == updated
        assert git("rev-parse", "main") == main
        assert git("rev-parse", "hotfix/rounding") == fix
        assert git("rev-parse", "v1.4.0^{}") == release
        assert git("branch", "--show-current") == "main"
        assert not git("status", "--porcelain")


CHECKS = {"partial-refunds": partial_refunds, "checkpoint-upgrade": checkpoint_upgrade,
          "release-history": release_history, "lease-api": lease_api, "sqlite-store": sqlite_store}
if __name__ == "__main__":
    CHECKS[sys.argv[1]]()
