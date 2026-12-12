"""Compile a state-guarded, idempotent debit on a signed journal."""
import ast
import json
import keyword
import re
from pathlib import PurePosixPath

from .workspace import parse_json, safe_path

GUIDANCE = """
For a debit recorded as a negative entry in an existing ledger, prefer a
<<<LEDGER_DEBIT file.py:Class.method>>> block with a JSON object and <<<END>>>.
Use arguments [identity, request_key, amount], lookup (existing object's lookup
method below self, as a dotted name), state [field, eligible value], ledger
(attribute below self), entries (key index on ledger), balance and record
(ledger methods), entry_identity and entry_amount (fields on a prior entry).
The generated method checks eligibility, accepts only positive integer amounts,
checks an existing matching debit before the balance cap, records new debits,
and returns the positive amount. Edit the caller to meet its own return contract.
"""
RECIPE_GUIDANCE = """
Return only a JSON object with ledger_debit and route. The runtime generates the
ledger method and dispatch branch. Bind names from the task and source:
- ledger_debit: path (existing .py file), class (service receiving the new
  method), method, arguments (ordered new method names for object ID, request
  key, and amount), eligible (literal state permitting the debit), ledger
  (service attribute), balance and record (methods on that ledger).
- route: path (existing .py file), function, action, request_fields, return_field.
  request_fields is the ordered array of three request keys for object ID,
  request key, and amount. return_field is the response dictionary key. Use
  null for route if no dispatch change is needed.
The runtime reads the existing eligibility assignment, object lookup and
ledger balance calculation to recover their implementation bindings.
The runtime validates the amount, resolves idempotency before the balance cap,
records one negative journal entry, and returns the positive amount.
"""
FIELDS = {
    "arguments", "lookup", "state", "ledger", "entries", "balance", "record",
    "entry_identity", "entry_amount",
}
COMPACT_FIELDS = {"path", "class", "method", "arguments", "eligible", "ledger", "balance", "record"}


def identifier(value):
    return isinstance(value, str) and value.isidentifier() and not keyword.iskeyword(value)


def declaration(method, body):
    spec = json.loads(body)
    if not isinstance(spec, dict) or spec.keys() != FIELDS or not identifier(method):
        raise ValueError("Expected the existing interface bindings for a ledger debit")
    args, lookup, state = spec["arguments"], spec["lookup"], spec["state"]
    names = FIELDS - {"arguments", "lookup", "state"}
    if (not isinstance(args, list) or len(args) != 3 or not all(map(identifier, args))
            or len(set(args)) != 3 or any(arg in {"self", "type", "ValueError"} or arg.startswith("_") for arg in args)
            or not isinstance(lookup, str) or not all(map(identifier, lookup.split(".")))
            or not all(identifier(spec[name]) for name in names)
            or not isinstance(state, list) or len(state) != 2 or not identifier(state[0])
            or not isinstance(state[1], str) or not state[1] or len(state[1]) > 128):
        raise ValueError("Invalid names, arguments, or eligibility state for the ledger debit")

    identity, key, amount = args
    field, eligible = state
    return f"""def {method}(self, {identity}, {key}, {amount}):
    if type({amount}) is not int or {amount} <= 0:
        raise ValueError("amount must be a positive integer")
    _object = self.{lookup}({identity})
    if _object.{field} != {eligible!r}:
        raise ValueError("entry is not eligible")
    _ledger = self.{spec["ledger"]}
    _existing = _ledger.{spec["entries"]}.get({key})
    if _existing is not None:
        if _existing.{spec["entry_identity"]} != {identity} or _existing.{spec["entry_amount"]} != -{amount}:
            raise ValueError("idempotency key reused")
        return {amount}
    if {amount} > _ledger.{spec["balance"]}({identity}):
        raise ValueError("insufficient balance")
    _ledger.{spec["record"]}({key}, {identity}, -{amount})
    return {amount}
"""


def recipe_blocks(reply, original, task):
    document = parse_json(reply)
    if not isinstance(document, dict) or document.keys() != {"ledger_debit", "route"}:
        raise ValueError("Expected ledger_debit and route bindings")
    spec = document["ledger_debit"]
    if not isinstance(spec, dict) or spec.keys() not in (COMPACT_FIELDS, FIELDS | {"path", "class", "method"}):
        raise ValueError("Expected a ledger method target and all binding fields")
    path, owner, method = python_path(spec["path"], original), spec["class"], spec["method"]
    if not all(map(identifier, (owner, method))):
        raise ValueError("Expected class and method names for the ledger target")
    if spec.keys() == COMPACT_FIELDS:
        if isinstance(spec["ledger"], str):
            spec = spec | {"ledger": spec["ledger"].removeprefix("self.")}
        try:
            bindings = existing_bindings(original, path, spec)
        except ValueError as failure:
            recovered = recover_service(task, document["route"], spec, original)
            if recovered is None:
                raise failure
            spec, bindings = recovered
            path, owner, method = spec["path"], spec["class"], spec["method"]
        spec = spec | bindings
    bindings = json.dumps({name: spec[name] for name in sorted(FIELDS)})
    blocks = f"<<<LEDGER_DEBIT {path}:{owner}.{method}>>>\n{bindings}\n<<<END>>>\n"
    if document["route"] is not None:
        blocks += dispatch_block(document["route"], original, method)
    return blocks


def recover_service(task, route, proposal, original):
    """Bind a named service and the eligibility condition stated in the task."""
    if not isinstance(route, dict) or not identifier(route.get("action")):
        return None
    keys = route.get("request_fields")
    if not isinstance(keys, list) or len(keys) != 3 or not all(map(identifier, keys)):
        return None
    eligibility = re.findall(r"\bonly\b([^.!?\n]{1,120})\b(?:eligible|allowed)\b", task, re.IGNORECASE)
    if len(eligibility) != 1:
        return None
    states = set(re.findall(r"[A-Za-z_]\w*", eligibility[0]))
    named_classes = set(re.findall(r"[A-Za-z_]\w*", task))
    candidates = []
    method = route["action"]
    remaining = 256_000
    for path, (data, _) in sorted(original.items()):
        if not path.endswith(".py") or len(data) > remaining:
            continue
        remaining -= len(data)
        try:
            module = python_tree(original, path)
        except ValueError:
            continue
        for owner in module.body:
            if not isinstance(owner, ast.ClassDef) or owner.name not in named_classes:
                continue
            if any(isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == method
                   for node in owner.body):
                continue
            attributes = {target.attr for node in ast.walk(owner) if isinstance(node, ast.Assign)
                          and isinstance(node.value, ast.Call) for target in node.targets
                          if isinstance(target, ast.Attribute) and isinstance(target.value, ast.Name)
                          and target.value.id == "self"}
            for eligible in sorted(states):
                try:
                    service_lookup(owner, eligible)
                except ValueError:
                    continue
                for ledger in sorted(attributes):
                    spec = proposal | {"path": path, "class": owner.name, "method": method,
                                       "arguments": keys, "ledger": ledger, "eligible": eligible}
                    try:
                        bindings = existing_bindings(original, path, spec)
                    except ValueError:
                        continue
                    candidates.append((spec, bindings))
    return candidates[0] if len(candidates) == 1 else None


def python_path(path, original):
    path = safe_path(path)
    if not PurePosixPath(path).suffix and path + ".py" in original:
        path += ".py"
    if path not in original or not path.endswith(".py"):
        raise ValueError(f"Expected an existing Python file: {path}")
    return path


def python_tree(original, path):
    try:
        return ast.parse(original[path][0])
    except (SyntaxError, RecursionError) as exc:
        raise ValueError(f"Cannot inspect Python source: {path}") from exc


def class_node(module, name):
    classes = [node for node in module.body if isinstance(node, ast.ClassDef) and node.name == name]
    if len(classes) != 1:
        raise ValueError(f"Expected one existing class named {name}")
    return classes[0]


def service_lookup(owner, eligible):
    found = set()
    for method in owner.body:
        if not isinstance(method, ast.FunctionDef):
            continue
        lookups = {}
        for node in method.body:
            if not isinstance(node, ast.Assign) or len(node.targets) != 1:
                continue
            target = node.targets[0]
            if (isinstance(target, ast.Name) and isinstance(node.value, ast.Call)
                    and len(node.value.args) == 1 and not node.value.keywords):
                lookup = ast.unparse(node.value.func)
                if lookup.startswith("self.") and all(map(identifier, lookup.split("."))):
                    lookups[target.id] = lookup.removeprefix("self.")
            if (isinstance(target, ast.Attribute) and isinstance(target.value, ast.Name)
                    and target.value.id in lookups and isinstance(node.value, ast.Constant)
                    and node.value.value == eligible):
                found.add((lookups[target.value.id], target.attr))
    if len(found) != 1:
        raise ValueError(f"Cannot identify a unique service lookup setting eligibility to {eligible!r}")
    return found.pop()


def journal_class(owner, module, original, path, attribute):
    assignments = [node for node in ast.walk(owner) if isinstance(node, ast.Assign) and len(node.targets) == 1
                   and ast.unparse(node.targets[0]) == f"self.{attribute}" and isinstance(node.value, ast.Call)
                   and isinstance(node.value.func, ast.Name)]
    if len(assignments) != 1:
        raise ValueError(f"Cannot identify a unique ledger instance for self.{attribute}")
    name = assignments[0].value.func.id
    for node in module.body:
        if isinstance(node, ast.ImportFrom) and node.level <= 1 and node.module:
            for alias in node.names:
                if (alias.asname or alias.name) == name:
                    relative = node.module.replace(".", "/") + ".py"
                    sibling = str(PurePosixPath(path).parent / relative)
                    if sibling not in original:
                        raise ValueError(f"Cannot find the local ledger module: {sibling}")
                    return class_node(python_tree(original, sibling), alias.name)
    return class_node(module, name)


def existing_bindings(original, path, spec):
    eligible = spec["eligible"]
    if not isinstance(eligible, str) or not 1 <= len(eligible) <= 128:
        raise ValueError("Expected the literal string representing the eligible state")
    if not all(map(identifier, (spec["ledger"], spec["record"], spec["balance"]))):
        raise ValueError("Expected actual ledger attribute and method names")
    module = python_tree(original, path)
    owner = class_node(module, spec["class"])
    try:
        lookup, state = service_lookup(owner, eligible)
    except ValueError as failure:
        # Accept an eligibility comparison only when its field and literal
        # match one transition already implemented by the service.
        try:
            expression = ast.parse(eligible, mode="eval").body
        except SyntaxError:
            raise failure from None
        terms = expression.values if isinstance(expression, ast.BoolOp) and isinstance(expression.op, ast.And) \
            else [expression]
        found = set()
        for term in terms:
            if (isinstance(term, ast.Compare) and len(term.ops) == 1 and isinstance(term.ops[0], ast.Eq)
                    and isinstance(term.left, ast.Attribute) and isinstance(term.comparators[0], ast.Constant)
                    and isinstance(term.comparators[0].value, str)):
                value = term.comparators[0].value
                try:
                    candidate_lookup, candidate_field = service_lookup(owner, value)
                except ValueError:
                    continue
                if candidate_field == term.left.attr:
                    found.add((candidate_lookup, candidate_field, value))
        if len(found) != 1:
            raise failure
        lookup, state, eligible = found.pop()
    journal = journal_class(owner, module, original, path, spec["ledger"])
    methods = {node.name: node for node in journal.body if isinstance(node, ast.FunctionDef)}
    if not {spec["record"], spec["balance"]} <= methods.keys():
        raise ValueError("The selected ledger does not define both record and balance methods")
    for statement in methods[spec["balance"]].body:
        call = statement.value if isinstance(statement, ast.Return) else None
        if not (isinstance(call, ast.Call) and isinstance(call.func, ast.Name) and call.func.id == "sum"
                and len(call.args) == 1 and isinstance(call.args[0], ast.GeneratorExp)):
            continue
        total = call.args[0]
        if len(total.generators) != 1 or not isinstance(total.elt, ast.Attribute):
            continue
        term = total.generators[0]
        values = term.iter
        if (not isinstance(term.target, ast.Name) or not isinstance(total.elt.value, ast.Name)
                or term.target.id != total.elt.value.id or not isinstance(values, ast.Call)
                or not isinstance(values.func, ast.Attribute) or values.func.attr != "values"
                or not isinstance(values.func.value, ast.Attribute)
                or ast.unparse(values.func.value.value) != "self" or len(term.ifs) != 1):
            continue
        where = term.ifs[0]
        if (isinstance(where, ast.Compare) and len(where.ops) == 1 and isinstance(where.ops[0], ast.Eq)
                and isinstance(where.left, ast.Attribute) and ast.unparse(where.left.value) == term.target.id
                and isinstance(where.comparators[0], ast.Name)):
            return {"lookup": lookup, "state": [state, eligible], "entries": values.func.value.attr,
                    "entry_identity": where.left.attr, "entry_amount": total.elt.attr}
    raise ValueError("Cannot derive ledger entry fields from its balance calculation")


def dispatch_block(route, original, method):
    fields = {"path", "function", "action", "request_fields", "return_field"}
    if not isinstance(route, dict) or route.keys() not in (fields, fields | {"identity"}):
        raise ValueError("Expected the dispatch function and request and response fields")
    path, name, identity = python_path(route["path"], original), route["function"], route.get("identity")
    keys = route["request_fields"]
    if (not identifier(name) or ("identity" in route and not identifier(identity))
            or not isinstance(keys, list) or len(keys) != (2 if identity else 3)
            or any(not isinstance(value, str) or not 1 <= len(value) <= 128
                   for value in (*keys, route["action"], route["return_field"]))):
        raise ValueError("Invalid dispatch target or request and response fields")
    source = original[path][0].decode("utf-8")
    try:
        tree = ast.parse(source)
    except (SyntaxError, RecursionError) as exc:
        raise ValueError(f"Cannot inspect dispatch function {name}") from exc
    functions = [node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == name]
    if len(functions) != 1:
        raise ValueError(f"Expected one existing dispatch function named {name}")
    function = functions[0]
    args = function.args.posonlyargs + function.args.args
    if len(args) != 2 or function.args.kwonlyargs or function.args.vararg or function.args.kwarg:
        raise ValueError("Expected a dispatch function receiving a service and request")
    receiver, request = [arg.arg for arg in args]
    selectors = []
    for statement in function.body:
        if not isinstance(statement, ast.If):
            continue
        test = statement.test
        if (isinstance(test, ast.Compare) and isinstance(test.left, ast.Name)
                and len(test.ops) == 1 and isinstance(test.ops[0], ast.Eq)
                and isinstance(test.comparators[0], ast.Constant) and isinstance(test.comparators[0].value, str)):
            selectors.append(statement)
    if len(selectors) != 1:
        raise ValueError("Expected one existing dispatch branch based on a named action")
    branch = selectors[0]
    prefix = function.body[:function.body.index(branch)]
    locals_before_branch = {
        target.id for node in prefix if isinstance(node, ast.Assign)
        for target in node.targets if isinstance(target, ast.Name)
    }
    if identity and identity not in locals_before_branch:
        raise ValueError(f"Dispatch identity {identity!r} must be assigned before the branch")
    action_variable = branch.test.left.id
    action = route["action"]
    for node in ast.walk(branch):
        if (isinstance(node, ast.Compare) and isinstance(node.left, ast.Name) and node.left.id == action_variable
                and any(isinstance(value, ast.Constant) and value.value == action for value in node.comparators)):
            raise ValueError(f"Dispatch already handles {action!r}. Use a symbol edit for the existing branch")
    lines = source.splitlines(keepends=True)
    indent = lines[branch.lineno - 1][:branch.col_offset]
    if indent.strip() or "\t" in indent:
        raise ValueError("Expected a space-indented dispatch branch")
    first = min([function.lineno] + [node.lineno for node in function.decorator_list]) - 1
    arguments = ([identity] if identity else []) + [f"{request}[{key!r}]" for key in keys]
    call = f"{receiver}.{method}({', '.join(arguments)})"
    insertion = f"{indent}if {action_variable} == {action!r}:\n{indent}    return {{{route['return_field']!r}: {call}}}\n"
    before = "".join(lines[first:branch.lineno - 1])
    after = "".join(lines[branch.lineno - 1:function.end_lineno]).rstrip()
    return f"<<<PYTHON {path}:{name}>>>\n{before}{insertion}{after}\n<<<END>>>"
