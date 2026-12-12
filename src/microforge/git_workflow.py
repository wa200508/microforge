"""Compile a declarative local Git workflow into a repository-scoped script."""
import keyword
import re

from .workspace import parse_json, safe_path

GUIDANCE = """
For a task that asks for a Python function automating a local Git workflow,
you may instead return a JSON object with git_workflow. Its value has path,
function, repo_argument, and operations. Operations are arrays:
["switch", branch], ["cherry-pick", ref], or ["tag", name, message] (annotated).
List exactly the required operations in order. A cherry-pick already creates a
commit. Every operation is scoped to the supplied repository argument.
"""
REF = re.compile(r"[A-Za-z0-9][A-Za-z0-9._/-]{0,127}\Z")


def valid_ref(value):
    return (isinstance(value, str) and REF.fullmatch(value) and ".." not in value
            and all(part and not part.startswith(".") and not part.endswith((".", ".lock"))
                    for part in value.split("/")))


def symbol_block(reply):
    document = parse_json(reply)
    if not isinstance(document, dict) or document.keys() != {"git_workflow"}:
        raise ValueError("Expected a git_workflow object")
    recipe = document["git_workflow"]
    if not isinstance(recipe, dict) or recipe.keys() != {"path", "function", "repo_argument", "operations"}:
        raise ValueError("A Git workflow needs path, function, repo_argument, and operations")
    path = safe_path(recipe["path"])
    function, argument = recipe["function"], recipe["repo_argument"]
    if (not path.endswith(".py") or argument == "subprocess"
            or any(not isinstance(name, str) or not name.isidentifier() or keyword.iskeyword(name)
                   for name in (function, argument))):
        raise ValueError("A Git workflow needs a Python file and valid function and argument names")
    operations = recipe["operations"]
    if not isinstance(operations, list) or not 1 <= len(operations) <= 12:
        raise ValueError("A Git workflow needs 1 to 12 local operations")

    lines = [f"def {function}({argument}):", "    import subprocess", ""]
    for entry in operations:
        if not isinstance(entry, list) or len(entry) < 2 or not valid_ref(entry[1]):
            raise ValueError("Each operation must name one valid Git ref")
        operation, ref, *other = entry
        if operation in ("switch", "cherry-pick") and not other:
            args = (operation, ref)
        elif operation == "tag" and len(other) == 1 and isinstance(other[0], str) and 1 <= len(other[0]) <= 160:
            args = ("tag", "-a", ref, "-m", other[0])
        else:
            raise ValueError("Supported operations are switch, cherry-pick, and annotated tag")
        tail = ", ".join(repr(arg) for arg in args)
        lines.append(f'    subprocess.run(["git", "-C", str({argument}), {tail}], check=True)')
    code = "\n".join(lines) + "\n"
    return f"<<<PYTHON {path}:{function}>>>\n{code}<<<END>>>"
