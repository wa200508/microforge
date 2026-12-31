import json
import sys
import unittest
from microforge import feedback_edits
from microforge.agent import Budget, run
from microforge.backend import Replay


class RecipeTests(unittest.TestCase):
    def test_adaptive_extracts_a_named_loop_predicate_without_inference(self):
        files = {
            "left.py": (b"def select(items, minimum):\n    found = []\n    for item in items:\n"
                        b"        if item < minimum:\n            continue\n"
                        b"        found.append(item)\n    return found\n", 0o644),
            "right.py": (b"def score(items, minimum):\n    total = 0\n    for item in items:\n"
                         b"        if item >= minimum:\n            total += item\n"
                         b"    return total\n", 0o644),
        }
        command = [sys.executable, "-c",
                   "from left import select; from right import score; from threshold import allow; "
                   "assert allow(2, 2) and not allow(1, 2); "
                   "assert select([1, 2, 3], 2) == [2, 3] and score([1, 2, 3], 2) == 5"]
        result = run(files, "Extract the admission rule into threshold.py as allow(item, minimum). "
                     "Use it in left.select and right.score.", Replay([]), command, strategy="adaptive")
        self.assertEqual(result.status, "passed")
        self.assertEqual(result.preflight["refactor"], "passed")
        self.assertEqual(result.events, [])
        self.assertEqual(set(result.changed), set(files) | {"threshold.py"})

    def test_scaffold_compiles_local_git_operations_with_repository_scope(self):
        recipe = {"git_workflow": {"path": "prepare.py", "function": "prepare", "repo_argument": "repo",
                                  "operations": [["switch", "stable"], ["cherry-pick", "fix"],
                                                 ["tag", "v3.0.1", "Release"], ["switch", "main"]]}}
        original = {"prepare.py": (b"RELEASE_SERIES = '3.0'\n\ndef prepare(repo):\n    raise NotImplementedError\n"
                                   b"\ndef status():\n    return RELEASE_SERIES\n", 0o644)}
        result = run(original, "Prepare a Git release using subprocess.", Replay([{"text": json.dumps(recipe)}]),
                     strategy="scaffold")
        self.assertEqual(result.status, "unchecked")
        code = result.changed["prepare.py"][0].decode()
        self.assertEqual(code.count('["git", "-C", str(repo)'), 4)
        self.assertIn("'tag', '-a', 'v3.0.1', '-m', 'Release'", code)
        self.assertTrue(code.startswith("RELEASE_SERIES = '3.0'\n"))
        self.assertTrue(code.endswith("def status():\n    return RELEASE_SERIES\n"))
        recipe["git_workflow"]["operations"] = [["push", "main"]]
        refused = run(original, "Prepare a Git release using subprocess.",
                      Replay([{"text": json.dumps(recipe)}]), strategy="scaffold", budget=Budget(attempts=1))
        self.assertFalse(refused.patch)

    def test_declarative_switches_to_editing_after_a_repeated_failed_recipe(self):
        workflow = {"git_workflow": {"path": "release.py", "function": "release", "repo_argument": "root",
                                     "operations": [["switch", "stable"]]}}
        stale = {"text": json.dumps(workflow), "output_tokens": 32}
        edit = {"text": ("<<<PYTHON release.py:release>>>\ndef release(root):\n    import subprocess\n"
                         "    subprocess.run(['git', '-C', str(root), 'switch', 'main'], check=True)\n<<<END>>>")}
        command = [sys.executable, "-c", """
from unittest.mock import patch
from release import release
with patch('subprocess.run') as git:
    release('.')
    git.assert_called_once_with(['git', '-C', '.', 'switch', 'main'], check=True)
"""]
        result = run({}, "Finish with main using Git via subprocess.", Replay([stale, stale, edit]), command,
                     strategy="declarative")
        self.assertEqual([event["phase"] for event in result.events], ["bind_recipe", "bind_recipe", "edit"])
        self.assertEqual(result.status, "passed")

    def test_scaffold_atomic_json_write_handles_failed_replace(self):
        files = {"settings.py": (b"def save(location, options):\n    pass\n", 0o644)}
        text = '<<<ATOMIC_JSON settings.py:save>>>\n["location", "options"]\n<<<END>>>'
        verifier = [sys.executable, "-c", """
from pathlib import Path
from unittest.mock import patch
from settings import save
target = Path("settings.json")
save(target, {"first": True})
prior = target.read_bytes()
with patch("os.replace", side_effect=OSError("blocked")) as replace:
    try:
        save(target, {"second": True})
    except OSError:
        pass
    else:
        raise AssertionError("missing OSError")
    source, dest = replace.call_args.args
    assert source.absolute().parent == dest.absolute().parent and dest == target
    assert not source.exists()
assert target.read_bytes() == prior
"""]
        result = run(files, "Save JSON atomically with os.replace",
                     Replay([{"text": text}]), verifier, strategy="scaffold")
        self.assertEqual(result.status, "passed")

    def test_verifier_can_request_a_single_parent_git_backport(self):
        source = b"""import subprocess

def upgrade(repo):
    subprocess.run(["git", "-C", repo, "merge", "feature/safety-net"], check=True)
    subprocess.run(["git", "-C", repo, "commit", "-m", "Backport"], check=True)
    subprocess.run(["git", "-C", repo, "tag", "-a", "v8", "-m", "Release"], check=True)
"""
        message = feedback_edits.PREFIX + json.dumps({
            "kind": "linear_git_backport", "path": "release.py", "function": "upgrade",
        })
        operation, changes = feedback_edits.proposal(message, {"release.py": (source, 0o644)})
        self.assertEqual(operation, "git_backport_repair")
        result = changes["release.py"][0]
        self.assertIn(b'"cherry-pick", "feature/safety-net"', result)
        self.assertNotIn(b'"commit"', result)
        self.assertIn(b'"tag", "-a", "v8"', result)

    def test_scaffold_compiles_an_idempotent_debit_before_balance_validation(self):
        files = {"inventory.py": (b"class Inventory:\n    pass\n", 0o644)}
        recipe = {"arguments": ["sku", "request", "units"], "lookup": "catalog.get",
                  "state": ["category", "available"], "ledger": "journal", "entries": "entries",
                  "balance": "remaining", "record": "add", "entry_identity": "sku", "entry_amount": "change"}
        text = "<<<LEDGER_DEBIT inventory.py:Inventory.reserve>>>\n" + json.dumps(recipe) + "\n<<<END>>>"
        command = [sys.executable, "-c", """
from types import SimpleNamespace
from inventory import Inventory
obj = Inventory()
obj.catalog = {'ABC': SimpleNamespace(category='available')}
entries = {}
def record(key, sku, change):
    entries[key] = SimpleNamespace(sku=sku, change=change)
obj.journal = SimpleNamespace(entries=entries, add=record,
    remaining=lambda sku: 5 + sum(x.change for x in entries.values() if x.sku == sku))
assert obj.reserve('ABC', 'first', 5) == 5
assert obj.reserve('ABC', 'first', 5) == 5
try:
    obj.reserve('ABC', 'other', 1)
except ValueError:
    pass
else:
    raise AssertionError('novel request must fail after exhaustion')
assert len(entries) == 1 and entries['first'].change == -5
"""]
        result = run(files, "Record a negative ledger entry against the remaining balance.",
                     Replay([{"text": text}]), command, strategy="scaffold")
        self.assertEqual(result.status, "passed")
        self.assertTrue(result.events[0]["compiled_ledger_debit"])

    def test_declarative_ledger_recipe_binds_a_caller_and_preserves_existing_actions(self):
        service_source = b"""class Journal:
    def remaining(self, sku):
        return sum(entry.delta for entry in self.entries.values() if entry.sku == sku)

    def post(self, key, sku, delta):
        pass


class Warehouse:
    def __init__(self):
        self.journal = Journal()

    def receive(self, sku):
        item = self.catalog.get(sku)
        item.kind = 'available'
"""
        files = {"stock.py": (service_source, 0o644),
                 "commands.py": (b"def execute(service, request):\n"
                                 b"    command = request['command']\n    sku = request['sku']\n"
                                 b"    if command == 'describe':\n        return {'sku': sku}\n"
                                 b"    raise ValueError('invalid command')\n", 0o644)}
        recipe = {
            "ledger_debit": {"path": "stock", "class": "Warehouse", "method": "hold",
                             "arguments": ["sku", "request_id", "units"], "eligible": "available",
                             "ledger": "journal", "balance": "remaining", "record": "post"},
            "route": {"path": "commands.py", "function": "execute", "action": "reserve",
                      "request_fields": ["sku", "request_id", "quantity"], "return_field": "reserved"},
        }
        command = [sys.executable, "-c", """
from commands import execute
from stock import Warehouse
from types import SimpleNamespace

service = Warehouse()
service.catalog = {'A': SimpleNamespace(kind='available')}
entries = {}
def post(key, sku, units):
    entries[key] = SimpleNamespace(sku=sku, delta=units)
service.journal = SimpleNamespace(entries=entries, remaining=lambda sku: 5, post=post)
assert execute(service, {'command': 'describe', 'sku': 'A'}) == {'sku': 'A'}
request = {'command': 'reserve', 'sku': 'A', 'request_id': '1', 'quantity': 5}
assert execute(service, request) == execute(service, request) == {'reserved': 5}
assert len(entries) == 1 and entries['1'].delta == -5
"""]
        result = run(files, "Reserve stock as a negative ledger entry against the balance.",
                     Replay([{"text": json.dumps(recipe)}]), command, strategy="declarative")
        self.assertEqual(result.status, "passed")
        self.assertTrue(result.events[0]["compiled_ledger_debit"])

        recipe["ledger_debit"].update({"class": "Journal", "method": "post", "eligible": True, "ledger": "self"})
        task = "Reserve stock through Warehouse with a negative ledger entry against the balance. Only available stock is eligible."
        recovered = run(files, task, Replay([{"text": json.dumps(recipe)}]), command, strategy="declarative")
        self.assertEqual(recovered.status, "passed")
        self.assertTrue(recovered.events[0]["compiled_ledger_debit"])

    def test_declarative_sqlite_accumulator_uses_supplied_names_and_preserves_module_scope(self):
        before = b"'use strict';\n\nconst PREFIX = 'sample';\n\n"
        source = before + b"""function load(file) {
  return {
    increment(changes) {},
    measure(sensor) {
      return 0;
    },
    dispose() {}
  };
}

module.exports = { load };
"""
        files = {"telemetry.cjs": (source, 0o644)}
        recipe = {"sqlite_accumulator": {"path": "telemetry.cjs", "table": "stats",
                                           "key_column": "instrument", "value_column": "count",
                                           "key_field": "sensor", "delta_field": "increment"}}
        task = "Use node:sqlite for atomic batch updates of integer deltas."
        result = run(files, task, Replay([{"text": json.dumps(recipe)}]), strategy="declarative")
        self.assertTrue(result.events[0]["compiled_sqlite_accumulator"])
        updated = result.changed["telemetry.cjs"][0]
        self.assertTrue(updated.startswith(before))
        self.assertTrue(updated.endswith(b"module.exports = { load };\n"))
        self.assertIn(b"    measure(key) {", updated)
        self.assertIn(b'change?.["sensor"]', updated)
        self.assertIn(b"_add.run(key, delta)", updated)

    def test_verifier_can_compose_repairs_in_one_attempt(self):
        text = ("<<<FILE export.py>>>\ndef matrix(count):\n"
                "    if count < 1:\n        raise ValueError('count')\n"
                "    return list({'a': count}.items())\n<<<END>>>")
        command = [sys.executable, "-c", """
from export import matrix
if matrix(2) != [['a', 2]]:
    print('MICROFORGE_DIAGNOSTIC {"kind":"json_array_pairs","path":"export.py","function":"matrix"}')
    raise SystemExit(1)
try:
    matrix(9)
except ValueError:
    pass
else:
    print('MICROFORGE_DIAGNOSTIC {"kind":"integer_upper_bound","path":"export.py",'
          '"function":"matrix","parameter":"count","maximum":8}')
    raise SystemExit(1)
"""]
        result = run({}, "Export the JSON array with count limited to 8", Replay([{"text": text}]),
                     command, "adaptive", Budget(attempts=1))
        self.assertEqual(result.status, "passed")
        self.assertEqual(result.events[0]["verified_repair_chain"],
                         ["array_pairs_repair", "integer_bound_repair"])
        self.assertEqual(len(result.events), 1)

    def test_structured_repairs_preserve_dependency_identity_and_exception_origin(self):
        source = b"""import builtins


def queue(adapter, send):
    driver = Driver(adapter)
    try:
        send()
        driver.flush()
    except OSError:
        return 'retry'
    except builtins.ValueError:
        return 'closed'
    return 'ok'
"""
        changed = {"job.py": (source, 0o644)}
        for details in (
            {"kind": "use_injected_dependency", "parameter": "adapter", "method": "flush"},
            {"kind": "scope_exception_handlers", "calls": ["send", "flush"],
             "exceptions": ["OSError", "ValueError"]},
        ):
            report = details | {"path": "job.py", "function": "queue"}
            _, changed = feedback_edits.proposal(feedback_edits.PREFIX + json.dumps(report), changed)

        namespace = {}
        exec(changed["job.py"][0], namespace)
        queue = namespace["queue"]

        class Adapter:
            def flush(self):
                raise OSError("flush failed")

        with self.assertRaisesRegex(OSError, "flush failed"):
            queue(Adapter(), lambda: None)

        def send():
            raise ValueError("send failed")

        with self.assertRaisesRegex(ValueError, "send failed"):
            queue(Adapter(), send)

    def test_port_repairs_preserve_mapping_order_and_exclude_booleans(self):
        text = """<<<FILE port.py>>>
def export(size):
    if not isinstance(size, int):
        raise ValueError('size')
    data = {'z': 1, 'a': 2}
    return [list(data.keys()), list(data.values())]
<<<END>>>
"""
        command = [sys.executable, "-c", """
import json
from port import export

def fail(kind, **fields):
    print('MICROFORGE_DIAGNOSTIC ' + json.dumps(dict(kind=kind, path='port.py', function='export', **fields)))
    raise SystemExit(1)

if export(1) != [['z', 1], ['a', 2]]:
    fail('mapping_columns_as_pairs')
try:
    export(True)
except ValueError:
    pass
else:
    fail('exact_integer_type', parameter='size')
"""]
        result = run({}, "Port an ordered mapping as pairs and accept integer size.", Replay([{"text": text}]),
                     command, "adaptive", Budget(attempts=1))
        self.assertEqual(result.status, "passed")
        self.assertEqual(result.events[0]["verified_repair_chain"], ["mapping_columns_repair", "integer_type_repair"])
