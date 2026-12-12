"""Contracts for assembling a report from disjoint, typed model outputs."""

import re
from dataclasses import dataclass

from .workspace import parse_json, safe_path


FIELD_TYPES = {
    "string": lambda value: isinstance(value, str),
    "integer": lambda value: type(value) is int,
    "boolean": lambda value: type(value) is bool,
    "strings": lambda value: isinstance(value, list) and all(isinstance(item, str) for item in value),
}


@dataclass(frozen=True)
class Part:
    name: str
    objective: str
    fields: dict[str, str]
    context_chars: int
    output_tokens: int
    focus: tuple[str, ...]
    observes: bool


def parse(spec, budget):
    if not isinstance(spec, dict) or spec.keys() != {"path", "sections"}:
        raise ValueError("Report contract requires path and sections")
    path, entries = safe_path(spec["path"]), spec["sections"]
    if not path.endswith(".json") or not isinstance(entries, list) or not 1 <= len(entries) <= budget.attempts:
        raise ValueError("Report requires a JSON path and one available attempt per section")
    parts = []
    names = set()
    keys = {"name", "objective", "fields", "context_chars", "output_tokens"}
    for entry in entries:
        if not isinstance(entry, dict) or not keys <= entry.keys() <= keys | {"focus", "observes"}:
            raise ValueError("Invalid report section keys")
        name, objective, fields = entry["name"], entry["objective"], entry["fields"]
        chars, tokens = entry["context_chars"], entry["output_tokens"]
        focus, observes = entry.get("focus", []), entry.get("observes", False)
        if not isinstance(name, str) or not re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]{0,63}", name) or name in names:
            raise ValueError("Report section names must be unique identifiers")
        if not isinstance(objective, str) or not objective.strip() or len(objective) > 2000:
            raise ValueError("Report objectives must contain 1 to 2000 characters")
        if not isinstance(fields, dict) or not 1 <= len(fields) <= 64 or any(
            not isinstance(key, str) or not key or not isinstance(kind, str) or kind not in FIELD_TYPES
            for key, kind in fields.items()
        ):
            raise ValueError("Invalid report fields or field types")
        if type(chars) is not int or chars < 0 or type(tokens) is not int or tokens < 1:
            raise ValueError("Report budgets require nonnegative characters and positive tokens")
        if (not isinstance(focus, list) or len(focus) > 24
                or any(not isinstance(question, str) or not question.strip() or len(question) > 256 for question in focus)):
            raise ValueError("Invalid report section focus")
        if type(observes) is not bool:
            raise ValueError("Report section observes must be a boolean")
        names.add(name)
        parts.append(Part(name, objective, fields, chars, tokens,
                          tuple(dict.fromkeys(question.strip() for question in focus)), observes))
    if (sum(part.context_chars for part in parts) > budget.context_chars
            or sum(part.output_tokens for part in parts) > budget.output_tokens):
        raise ValueError("Combined report section limits exceed the run budget")
    return path, parts


def decode(part, text):
    output = parse_json(text)
    if not isinstance(output, dict) or output.keys() != part.fields.keys():
        raise ValueError("Report reply must contain exactly the section's declared fields")
    if any(not FIELD_TYPES[kind](output[key]) for key, kind in part.fields.items()):
        raise ValueError("Report reply contains a value of the wrong type")
    return output
