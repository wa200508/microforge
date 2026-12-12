"""Propose a closure declaration from a verified Python fault location."""
import ast
import re


FRAME = re.compile(r'^\s*File "([^"]+)", line (\d+), in ([^\r\n]+)$', re.MULTILINE)
FAULT = re.compile(r"\AUnboundLocalError: cannot access local variable '(\w+)' where it is not associated with a value\Z")
FUNCTION = (ast.FunctionDef, ast.AsyncFunctionDef)


def rewrite(data, enclosing, function, variable, line):
    if not any(
        isinstance(node, ast.Assign) and len(node.targets) == 1
        and isinstance(node.targets[0], ast.Name) and node.targets[0].id == variable
        and isinstance(node.value, ast.Constant) and type(node.value.value) in (int, float)
        for node in enclosing.body if node.lineno < function.lineno
    ):
        return None
    update = [node for node in function.body
              if isinstance(node, ast.AugAssign) and isinstance(node.target, ast.Name) and node.target.id == variable
              and isinstance(node.op, (ast.Add, ast.Sub))]
    stores = [node for node in ast.walk(function)
              if isinstance(node, ast.Name) and node.id == variable and isinstance(node.ctx, ast.Store)]
    if len(update) != 1 or len(stores) != 1:
        return None
    if line != update[0].lineno and not any(
        isinstance(node, ast.Name) and node.id == variable and isinstance(node.ctx, ast.Load)
        and node.lineno == line for node in ast.walk(function)
    ):
        return None
    first = function.body[1 if ast.get_docstring(function, clean=False) is not None else 0]
    lines = data.splitlines(keepends=True)
    indent = lines[first.lineno - 1][:first.col_offset]
    if first.lineno <= function.lineno or not indent or indent.strip():
        return None
    ending = b"\r\n" if lines[first.lineno - 1].endswith(b"\r\n") else b"\n"
    return b"".join([*lines[:first.lineno - 1], indent + f"nonlocal {variable}".encode() + ending,
                     *lines[first.lineno - 1:]])


def proposal(output, changed, starting):
    """Return one verified-workspace edit candidate for a generated numeric closure counter."""
    messages = output.strip().splitlines()
    fault = FAULT.fullmatch(messages[-1]) if messages else None
    frames = FRAME.findall("\n".join(messages)) if fault else []
    if not frames:
        return None
    raw_path, number, name = frames[-1]
    relative = raw_path.replace("\\", "/")
    path = relative.removeprefix("<repo>/")
    if not relative.startswith("<repo>/") or not path.endswith(".py") or path not in changed:
        return None
    data, mode = changed[path]
    if len(data) > 128_000:
        return None
    line = int(number)
    try:
        source = ast.parse(data)
        matches = [(outer, child) for outer in ast.walk(source) if isinstance(outer, FUNCTION)
                   for child in outer.body if isinstance(child, FUNCTION)
                   and child.name == name and child.lineno < line <= child.end_lineno]
        if len(matches) != 1:
            return None
        outer, inner = matches[0]
        original = starting.get(path, (b"", 0))[0]
        declaration = b"".join(data.splitlines(keepends=True)[inner.lineno - 1:inner.end_lineno])
        if declaration in original:
            return None
        result = rewrite(data, outer, inner, fault[1], line)
        if result is not None:
            compile(result, path, "exec")
            return "closure_scope_repair", {path: (result, mode)}
    except (ValueError, SyntaxError, RecursionError):
        pass
    return None
