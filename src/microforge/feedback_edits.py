"""Apply narrow mechanical repairs described by executable test evidence."""
import ast
import json
import textwrap

from .git_workflow import valid_ref

PREFIX = "MICROFORGE_DIAGNOSTIC "


def locate(report, changed):
    path, function = report.get("path"), report.get("function")
    if (not isinstance(path, str) or not path.endswith(".py")
            or not isinstance(function, str) or path not in changed):
        return None
    data, mode = changed[path]
    if len(data) > 128_000:
        return None
    tree = ast.parse(data.decode("utf-8"))
    definitions = [node for node in tree.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
                   and node.name == function]
    if len(definitions) != 1:
        return None
    return path, data, mode, definitions[0]


def span(lines, node):
    start = sum(map(len, lines[:node.lineno - 1])) + node.col_offset
    end = sum(map(len, lines[:node.end_lineno - 1])) + node.end_col_offset
    return start, end


def integer_limit(report, data, owner):
    parameter, maximum = report.get("parameter"), report.get("maximum")
    if (not isinstance(parameter, str) or type(maximum) is not int
            or not -(2**63) <= maximum < 2**63):
        return None
    args = owner.args.posonlyargs + owner.args.args + owner.args.kwonlyargs
    if parameter not in {argument.arg for argument in args}:
        return None
    for statement in owner.body:
        if isinstance(statement, ast.Expr) and isinstance(statement.value, ast.Constant):
            continue  # A module function can start with a docstring.
        if not isinstance(statement, ast.If) or statement.orelse or len(statement.body) != 1:
            return None
        action = statement.body[0]
        if not (isinstance(action, ast.Raise) and isinstance(action.exc, ast.Call)
                and isinstance(action.exc.func, ast.Name) and action.exc.func.id == "ValueError"):
            return None
        test = statement.test
        if parameter not in {node.id for node in ast.walk(test) if isinstance(node, ast.Name)}:
            return None
        start, end = span(data.splitlines(keepends=True), test)
        condition = f"({ast.unparse(test)}) or {parameter} > {maximum}".encode()
        return data[:start] + condition + data[end:]
    return None


def repeat_batches(report, data, owner):
    method = report.get("acquire")
    if not isinstance(method, str) or not method.isidentifier():
        return None
    for assignment, loop in zip(owner.body, owner.body[1:]):
        if not isinstance(assignment, ast.Assign) or len(assignment.targets) != 1:
            continue
        name, call = assignment.targets[0], assignment.value
        if (not isinstance(name, ast.Name) or not isinstance(call, ast.Call)
                or not isinstance(call.func, ast.Attribute) or call.func.attr != method
                or not isinstance(loop, ast.For) or loop.orelse
                or not isinstance(loop.iter, ast.Name) or loop.iter.id != name.id
                or assignment.end_lineno >= loop.lineno):
            continue
        lines = data.splitlines(keepends=True)
        indent = lines[assignment.lineno - 1][:assignment.col_offset]
        if indent.strip() or b"\t" in indent:
            return None
        newline = b"\r\n" if b"\r\n" in data else b"\n"
        header = indent + f"while ({name.id} := {ast.unparse(call)}):".encode() + newline
        body = [b"    " + line if line.strip() else line
                for line in lines[assignment.end_lineno:loop.end_lineno]]
        return b"".join([*lines[:assignment.lineno - 1], header, *body, *lines[loop.end_lineno:]])
    return None


def git_call(statement):
    if not isinstance(statement, ast.Expr) or not isinstance(statement.value, ast.Call):
        return None
    call = statement.value
    function = call.func
    if (not isinstance(function, ast.Attribute) or function.attr != "run"
            or not isinstance(function.value, ast.Name) or function.value.id != "subprocess"
            or not call.args or not isinstance(call.args[0], ast.List)):
        return None
    arguments = call.args[0].elts
    if not arguments or not isinstance(arguments[0], ast.Constant) or arguments[0].value != "git":
        return None
    index = 3 if len(arguments) > 3 and isinstance(arguments[1], ast.Constant) and arguments[1].value == "-C" else 1
    tail = arguments[index:]
    if not tail or not all(isinstance(arg, ast.Constant) and isinstance(arg.value, str) for arg in tail):
        return None
    scope = tuple(ast.dump(arg) for arg in (*arguments[:index], *call.args[1:], *call.keywords))
    return tail[0], [arg.value for arg in tail], scope


def linear_git_backport(_report, data, owner):
    lines = data.splitlines(keepends=True)
    for index, statement in enumerate(owner.body):
        operation = git_call(statement)
        if not operation:
            continue
        verb, args, scope = operation
        if len(args) != 2 or args[0] != "merge" or not valid_ref(args[1]):
            continue
        start, end = span(lines, verb)
        original = data
        if index + 1 < len(owner.body):
            next_statement = owner.body[index + 1]
            following = git_call(next_statement)
            if (following and following[2] == scope and len(following[1]) == 3
                    and following[1][:2] == ["commit", "-m"]
                    and statement.end_lineno < next_statement.lineno):
                leading = lines[next_statement.lineno - 1][:next_statement.col_offset]
                trailing = lines[next_statement.end_lineno - 1][next_statement.end_col_offset:].strip()
                if not leading.strip() and (not trailing or trailing.startswith(b"#")):
                    original = b"".join([*lines[:next_statement.lineno - 1], *lines[next_statement.end_lineno:]])
        return original[:start] + b'"cherry-pick"' + original[end:]
    return None


def wrap_return_value(report, data, owner):
    callee, field = report.get("callee"), report.get("field")
    if (not isinstance(callee, str) or not all(part.isidentifier() for part in callee.split("."))
            or not isinstance(field, str) or not 1 <= len(field) <= 128):
        return None
    statements = list(owner.body)
    values = []
    while statements:
        node = statements.pop()
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)):
            continue
        if (isinstance(node, ast.Return) and isinstance(node.value, ast.Call)
                and ast.unparse(node.value.func) == callee):
            values.append(node.value)
        statements.extend(ast.iter_child_nodes(node))
    if len(values) != 1:
        return None
    start, end = span(data.splitlines(keepends=True), values[0])
    return data[:start] + f"{{{field!r}: ".encode() + data[start:end] + b"}" + data[end:]


def array_pairs(_report, data, owner):
    matches = []
    for node in ast.walk(owner):
        if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "list"
                and len(node.args) == 1 and not node.keywords):
            items = node.args[0]
            if (isinstance(items, ast.Call) and isinstance(items.func, ast.Attribute)
                    and items.func.attr == "items" and not items.args and not items.keywords):
                matches.append((node, items))
    if len(matches) != 1:
        return None
    target, items = matches[0]
    start, end = span(data.splitlines(keepends=True), target)
    replacement = f"[list(_item) for _item in {ast.unparse(items)}]".encode()
    return data[:start] + replacement + data[end:]


def mapping_columns(_report, data, owner):
    def column(node, method):
        if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "list"
                and len(node.args) == 1 and not node.keywords):
            return None
        value = node.args[0]
        if (isinstance(value, ast.Call) and isinstance(value.func, ast.Attribute) and value.func.attr == method
                and not value.args and not value.keywords and isinstance(value.func.value, (ast.Name, ast.Subscript))):
            return ast.unparse(value.func.value)
        return None

    matches = []
    for node in ast.walk(owner):
        if not isinstance(node, ast.List) or len(node.elts) != 2:
            continue
        mapping = column(node.elts[0], "keys")
        if mapping and mapping == column(node.elts[1], "values"):
            matches.append((node, mapping))
    if len(matches) != 1:
        return None
    target, mapping = matches[0]
    start, end = span(data.splitlines(keepends=True), target)
    replacement = f"[list(_item) for _item in ({mapping}).items()]".encode()
    return data[:start] + replacement + data[end:]


def strict_integer_type(report, data, owner):
    name = report.get("parameter")
    arguments = owner.args.posonlyargs + owner.args.args + owner.args.kwonlyargs
    if name not in [arg.arg for arg in arguments]:
        return None
    matches = []
    for statement in owner.body:
        if not isinstance(statement, ast.If):
            continue
        for node in ast.walk(statement.test):
            if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "isinstance"
                    and len(node.args) == 2 and not node.keywords
                    and all(isinstance(arg, ast.Name) for arg in node.args)
                    and [arg.id for arg in node.args] == [name, "int"]):
                matches.append(node)
    if len(matches) != 1:
        return None
    start, end = span(data.splitlines(keepends=True), matches[0])
    return data[:start] + f"(type({name}) is int)".encode() + data[end:]


def preserve_inner_iteration(_report, data, owner):
    matches = set()
    for loop in ast.walk(owner):
        if not isinstance(loop, ast.For):
            continue
        for nested in ast.walk(loop):
            if nested is loop or not isinstance(nested, ast.For):
                continue
            sort = nested.iter
            if (isinstance(sort, ast.Call) and isinstance(sort.func, ast.Name) and sort.func.id == "sorted"
                    and len(sort.args) == 1 and not sort.keywords):
                matches.add(sort)
    if len(matches) != 1:
        return None
    target = matches.pop()
    start, end = span(data.splitlines(keepends=True), target)
    return data[:start] + ast.unparse(target.args[0]).encode() + data[end:]


def reuse_dependency(report, data, owner):
    parameter, method = report.get("parameter"), report.get("method")
    arguments = owner.args.posonlyargs + owner.args.args + owner.args.kwonlyargs
    if parameter not in [arg.arg for arg in arguments] or not isinstance(method, str) or not method.isidentifier():
        return None
    matches = []
    for statement in owner.body:
        if not isinstance(statement, ast.Assign) or len(statement.targets) != 1:
            continue
        name, constructor = statement.targets[0], statement.value
        if (not isinstance(name, ast.Name) or not isinstance(constructor, ast.Call)
                or not isinstance(constructor.func, ast.Name) or not constructor.func.id[:1].isupper()):
            continue
        if not any(isinstance(node, ast.Name) and node.id == parameter
                   for argument in (*constructor.args, *(item.value for item in constructor.keywords))
                   for node in ast.walk(argument)):
            continue
        if any(isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == method
               and isinstance(node.func.value, ast.Name) and node.func.value.id == name.id
               for node in ast.walk(owner)):
            matches.append(constructor)
    if len(matches) != 1:
        return None
    start, end = span(data.splitlines(keepends=True), matches[0])
    return data[:start] + parameter.encode() + data[end:]


def isolate_handlers(report, data, owner):
    calls, errors = report.get("calls"), report.get("exceptions")
    if (not isinstance(calls, list) or not isinstance(errors, list) or len(calls) != 2 or len(errors) != 2
            or any(not isinstance(name, str) or not name.isidentifier() for name in calls + errors)
            or calls[0] == calls[1] or errors[0] == errors[1]):
        return None

    def called_name(statement):
        expression = statement.value if isinstance(statement, ast.Expr) else None
        if isinstance(expression, ast.Call):
            if isinstance(expression.func, ast.Name):
                return expression.func.id
            if isinstance(expression.func, ast.Attribute):
                return expression.func.attr
        return None

    def exception_name(handler):
        if isinstance(handler.type, ast.Name):
            return handler.type.id
        if isinstance(handler.type, ast.Attribute) and isinstance(handler.type.value, ast.Name):
            return handler.type.attr
        return None

    matches = []
    for node in ast.walk(owner):
        if (isinstance(node, ast.Try) and not (node.orelse or node.finalbody)
                and len(node.handlers) == 2 and len(node.body) >= 2
                and [called_name(statement) for statement in node.body[:2]] == calls
                and [exception_name(handler) for handler in node.handlers] == errors):
            matches.append(node)
    if len(matches) != 1:
        return None
    node = matches[0]
    lines = data.splitlines(keepends=True)
    indent = lines[node.lineno - 1][:node.col_offset]
    if indent.strip() or b"\t" in indent:
        return None
    remainder = ast.Try(body=node.body[1:], handlers=node.handlers[1:], orelse=[], finalbody=[])
    narrowed = ast.Try(body=node.body[:1], handlers=node.handlers[:1], orelse=[remainder], finalbody=[])
    newline = "\r\n" if b"\r\n" in data else "\n"
    replacement = textwrap.indent(ast.unparse(narrowed), indent.decode()).replace("\n", newline).encode()
    return b"".join([*lines[:node.lineno - 1], replacement, newline.encode(), *lines[node.end_lineno:]])


REPAIRS = {
    "integer_upper_bound": ("integer_bound_repair", integer_limit),
    "exhaust_batches": ("batch_loop_repair", repeat_batches),
    "linear_git_backport": ("git_backport_repair", linear_git_backport),
    "wrap_return_value": ("return_shape_repair", wrap_return_value),
    "json_array_pairs": ("array_pairs_repair", array_pairs),
    "mapping_columns_as_pairs": ("mapping_columns_repair", mapping_columns),
    "exact_integer_type": ("integer_type_repair", strict_integer_type),
    "preserve_inner_iteration": ("inner_iteration_order_repair", preserve_inner_iteration),
    "use_injected_dependency": ("reuse_dependency_repair", reuse_dependency),
    "scope_exception_handlers": ("isolate_handlers_repair", isolate_handlers),
}


def proposal(output, changed, attempted=()):
    for line in reversed(output.splitlines()):
        if not line.startswith(PREFIX):
            continue
        try:
            report = json.loads(line[len(PREFIX):])
            if not isinstance(report, dict) or not isinstance(report.get("kind"), str):
                continue
            name, rewrite = REPAIRS.get(report["kind"], (None, None))
            binding = locate(report, changed) if rewrite is not None and name not in attempted else None
            if binding is None:
                continue
            path, data, mode, owner = binding
            patched = rewrite(report, data, owner)
        except (ValueError, TypeError, SyntaxError, RecursionError):
            continue
        if patched is not None and patched != data:
            return name, {path: (patched, mode)}
    return None
