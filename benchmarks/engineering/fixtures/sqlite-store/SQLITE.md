# SQLite storage
Use the built-in Node 22.13+ `node:sqlite` module. No npm install is required.

```js
const { DatabaseSync } = require('node:sqlite');
const db = new DatabaseSync(path);
db.exec('CREATE TABLE IF NOT EXISTS example (id TEXT PRIMARY KEY, n INTEGER)');
const statement = db.prepare('SELECT n FROM example WHERE id = ?');
const row = statement.get(key);  // undefined if there was no row
db.close();
```

A prepared statement's `run(...values)` binds placeholders for a write.
The database exposes `exec` for transaction control (`BEGIN`, `COMMIT`,
`ROLLBACK`). SQLite supports upserting with `INSERT ... ON CONFLICT(...)
DO UPDATE SET ...` and exposes the proposed row as `excluded`.
