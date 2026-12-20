"""Compile declared library calls into existing Python expression sites."""

import ast
import keyword
from dataclasses import dataclass
from itertools import product

from microforge.bench import digest
from microforge.feedback_edits import span
from microforge.symbol_edits import declaration, insert_imports


@dataclass(frozen=True)
class Routine:
    name: str
    arities: tuple
    description: str


@dataclass(frozen=True)
class Site:
    key: str
    function: str
    original: str
    arguments: tuple
    routines: tuple


def identifier(name):
    return name.isidentifier() and not keyword.iskeyword(name)


class Bindings:
    def __init__(self, files, path, sites):
        self.revision = digest(files)
        self.path = path
        self.sites = {site.key: site for site in sites}
        if len(self.sites) != len(sites):
            raise ValueError("Duplicate binding slots")
        data = files[path][0]
        tree = ast.parse(data)
        source = data.decode("utf-8")
        lines = data.splitlines(keepends=True)
        self.spans = {}
        for site in sites:
            node = declaration(tree.body, site.function)
            if not isinstance(node, ast.FunctionDef):
                raise ValueError(f"Missing function {site.function}")
            matches = [child for child in ast.walk(node) if isinstance(child, ast.expr)
                       and ast.get_source_segment(source, child) == site.original]
            if len(matches) != 1:
                raise ValueError(f"Expected one expression for slot {site.key}")
            self.spans[site.key] = span(lines, matches[0])
            if any(not identifier(name) for group in site.arguments for name in group):
                raise ValueError("Expected named local arguments")
            names = {routine.name for routine in site.routines}
            if not names or len(names) != len(site.routines):
                raise ValueError("Each slot needs unique permitted routines")
            for routine in site.routines:
                if len(routine.name.split(".")) > 2 or not all(map(identifier, routine.name.split("."))):
                    raise ValueError("Expected a declared builtin or qualified function")
                if not routine.arities or any(arity < 0 or arity > len(site.arguments) for arity in routine.arities):
                    raise ValueError("Routine arity exceeds the declared argument positions")
        occupied = set()
        for node in ast.walk(tree):
            for attribute in ("id", "arg", "name", "asname"):
                value = getattr(node, attribute, None)
                if isinstance(value, str):
                    occupied.add(value.partition(".")[0])
        self.occupied = occupied

    def packet(self):
        return {key: {"existing_expression": site.original, "allowed_arguments_by_position": site.arguments,
                      "routines": [{"call": routine.name, "positional_arities": routine.arities,
                                    "semantics": routine.description} for routine in site.routines]}
                for key, site in self.sites.items()}

    def decode_expressions(self, answer):
        if not isinstance(answer, dict) or answer.keys() != self.sites.keys():
            raise ValueError("Expected one expression per slot")
        plan = {}
        for key, expression in answer.items():
            if type(expression) is not str or len(expression) > 500:
                raise ValueError("Expected a bounded expression string")
            call = ast.parse(expression.strip(), mode="eval").body
            if not isinstance(call, ast.Call) or call.keywords or any(not isinstance(arg, ast.Name) for arg in call.args):
                raise ValueError("Expected a single library call with named positional arguments")
            plan[key] = {"call": ast.unparse(call.func), "arguments": [arg.id for arg in call.args]}
        return plan

    def plans(self):
        by_site = [
            [{"call": routine.name, "arguments": list(arguments)}
             for routine in site.routines for arity in routine.arities
             for arguments in product(*site.arguments[:arity])]
            for site in self.sites.values()
        ]
        for calls in product(*by_site):
            yield dict(zip(self.sites, calls, strict=True))

    def apply(self, files, plan):
        if self.revision != digest(files):
            raise ValueError("Binding targets refer to a different snapshot")
        if not isinstance(plan, dict) or plan.keys() != self.sites.keys():
            raise ValueError("Expected one call binding per slot")
        imports = {}
        changes = []
        for key, site in self.sites.items():
            spec = plan[key]
            if not isinstance(spec, dict) or spec.keys() != {"call", "arguments"}:
                raise ValueError("Expected a call and positional arguments")
            valid = {routine.name: routine.arities for routine in site.routines}
            function = spec["call"]
            arguments = spec["arguments"]
            if (type(function) is not str or function not in valid or not isinstance(arguments, list)
                    or len(arguments) not in valid[function] or len(arguments) > len(site.arguments)
                    or any(arg not in available for arg, available in zip(arguments, site.arguments))):
                raise ValueError(f"Unauthorized call or argument for slot {key}")
            if "." in function:
                module, name = function.split(".")
            else:
                module, name = "builtins", function
            alias = imports.get(module)
            if alias is None:
                index = len(imports)
                while f"_microforge_lib{index}" in self.occupied or f"_microforge_lib{index}" in imports.values():
                    index += 1
                alias = imports[module] = f"_microforge_lib{index}"
            call = ast.Call(func=ast.Attribute(value=ast.Name(id=alias), attr=name),
                            args=[ast.Name(id=argument) for argument in arguments], keywords=[])
            changes.append((*self.spans[key], ast.unparse(call).encode()))
        data, mode = files[self.path]
        upper = len(data)
        for start, stop, replacement in sorted(changes, reverse=True):
            if stop > upper:
                raise ValueError("Overlapping call binding sites")
            data = data[:start] + replacement + data[stop:]
            upper = start
        patched = insert_imports(data, ast.parse(data),
                                 [f"import {module} as {alias}" for module, alias in imports.items()])
        compile(patched, self.path, "exec")
        return files | {self.path: (patched, mode)}
