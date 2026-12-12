"""Enumerate small Python guard repairs for counterexample-driven debugging."""
import ast
import re
from pathlib import PurePosixPath
from time import monotonic

TEST_NAME = re.compile(r"(?:^|[_.-])(?:tests?|smoke)(?:[_.-]|$)")
NEIGHBORS = {
    ast.Lt: "<=", ast.LtE: "<", ast.Gt: ">=", ast.GtE: ">",
    ast.Eq: "!=", ast.NotEq: "==", ast.Is: "is not", ast.IsNot: "is",
    ast.In: "not in", ast.NotIn: "in",
}


def comparison_variants(test, preceding):
    if not isinstance(test, ast.Compare) or len(test.ops) != 1:
        return
    left, right = ast.unparse(test.left), ast.unparse(test.comparators[0])
    op = type(test.ops[0])
    if op in (ast.In, ast.NotIn) and isinstance(test.comparators[0], (ast.Name, ast.Attribute)):
        # A lazy cache or queue may leave obsolete values in its iteration order.
        # Compare the local value with the current mapping entry by identity.
        comparison = "is" if op is ast.In else "is not"
        for statement in reversed(preceding):
            if isinstance(statement, ast.Assign) and isinstance(statement.value, ast.Call):
                for target in statement.targets:
                    if isinstance(target, ast.Name):
                        yield f"{right}.get({left}) {comparison} {target.id}"
    if op in NEIGHBORS:
        yield f"({left}) {NEIGHBORS[op]} ({right})"


def guard_variants(data):
    try:
        tree = ast.parse(data.decode("utf-8"))
    except (ValueError, SyntaxError, RecursionError):
        return
    ends = [0]
    for line in data.splitlines(keepends=True):
        ends.append(ends[-1] + len(line))
    for owner in ast.walk(tree):
        for _, body in ast.iter_fields(owner):
            if not isinstance(body, list):
                continue
            for index, node in enumerate(body):
                if not isinstance(node, ast.If):
                    continue
                test = node.test
                start = ends[test.lineno - 1] + test.col_offset
                end = ends[test.end_lineno - 1] + test.end_col_offset
                for variant in comparison_variants(test, body[:index]):
                    yield data[:start] + variant.encode() + data[end:]


def candidates(files, task, argv, deadline, limit=12):
    verifier_names = {PurePosixPath(arg).name for arg in argv}
    paths = sorted(files, key=lambda path: (PurePosixPath(path).name not in task, path))
    emitted = 0
    for path in paths:
        if monotonic() >= deadline:
            return
        parts = PurePosixPath(path).parts
        if (not path.endswith(".py") or parts[-1] in verifier_names
                or any(TEST_NAME.search(part) for part in parts)):
            continue
        data, mode = files[path]
        if len(data) > 128_000:
            continue
        for candidate in guard_variants(data):
            if emitted == limit:
                return
            emitted += 1
            yield {path: (candidate, mode)}
