"""Interpret bounded scalar rules for the counterfactual prediction study."""

import ast
import operator


BINARY = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv}
COMPARE = {ast.Eq: operator.eq, ast.NotEq: operator.ne, ast.Lt: operator.lt, ast.LtE: operator.le,
           ast.Gt: operator.gt, ast.GtE: operator.ge}
UNARY = {ast.USub: operator.neg, ast.UAdd: operator.pos}
FUNCTIONS = {"round": (round, (1, 2)), "abs": (abs, (1,)), "min": (min, (2,)), "max": (max, (2,))}
NODES = (ast.Expression, ast.Constant, ast.Name, ast.Load, ast.BinOp, ast.UnaryOp, ast.IfExp,
         ast.BoolOp, ast.And, ast.Or, ast.Not, ast.Compare, ast.Call, *BINARY, *COMPARE, *UNARY)


def number(value):
    if type(value) not in (int, float):
        raise ValueError("Arithmetic requires numbers")
    if type(value) is int and value.bit_length() > 2048:
        raise ValueError("Integer exceeds the rule limit")
    return value


def compile_rule(source, variables, *, numerical=False):
    if type(source) is not str or len(source) > 1500:
        raise ValueError("Rule must be a bounded expression string")
    tree = ast.parse(source.strip(), mode="eval")
    nodes = list(ast.walk(tree))
    if len(nodes) > 160:
        raise ValueError("Rule has too many nodes")
    allowed_nodes = (*NODES, ast.Pow) if numerical else NODES
    function_names = FUNCTIONS.keys() if numerical else {"round"}
    for node in nodes:
        if type(node) not in allowed_nodes:
            raise ValueError(f"Unsupported expression node {type(node).__name__}")
        if isinstance(node, ast.Name) and node.id not in variables and node.id not in function_names:
            raise ValueError(f"Unknown name {node.id}")
        if isinstance(node, ast.Constant):
            if node.value is None or type(node.value) is bool:
                continue
            if type(node.value) is str and len(node.value) <= 32:
                continue
            number(node.value)
        if isinstance(node, ast.Call):
            if not isinstance(node.func, ast.Name) or node.func.id not in function_names or node.keywords:
                raise ValueError("Unsupported function call")
            arities = FUNCTIONS[node.func.id][1] if numerical else (1,)
            if len(node.args) not in arities:
                raise ValueError("Unsupported argument count")
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Pow):
            if not isinstance(node.right, ast.Constant) or type(node.right.value) is not int or node.right.value != 2:
                raise ValueError("The exponent must be the literal 2")
    return tree.body


def evaluate(node, inputs, *, numerical=False):
    def child(expression):
        return evaluate(expression, inputs, numerical=numerical)

    if isinstance(node, ast.Constant):
        return node.value
    if isinstance(node, ast.Name):
        if node.id not in inputs:
            raise ValueError(f"Name {node.id} requires an input")
        return inputs[node.id]
    if isinstance(node, ast.BinOp):
        left = number(child(node.left))
        right = number(child(node.right))
        operation = operator.pow if numerical and isinstance(node.op, ast.Pow) else BINARY[type(node.op)]
        return number(operation(left, right))
    if isinstance(node, ast.UnaryOp):
        value = child(node.operand)
        return not value if isinstance(node.op, ast.Not) else UNARY[type(node.op)](number(value))
    if isinstance(node, ast.IfExp):
        branch = node.body if child(node.test) else node.orelse
        return child(branch)
    if isinstance(node, ast.BoolOp):
        conjunction = isinstance(node.op, ast.And)
        for operand in node.values:
            value = child(operand)
            if bool(value) != conjunction:
                break
        return value if numerical else bool(value)
    if isinstance(node, ast.Compare):
        left = child(node.left)
        for comparison, expression in zip(node.ops, node.comparators, strict=True):
            right = child(expression)
            if not COMPARE[type(comparison)](left, right):
                return False
            left = right
        return True
    if isinstance(node, ast.Call):
        values = [number(child(argument)) for argument in node.args]
        if node.func.id == "round" and len(values) == 2:
            digits = values[1]
            if type(digits) is not int or not -16 <= digits <= 16:
                raise ValueError("round precision exceeds the rule limit")
        return number(FUNCTIONS[node.func.id][0](*values))
    raise ValueError("Unexpected expression node")
