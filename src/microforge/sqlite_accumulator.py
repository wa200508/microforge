"""Compile an atomic Node SQLite accumulator with named interface bindings."""
import json
import re

from .workspace import parse_json, safe_path

GUIDANCE = """
Return only a JSON object with sqlite_accumulator. Its value has path (existing
CommonJS file), table, key_column, value_column (schema identifiers), key_field
and delta_field (fields of a change object). The runtime reads the existing
factory and method names and compiles a Node DatabaseSync factory with bound
parameters, safe integer validation, a transaction around every batch,
persistent accumulation, and zero for an absent key.
"""
SCHEMA_FIELDS = {"path", "table", "key_column", "value_column", "key_field", "delta_field"}
INTERFACE_FIELDS = {"factory", "apply", "get", "close"}
IDENTIFIER = r"[A-Za-z_][A-Za-z0-9_]*"


def file_block(reply, original):
    document = parse_json(reply)
    if not isinstance(document, dict):
        raise ValueError("Expected a sqlite_accumulator binding object")
    spec = document["sqlite_accumulator"] if document.keys() == {"sqlite_accumulator"} else document
    if not isinstance(spec, dict) or spec.keys() not in (SCHEMA_FIELDS, SCHEMA_FIELDS | INTERFACE_FIELDS):
        raise ValueError("Expected the SQLite file, table, columns, and change field names")
    path = safe_path(spec["path"])
    if path not in original or not path.endswith((".cjs", ".js")):
        raise ValueError("Expected an existing CommonJS source file")
    names = [spec[field] for field in ("table", "key_column", "value_column")]
    key_field, delta_field = spec["key_field"], spec["delta_field"]
    if (any(not isinstance(name, str) or len(name) > 80 or not re.fullmatch(IDENTIFIER, name) for name in names)
            or any(not isinstance(field, str) or not 1 <= len(field) <= 128 for field in (key_field, delta_field))
            or spec["key_column"].casefold() == spec["value_column"].casefold()):
        raise ValueError("Invalid SQLite table, column, or input field names")

    source = original[path][0].decode("utf-8")
    export = re.search(rf"(?m)^module\.exports\s*=\s*\{{\s*({IDENTIFIER})\s*\}};?\s*\Z", source)
    if export is None:
        raise ValueError("Expected one exported CommonJS factory")
    factory = export[1]
    declaration = re.compile(rf"^function {factory}\(({IDENTIFIER})\)[ \t]*\{{\r?\n", re.MULTILINE)
    matches = list(declaration.finditer(source))
    if len(matches) != 1 or matches[0][1] in {"_db", "_find", "_add", "require"}:
        raise ValueError("Expected one top-level factory with a filesystem path argument")
    match = matches[0]
    closing = re.search(r"^}[ \t]*\r?$", source[match.end():], re.MULTILINE)
    suffix = source[match.end() + closing.end():] if closing else ""
    if not (closing and re.fullmatch(rf"\s*module\.exports\s*=\s*\{{\s*{factory}\s*\}};?\s*", suffix)):
        raise ValueError("Expected the factory followed by its sole CommonJS export")
    methods = existing_methods(source[match.end():match.end() + closing.start()])
    if methods is None:
        values = [spec.get(field) for field in ("apply", "get", "close")]
        if (any(not isinstance(value, str) or not re.fullmatch(IDENTIFIER, value) for value in values)
                or len(set(values)) != 3):
            raise ValueError("Cannot bind the existing two unary methods and the close method")
        methods = dict(zip(("apply", "get", "close"), values, strict=True))

    table, key, value = [f'"{spec[field]}"' for field in ("table", "key_column", "value_column")]
    create = f"CREATE TABLE IF NOT EXISTS {table} ({key} TEXT PRIMARY KEY, {value} INTEGER NOT NULL)"
    find = f"SELECT {value} AS total FROM {table} WHERE {key} = ?"
    add = (f"INSERT INTO {table} ({key}, {value}) VALUES (?, ?) ON CONFLICT({key}) "
           f"DO UPDATE SET {value} = {value} + excluded.{value}")
    code = f'''function {factory}({match[1]}) {{
  const _db = new (require('node:sqlite').DatabaseSync)({match[1]});
  _db.exec({json.dumps(create)});
  const _find = _db.prepare({json.dumps(find)});
  const _add = _db.prepare({json.dumps(add)});
  return {{
    {methods["apply"]}(changes) {{
      _db.exec('BEGIN IMMEDIATE');
      try {{
        for (const change of changes) {{
          const key = change?.[{json.dumps(key_field)}];
          const delta = change?.[{json.dumps(delta_field)}];
          if (typeof key !== 'string' || key.length === 0 || !Number.isSafeInteger(delta)) {{
            throw new TypeError('invalid accumulator change');
          }}
          _add.run(key, delta);
        }}
        _db.exec('COMMIT');
      }} catch (error) {{
        try {{
          _db.exec('ROLLBACK');
        }} catch (rollbackError) {{
          if (!/no transaction is active/i.test(rollbackError.message)) {{
            throw new AggregateError([error, rollbackError], 'batch and rollback failed');
          }}
        }}
        throw error;
      }}
    }},
    {methods["get"]}(key) {{
      return _find.get(key)?.total ?? 0;
    }},
    {methods["close"]}() {{
      _db.close();
    }}
  }};
}}'''
    if "\r\n" in source:
        code = code.replace("\n", "\r\n")
    changed = source[:match.start()] + code + suffix
    if not changed.endswith("\n"):
        changed += "\n"
    return f"<<<FILE {path}>>>\n{changed}<<<END>>>"


def existing_methods(body):
    """Recognize a returned object with a writer, a getter and a closer."""
    returned = re.search(r"(?m)^([ \t]+)return[ \t]+\{[ \t]*\r?$", body)
    if returned is None:
        return None
    entries = body[returned.end():]
    heads = list(re.finditer(rf"(?m)^([ \t]+)({IDENTIFIER})\(({IDENTIFIER})?\)[ \t]*\{{", entries))
    if not heads:
        return None
    indent = min(len(match[1]) for match in heads)
    methods = [match for match in heads if len(match[1]) == indent]
    if len(methods) != 3 or len({match[2] for match in methods}) != 3:
        return None
    bindings = {}
    for match, following in zip(methods, methods[1:] + [None]):
        chunk = entries[match.end():following.start() if following else len(entries)]
        role = "close" if match[3] is None else "get" if re.search(r"(?m)^[ \t]+return\b", chunk) else "apply"
        if role in bindings:
            return None
        bindings[role] = match[2]
    return bindings
