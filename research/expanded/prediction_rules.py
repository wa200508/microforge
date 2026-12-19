"""Interpret bounded scalar rules for the counterfactual prediction study."""

import ast
import operator


BINARY = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv}
COMPARE = {ast.Eq: operator.eq, ast.NotEq: operator.ne, ast.Lt: operator.lt, ast.LtE: operator.le,
           ast.Gt: operator.gt, ast.GtE: operator.ge}
UNARY = {ast.USub: operator.neg, ast.UAdd: operator.pos}
NODES = (ast.Expression, ast.Constant, ast.Name, ast.Load, ast.BinOp, ast.UnaryOp, ast.IfExp,
         ast.BoolOp, ast.And, ast.Or, ast.Not, ast.Compare, ast.Call, *BINARY, *COMPARE, *UNARY)


def number(value):
    if type(value) not in (int, float):
        raise ValueError("Arithmetic requires numbers")
    if type(value) is int and value.bit_length() > 2048:
        raise ValueError("Integer exceeds the rule limit")
    return value


def compile_rule(source, variables):
    if type(source) is not str or len(source) > 1500:
        raise ValueError("Rule must be a bounded expression string")
    tree = ast.parse(source.strip(), mode="eval")
    nodes = list(ast.walk(tree))
    if len(nodes) > 160:
        raise ValueError("Rule has too many nodes")
    for node in nodes:
        if type(node) not in NODES:
            raise ValueError(f"Unsupported expression node {type(node).__name__}")
        if isinstance(node, ast.Name) and node.id not in variables and node.id != "round":
            raise ValueError(f"Unknown name {node.id}")
        if isinstance(node, ast.Constant):
            if node.value is None or type(node.value) is bool:
                continue
            if type(node.value) is str and len(node.value) <= 32:
                continue
            number(node.value)
        if isinstance(node, ast.Call) and not (isinstance(node.func, ast.Name) and node.func.id == "round"
                                               and len(node.args) == 1 and not node.keywords):
            raise ValueError("Only round with one positional argument is supported")
    return tree.body


def evaluate(node, inputs):
    if isinstance(node, ast.Constant):
        return node.value
    if isinstance(node, ast.Name):
        if node.id not in inputs:
            raise ValueError(f"Name {node.id} requires an input")
        return inputs[node.id]
    if isinstance(node, ast.BinOp):
        left = number(evaluate(node.left, inputs))
        right = number(evaluate(node.right, inputs))
        return number(BINARY[type(node.op)](left, right))
    if isinstance(node, ast.UnaryOp):
        value = evaluate(node.operand, inputs)
        return not value if isinstance(node.op, ast.Not) else UNARY[type(node.op)](number(value))
    if isinstance(node, ast.IfExp):
        branch = node.body if evaluate(node.test, inputs) else node.orelse
        return evaluate(branch, inputs)
    if isinstance(node, ast.BoolOp):
        results = (bool(evaluate(value, inputs)) for value in node.values)
        return all(results) if isinstance(node.op, ast.And) else any(results)
    if isinstance(node, ast.Compare):
        left = evaluate(node.left, inputs)
        for comparison, expression in zip(node.ops, node.comparators, strict=True):
            right = evaluate(expression, inputs)
            if not COMPARE[type(comparison)](left, right):
                return False
            left = right
        return True
    if isinstance(node, ast.Call):
        return number(round(number(evaluate(node.args[0], inputs))))
    raise ValueError("Unexpected expression node")
