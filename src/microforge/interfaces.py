"""Recover original Python entry points for a repair prompt."""
import ast


def declarations(data):
    try:
        tree = ast.parse(data)
    except (SyntaxError, ValueError, RecursionError):
        return []
    interfaces = []
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and not node.name.startswith("_"):
            interfaces.append(f"def {node.name}({ast.unparse(node.args)})")
        if isinstance(node, ast.ClassDef) and not node.name.startswith("_"):
            for method in node.body:
                if isinstance(method, (ast.FunctionDef, ast.AsyncFunctionDef)) and (
                        not method.name.startswith("_") or method.name == "__init__"):
                    interfaces.append(f"def {node.name}.{method.name}({ast.unparse(method.args)})")
    for node in ast.walk(tree):
        if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                and node.func.attr == "add_argument" and node.args
                and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str)):
            interfaces.append(ast.unparse(node))
    return interfaces


def changed_interfaces(original, candidate, paths):
    notes = []
    for path in sorted(paths):
        if not path.endswith(".py") or path not in original:
            continue
        old = declarations(original[path][0])
        latest = set(declarations(candidate[path][0]))
        notes.extend(f"{path}: {signature}" for signature in old if signature not in latest)
    return "\n".join(notes)[:1200]
