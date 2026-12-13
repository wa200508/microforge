"""Apply named Python declarations without regenerating unrelated source."""
import ast
import textwrap

DECLARATIONS = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)


def function_body_span(data, name):
    """Return the editable physical lines of one top-level Python function."""
    tree = ast.parse(data.decode("utf-8"))
    function = declaration(tree.body, name)
    if not isinstance(function, (ast.FunctionDef, ast.AsyncFunctionDef)):
        raise ValueError(f"Expected an existing top-level function: {name}")
    first = function.body[0]
    start = min([first.lineno, *(decorator.lineno for decorator in getattr(first, "decorator_list", ()))]) - 1
    lines = data.replace(b"\r\n", b"\n").split(b"\n")
    indent = lines[start][:first.col_offset]
    if (b"\r" in data.replace(b"\r\n", b"") or not indent or indent.strip(b" \t")
            or start <= function.lineno - 1):
        raise ValueError("Expected a function with a separately indented body and LF or CRLF line endings")
    return start, function.end_lineno, indent


def replace_function_body(data, name, body):
    """Replace a top-level function body while preserving its signature and other bytes."""
    start, stop, indent = function_body_span(data, name)
    lines = data.splitlines(keepends=True)
    body = textwrap.dedent(body.replace("\r\n", "\n").strip("\n")).rstrip()
    if not body or "\x00" in body or "\r" in body:
        raise ValueError("Expected nonempty Python body text with LF or CRLF line endings")
    replacement = textwrap.indent(body + "\n", indent.decode()).encode("utf-8")
    if lines[start].endswith(b"\r\n"):
        replacement = replacement.replace(b"\n", b"\r\n")
    if not lines[stop - 1].endswith(b"\n"):
        replacement = replacement.rstrip(b"\r\n")
    candidate = b"".join([*lines[:start], replacement, *lines[stop:]])
    compile(candidate, "<body edit>", "exec")
    updated = ast.parse(candidate.decode("utf-8"))
    original = ast.parse(data.decode("utf-8"))
    old = declaration(original.body, name)
    new = declaration(updated.body, name)
    if not isinstance(new, type(old)) or not new.body:
        raise ValueError("The body edit must retain the target function")
    # Reject a dedented statement that changes module structure, including tabs interpreted differently by Python.
    new.body = old.body
    if ast.dump(updated) != ast.dump(original):
        raise ValueError("The body edit changes source outside the target function")
    return candidate


def insert_imports(data, tree, statements):
    lines = data.splitlines(keepends=True)
    start = next((index for index, line in enumerate(lines)
                  if line.strip() and not line.lstrip().startswith(b"#")), len(lines))
    for index, statement in enumerate(tree.body):
        if ((index == 0 and isinstance(statement, ast.Expr)
             and isinstance(statement.value, ast.Constant) and isinstance(statement.value.value, str))
                or (isinstance(statement, ast.ImportFrom) and statement.module == "__future__")):
            start = statement.end_lineno
        else:
            break
    newline = b"\r\n" if b"\r\n" in data else b"\n"
    prefix = b"".join(lines[:start])
    if prefix and not prefix.endswith(b"\n"):
        prefix += newline
    existing = {ast.unparse(node) for node in tree.body if isinstance(node, (ast.Import, ast.ImportFrom))}
    imports = b"".join(statement.encode() + newline for statement in dict.fromkeys(statements)
                       if statement not in existing)
    if not imports:
        return data
    return prefix + imports + b"".join(lines[start:])

def declaration(nodes, name):
    matches = [node for node in nodes if isinstance(node, DECLARATIONS) and node.name == name]
    if len(matches) > 1:
        raise ValueError(f"Multiple declarations named {name}")
    return matches[0] if matches else None


def entry_guard(nodes):
    for node in nodes:
        if not isinstance(node, ast.If) or not isinstance(node.test, ast.Compare):
            continue
        test = node.test
        if len(test.ops) != 1 or not isinstance(test.ops[0], ast.Eq):
            continue
        left, right = test.left, test.comparators[0]
        if isinstance(left, ast.Constant):
            left, right = right, left
        if isinstance(left, ast.Name) and left.id == "__name__" and isinstance(right, ast.Constant) and right.value == "__main__":
            return node
    return None


def entry_call(data):
    """Return the named local function called by a simple Python main guard."""
    tree = ast.parse(data)
    guard = entry_guard(tree.body)
    if guard is None or guard.orelse or len(guard.body) != 1:
        return None
    if entry_guard(tree.body[tree.body.index(guard) + 1:]) is not None:
        return None
    statement = guard.body[0]
    if isinstance(statement, ast.Expr):
        call = statement.value
    elif (isinstance(statement, ast.Raise) and statement.cause is None and isinstance(statement.exc, ast.Call)
          and isinstance(statement.exc.func, ast.Name) and statement.exc.func.id == "SystemExit"
          and len(statement.exc.args) == 1 and not statement.exc.keywords):
        call = statement.exc.args[0]
    else:
        return None
    if not isinstance(call, ast.Call) or not isinstance(call.func, ast.Name):
        return None
    name = call.func.id
    try:
        defined = declaration(tree.body, name)
    except ValueError:
        return None
    return (name, guard.lineno) if isinstance(defined, ast.FunctionDef) and defined.lineno < guard.lineno else None


def fragment_declarations(fragment, original):
    """Compile one module fragment into a series of named replacement requests."""
    source = textwrap.dedent(fragment).strip()
    try:
        nodes = ast.parse(source).body
        guard = entry_guard(ast.parse(original).body)
    except (SyntaxError, RecursionError) as exc:
        raise ValueError(f"Invalid Python module fragment: {exc}") from exc
    imports, changes = [], []
    lines = source.splitlines(keepends=True)
    for node in nodes:
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            imports.append(ast.unparse(node) + "\n")
        elif isinstance(node, DECLARATIONS):
            first = min([node.lineno, *(decorator.lineno for decorator in node.decorator_list)])
            changes.append((node.name, "".join(lines[first - 1:node.end_lineno])))
        elif guard is not None and isinstance(node, ast.If) and ast.dump(node) == ast.dump(guard):
            guard = None
        else:
            raise ValueError("A Python module fragment may contain imports and declarations")
    if not changes:
        raise ValueError("A Python module fragment needs a named declaration")
    name, content = changes[0]
    changes[0] = (name, "".join(imports) + content)
    return changes


def replace_symbol(source, qualified_name, replacement, *, before_main=False):
    names = qualified_name.split(".")
    if not 1 <= len(names) <= 2 or not all(name.isidentifier() for name in names):
        raise ValueError("Expected a Python function, class, or Class.method name")
    body = textwrap.dedent(replacement).strip() + "\n"
    try:
        parsed = ast.parse(body)
        tree = ast.parse(source)
    except (SyntaxError, RecursionError) as exc:
        raise ValueError(f"Invalid Python symbol edit: {exc}") from exc
    imports = [node for node in parsed.body if isinstance(node, (ast.Import, ast.ImportFrom))]
    incoming = [node for node in parsed.body if not isinstance(node, (ast.Import, ast.ImportFrom))]
    if (len(incoming) != 1 or declaration(incoming, names[-1]) is None
            or (len(names) == 2 and isinstance(incoming[0], ast.ClassDef))):
        raise ValueError(f"Supply one declaration named {names[-1]}")
    node = incoming[0]
    first = min([node.lineno] + [decorator.lineno for decorator in node.decorator_list])
    if imports:
        body = "".join(body.splitlines(keepends=True)[first - 1:node.end_lineno])
        data = insert_imports(source.encode(), tree, (ast.unparse(statement) for statement in imports))
        source = data.decode()
        tree = ast.parse(source)
    lines = source.splitlines(keepends=True)
    newline = "\r\n" if "\r\n" in source else "\n"
    parent = declaration(tree.body, names[0]) if len(names) == 2 else None
    if len(names) == 2 and not isinstance(parent, ast.ClassDef):
        raise ValueError(f"Class does not exist: {names[0]}")
    target = declaration(parent.body if parent else tree.body, names[-1])
    if target is not None:
        first = min([target.lineno] + [decorator.lineno for decorator in target.decorator_list]) - 1
        end = target.end_lineno
        before = "".join(lines[:first])
        indent = lines[first][:len(lines[first]) - len(lines[first].lstrip())]
        after = "".join(lines[end:])
    else:
        guard = entry_guard(tree.body) if before_main and parent is None else None
        end = len(lines)
        if parent is not None:
            end = parent.end_lineno
        elif guard is not None:
            end = guard.lineno - 1
        before, after = "".join(lines[:end]), "".join(lines[end:])
        if guard:
            after = newline + after
        if before:
            before += newline if before.endswith("\n") else newline * 2
        if parent is not None:
            first_line = lines[parent.body[0].lineno - 1]
            indent = first_line[:len(first_line) - len(first_line.lstrip())]
            if not indent:
                raise ValueError("Cannot append to an inline class body")
        else:
            indent = ""
    if newline == "\r\n":
        # Existing content stays byte-for-byte unchanged outside the declaration.
        body = body.replace("\n", newline)
    return before + textwrap.indent(body, indent) + after


def recover_indented_method(source, replacement):
    """Recognize a single indented method submitted as a full module."""
    if not replacement.strip() or not replacement.lstrip("\n\r").startswith((" ", "\t")):
        return replacement
    try:
        compile(replacement, "<candidate>", "exec")
    except IndentationError:
        pass
    except SyntaxError:
        return replacement
    else:
        return replacement
    try:
        nodes = ast.parse(textwrap.dedent(replacement)).body
        existing = ast.parse(source).body
    except (SyntaxError, RecursionError):
        return replacement
    if len(nodes) != 1 or not isinstance(nodes[0], (ast.FunctionDef, ast.AsyncFunctionDef)):
        return replacement
    owners = [node for node in existing if isinstance(node, ast.ClassDef)]
    if len(owners) != 1:
        return replacement
    method = nodes[0]
    first_arg = (method.args.posonlyargs + method.args.args)[:1]
    if not first_arg or first_arg[0].arg not in ("self", "cls"):
        return replacement
    return replace_symbol(source, f"{owners[0].name}.{method.name}", replacement)
