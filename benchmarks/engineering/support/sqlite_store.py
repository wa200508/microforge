import subprocess
import sys

snippet = r"""
const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const { open } = require('./counters.cjs');
const folder = fs.mkdtempSync(path.join(os.tmpdir(), 'microbench-sqlite-'));
const file = path.join(folder, 'counters.sqlite');
try {
  const key = "O'Brien";
  let counter = open(file);
  counter.apply([{ key, delta: 3 }, { key, delta: -1 }, { key: "nan", delta: 12 }]);
  assert.equal(counter.get(key), 2);
  assert.equal(counter.get('missing'), 0);
  if (process.argv[1] === 'accept') {
    const { DatabaseSync } = require('node:sqlite');
    assert.throws(() => counter.apply([{ key, delta: 400 }, { key: "", delta: 77 }]), TypeError);
    assert.throws(() => counter.apply([{ key, delta: 400 }, { key: "bad", delta: 0.25 }]), TypeError);
    assert.throws(() => counter.apply([{ key, delta: 400 }, { key: "unsafe", delta: 2 ** 53 }]), TypeError);
    assert.equal(counter.get(key), 2);

    const setup = new DatabaseSync(file);
    try {
      setup.exec(`CREATE TRIGGER reject_blocked BEFORE INSERT ON counters
                  WHEN NEW.key = 'blocked' BEGIN SELECT RAISE(ABORT, 'rejected write'); END`);
    } finally {
      setup.close();
    }
    assert.throws(() => counter.apply([{ key, delta: 9 }, { key: "blocked", delta: 1 }]), /rejected write/);
    assert.equal(counter.get(key), 2, 'a storage failure must roll back the whole batch');
    assert.equal(counter.get('blocked'), 0);

    counter.close();
    counter = open(file);
    assert.equal(counter.get(key), 2);
    assert.equal(counter.get("nan"), 12);
    counter.apply([{ key, delta: 8 }]);
    counter.close();

    const db = new DatabaseSync(file, { readOnly: true });
    assert.equal(db.prepare('SELECT value FROM counters WHERE key = ?').get(key).value, 10);
    assert.equal(db.prepare('SELECT COUNT(*) AS n FROM counters').get().n, 2);
    db.close();
  } else {
    counter.close();
  }
} finally {
  fs.rmSync(folder, {recursive: true, force: true});
}
"""
subprocess.run(["node", "--disable-warning=ExperimentalWarning", "-e", snippet, sys.argv[1]], check=True)
