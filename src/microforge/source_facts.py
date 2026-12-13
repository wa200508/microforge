"""Extract Python source patterns that can guide citation retrieval."""

import ast


def observable_patterns(data):
    """Describe local syntax for constructor returns and calls following a lookup."""
    try:
        tree = ast.parse(data)
    except (SyntaxError, ValueError, RecursionError):
        return {}
    classes = {node.name for node in tree.body if isinstance(node, ast.ClassDef)}
    patterns = {}
    for function in tree.body:
        if not isinstance(function, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        facts = []
        lookups = {}
        for statement in function.body:
            if isinstance(statement, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                lookups.pop(statement.name, None)
                continue
            if isinstance(statement, ast.Return) and isinstance(statement.value, ast.Call):
                callee = statement.value.func
                if isinstance(callee, ast.Name) and callee.id in classes:
                    facts.append(f"returns constructed {callee.id} at line {statement.lineno}")
            if isinstance(statement, (ast.Assign, ast.Expr, ast.Return)) and isinstance(statement.value, ast.Call):
                callee = statement.value.func
                if isinstance(callee, ast.Name) and callee.id in lookups:
                    facts.append(f"dispatches by calling {callee.id} from a lookup on line {lookups[callee.id]}")
            for node in ast.walk(statement):
                if isinstance(node, ast.Name) and isinstance(node.ctx, (ast.Store, ast.Del)):
                    lookups.pop(node.id, None)
            if isinstance(statement, ast.Assign) and len(statement.targets) == 1 and isinstance(statement.targets[0], ast.Name):
                value = statement.value
                if isinstance(value, ast.Subscript) or (isinstance(value, ast.Call) and isinstance(value.func, ast.Attribute)
                                                       and value.func.attr == "get"):
                    lookups[statement.targets[0].id] = statement.lineno
        if facts:
            patterns[function.name] = list(dict.fromkeys(facts))
    return patterns
