"""Compile an ordered legacy-list to versioned status-map migration."""
import ast
import keyword

from .atomic_json import declaration
from .workspace import parse_json, safe_path

GUIDANCE = """
If the task migrates an ordered JSON list to a versioned map of named statuses
and the existing CLI reads the legacy list key, prefer returning a JSON object
with status_migration. Its value contains path, load, save, mark (function
names), legacy_list, status_map, version_key (JSON field names), version
(integer), completed (status string), and statuses (array of allowed strings).
The generated load preserves the legacy list view for the CLI, save writes
atomic canonical JSON, and mark updates the chosen entry and returns the list.
"""
FIELDS = {"path", "load", "save", "mark", "legacy_list", "status_map", "version_key",
          "version", "completed", "statuses"}

IMPLEMENTATION = '''
def _valid_name(value):
    return isinstance(value, str) and bool(value)


def _normalize(state):
    if not isinstance(state, dict):
        raise ValueError("invalid JSON state")
    if state.keys() == {{_LEGACY}}:
        values = state[_LEGACY]
        if not isinstance(values, list) or not all(map(_valid_name, values)):
            raise ValueError("invalid legacy entries")
        return dict.fromkeys(values, _COMPLETED)
    if (state.keys() != {{_VERSION_KEY, _MAP}} or type(state[_VERSION_KEY]) is not int
            or state[_VERSION_KEY] != _VERSION):
        raise ValueError("unsupported state format")
    statuses = state[_MAP]
    if not isinstance(statuses, dict) or any(
            not _valid_name(name) or not isinstance(status, str) or status not in _STATUSES
            for name, status in statuses.items()):
        raise ValueError("invalid status map")
    return dict(statuses)


def _read(path):
    return _normalize(_json.loads(_Path(path).read_text(encoding="utf-8")))


def _completed(statuses):
    return [name for name, status in statuses.items() if status == _COMPLETED]


def {load}({load_signature}){load_return}:
    return {{_LEGACY: _completed(_read({load_path}))}}


def {save}({save_signature}){save_return}:
    _write({save_path}, {{_VERSION_KEY: _VERSION, _MAP: _normalize({save_value})}})


def {mark}({mark_signature}){mark_return}:
    if not _valid_name({mark_job}):
        raise ValueError("invalid entry name")
    _entries = _read({mark_path})
    _entries[{mark_job}] = _COMPLETED
    {save}({mark_path}, {{_VERSION_KEY: _VERSION, _MAP: _entries}})
    return _completed(_entries)
'''


def file_block(reply, original):
    document = parse_json(reply)
    if not isinstance(document, dict) or document.keys() != {"status_migration"}:
        raise ValueError("Expected a status_migration object")
    recipe = document["status_migration"]
    if not isinstance(recipe, dict) or recipe.keys() != FIELDS:
        raise ValueError("Incomplete status-migration description")
    path = safe_path(recipe["path"])
    names = [recipe[key] for key in ("load", "save", "mark")]
    if (not path.endswith(".py") or any(not isinstance(name, str) or not name.isidentifier()
            or name.startswith("_") or keyword.iskeyword(name) for name in names) or len(set(names)) != 3):
        raise ValueError("Use a Python path and three distinct public function names")

    header = []
    existing = {}
    if path in original:
        source = original[path][0].decode("utf-8")
        try:
            nodes = ast.parse(source).body
        except SyntaxError as exc:
            raise ValueError(f"Cannot inspect existing migration module: {path}") from exc
        for node in nodes:
            docstring = (node is nodes[0] and isinstance(node, ast.Expr)
                         and isinstance(node.value, ast.Constant) and isinstance(node.value.value, str))
            if isinstance(node, (ast.Import, ast.ImportFrom)) or docstring:
                header.append(ast.get_source_segment(source, node))
            elif isinstance(node, ast.FunctionDef) and node.name in names and not node.decorator_list:
                existing[node.name] = node
            else:
                raise ValueError("Migration recipe would replace unrelated module code; use symbol edits")

    substitutions = {}
    defaults = {"load": ("path",), "save": ("path", "state"), "mark": ("path", "job")}
    parameter_keys = {"load": ("load_path",), "save": ("save_path", "save_value"),
                      "mark": ("mark_path", "mark_job")}
    for kind, name in zip(defaults, names, strict=True):
        node = existing.get(name)
        params = defaults[kind]
        signature = ", ".join(params)
        returns = ""
        if node is not None:
            args = node.args
            params = tuple(arg.arg for arg in args.posonlyargs + args.args)
            if (len(params) != len(defaults[kind]) or args.vararg or args.kwarg or args.kwonlyargs
                    or any(arg.startswith("_") for arg in params)):
                raise ValueError(f"Unsupported existing migration signature: {name}")
            signature = ast.unparse(args)
            returns = " -> " + ast.unparse(node.returns) if node.returns else ""
        substitutions[kind] = name
        substitutions[f"{kind}_signature"] = signature
        substitutions[f"{kind}_return"] = returns
        substitutions.update(zip(parameter_keys[kind], params, strict=True))

    statuses = recipe["statuses"]
    fields = [recipe[key] for key in ("legacy_list", "status_map", "version_key")]
    if not isinstance(statuses, list) or not 1 <= len(statuses) <= 12:
        raise ValueError("Expected one or more status strings")
    if (any(not isinstance(value, str) or not 1 <= len(value) <= 80 for value in (*fields, *statuses))
            or len(set(fields)) != 3 or recipe["completed"] not in statuses
            or type(recipe["version"]) is not int or not 1 <= recipe["version"] <= 100_000):
        raise ValueError("Invalid schema names, version, or statuses")

    constants = {
        "_LEGACY": recipe["legacy_list"], "_MAP": recipe["status_map"],
        "_VERSION_KEY": recipe["version_key"], "_VERSION": recipe["version"],
        "_COMPLETED": recipe["completed"], "_STATUSES": tuple(statuses),
    }
    header.extend(["import json as _json", "from pathlib import Path as _Path", "", ""])
    header.extend(f"{key} = {value!r}" for key, value in constants.items())
    writer = declaration("_write", '["path", "value"]')
    code = "\n".join(header) + "\n\n\n" + writer + IMPLEMENTATION.format(**substitutions)
    return f"<<<FILE {path}>>>\n{code}<<<END>>>"
