"""Extract pure Python loop predicates when the requested interface is explicit."""
import ast
import keyword
import re
import textwrap
from dataclasses import dataclass

from .symbol_edits import insert_imports
from .workspace import safe_path

TARGET = re.compile(r"\binto\s+([A-Za-z_]\w*)\.py\s+as\s+([A-Za-z_]\w*)\(([^\n()]*)\)")
CALLER = re.compile(r"\b([A-Za-z_]\w*)\.([A-Za-z_]\w*)\b")


@dataclass(frozen=True)
class Loop:
    predicates: list
    start: int
    end: int
    actions: str
    indent: str


def loop_contract(source, function, params):
    module = ast.parse(source)
    functions = [node for node in module.body if isinstance(node, ast.FunctionDef) and node.name == function]
    if len(functions) != 1:
        return None
    loops = [node for node in functions[0].body if isinstance(node, ast.For)]
    if (len(loops) != 1 or loops[0].orelse or not isinstance(loops[0].target, ast.Name)
            or loops[0].target.id not in params):
        return None
    loop = loops[0]
    statements = loop.body
    predicates = []
    while (statements and isinstance(statements[0], ast.If) and not statements[0].orelse
           and len(statements[0].body) == 1 and isinstance(statements[0].body[0], ast.Continue)):
        predicates.append(ast.UnaryOp(op=ast.Not(), operand=statements[0].test))
        statements = statements[1:]
    if len(statements) == 1 and isinstance(statements[0], ast.If) and not statements[0].orelse:
        predicates.append(statements[0].test)
        statements = statements[0].body
    if not predicates or not statements:
        return None
    names = {node.id for predicate in predicates for node in ast.walk(predicate) if isinstance(node, ast.Name)}
    if not names <= set(params):
        return None
    lines = source.splitlines(keepends=True)
    first = min([statements[0].lineno]
                + [node.lineno for node in getattr(statements[0], "decorator_list", [])])
    start = loop.body[0].lineno - 1
    end = loop.end_lineno
    indent = lines[start][:len(lines[start]) - len(lines[start].lstrip())]
    actions = textwrap.indent(textwrap.dedent("".join(lines[first - 1:end])), indent)
    return Loop(predicates, start, end, actions, indent)


def extract_predicate(files, task):
    """Recognize a named extraction contract and propose a scope-limited edit."""
    target = TARGET.search(task)
    if not target:
        return None
    module, predicate, raw_params = target.groups()
    params = [param.strip() for param in raw_params.split(",")]
    if (f"{module}.py" in files or any(keyword.iskeyword(name) for name in (module, predicate, *params))
            or not all(param.isidentifier() for param in params) or len(set(params)) != len(params)):
        return None
    try:
        helper_path = safe_path(f"{module}.py")
    except ValueError:
        return None
    callers = {}
    for owner, function in CALLER.findall(task):
        path = f"{owner}.py"
        if path in files and owner != module and function not in ("py", "js"):
            callers.setdefault(path, function)
    if len(callers) < 2:
        return None

    changed = {}
    predicate_code = None
    signature = ", ".join(params)
    for path, function in callers.items():
        data, mode = files[path]
        if len(data) > 128_000:
            return None
        try:
            source = data.decode("utf-8")
            contract = loop_contract(source, function, params)
        except (SyntaxError, ValueError, RecursionError):
            return None
        if contract is None:
            return None
        if predicate_code is None:
            parts = contract.predicates
            condition = parts[0] if len(parts) == 1 else ast.BoolOp(op=ast.And(), values=parts)
            predicate_code = f"def {predicate}({signature}):\n    return bool({ast.unparse(condition)})\n"

        lines = source.splitlines(keepends=True)
        nl = "\r\n" if "\r\n" in source else "\n"
        guard = (f"{contract.indent}if not {module}.{predicate}({signature}):{nl}"
                 f"{contract.indent}    continue{nl}")
        replacement = "".join(lines[:contract.start]) + guard + contract.actions + "".join(lines[contract.end:])
        try:
            tree = ast.parse(replacement)
        except (SyntaxError, ValueError, RecursionError):
            return None
        changed[path] = (insert_imports(replacement.encode("utf-8"), tree, [f"import {module}"]), mode)
    changed[helper_path] = (predicate_code.encode("utf-8"), 0o644)
    return changed
