"""Contracts for assembling a report from disjoint, typed model outputs."""

import json
import re
from dataclasses import dataclass

from .observations import HEADER, at_pointer, valid_pointer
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
    bindings: dict | None


def valid_reference(reference):
    return (isinstance(reference, dict) and {"step", "pointer"} <= reference.keys() <= {"step", "pointer", "equals"}
            and isinstance(reference["step"], str) and bool(reference["step"])
            and valid_pointer(reference["pointer"])
            and type(reference.get("equals")) in (str, int, bool, type(None)))


def parse(spec, budget):
    if not isinstance(spec, dict) or spec.keys() != {"path", "sections"}:
        raise ValueError("Report contract requires path and sections")
    path, entries = safe_path(spec["path"]), spec["sections"]
    if not path.endswith(".json") or not isinstance(entries, list) or not 1 <= len(entries) <= 16:
        raise ValueError("Report requires a JSON path and between 1 and 16 sections")
    parts = []
    names = set()
    keys = {"name", "objective", "fields", "context_chars", "output_tokens"}
    for entry in entries:
        if not isinstance(entry, dict) or not keys <= entry.keys() <= keys | {"focus", "observes", "bindings"}:
            raise ValueError("Invalid report section keys")
        name, objective, fields = entry["name"], entry["objective"], entry["fields"]
        chars, tokens = entry["context_chars"], entry["output_tokens"]
        focus, observes = entry.get("focus", []), entry.get("observes", False)
        bindings = entry.get("bindings")
        if not isinstance(name, str) or not re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]{0,63}", name) or name in names:
            raise ValueError("Report section names must be unique identifiers")
        if not isinstance(objective, str) or not objective.strip() or len(objective) > 2000:
            raise ValueError("Report objectives must contain 1 to 2000 characters")
        if not isinstance(fields, dict) or not 1 <= len(fields) <= 64 or any(
            not isinstance(key, str) or not key or not isinstance(kind, str) or kind not in FIELD_TYPES
            for key, kind in fields.items()
        ):
            raise ValueError("Invalid report fields or field types")
        if type(chars) is not int or chars < 0 or type(tokens) is not int or tokens < 0:
            raise ValueError("Report budgets require nonnegative integer limits")
        if (not isinstance(focus, list) or len(focus) > 24
                or any(not isinstance(question, str) or not question.strip() or len(question) > 256 for question in focus)):
            raise ValueError("Invalid report section focus")
        if type(observes) is not bool:
            raise ValueError("Report section observes must be a boolean")
        if bindings is not None:
            if (not observes or tokens or not isinstance(bindings, dict) or bindings.keys() != fields.keys()
                    or any(not valid_reference(binding) and not (
                        isinstance(binding, list) and 1 <= len(binding) <= 64 and all(map(valid_reference, binding))
                    ) for binding in bindings.values())):
                raise ValueError("Bound sections must observe, reserve zero tokens and bind every declared field")
        elif not tokens:
            raise ValueError("Generated report sections require a positive output-token budget")
        names.add(name)
        parts.append(Part(name, objective, fields, chars, tokens,
                          tuple(dict.fromkeys(question.strip() for question in focus)), observes, bindings))
    if (sum(part.context_chars for part in parts) > budget.context_chars
            or sum(part.output_tokens for part in parts) > budget.output_tokens
            or sum(part.bindings is None for part in parts) > budget.attempts):
        raise ValueError("Combined report section limits exceed the run budget")
    return path, parts


def validate_fields(part, output):
    if not isinstance(output, dict) or output.keys() != part.fields.keys():
        raise ValueError("Report reply must contain exactly the section's declared fields")
    if any(not FIELD_TYPES[kind](output[key]) for key, kind in part.fields.items()):
        raise ValueError("Report reply contains a value of the wrong type")
    return output


def decode(part, text):
    return validate_fields(part, parse_json(text))


def bind(part, observed):
    """Assemble a section from named, successful observation records."""
    records = {}
    for line in observed.removeprefix(HEADER).splitlines():
        if line:
            record = json.loads(line)
            if record["status"] == "observed":
                records[record["name"]] = record

    def read(reference):
        value = at_pointer(records[reference["step"]], reference["pointer"])
        if "equals" in reference:
            target = reference["equals"]
            return type(value) is type(target) and value == target
        return value

    try:
        values = {key: [read(entry) for entry in binding] if isinstance(binding, list) else read(binding)
                  for key, binding in part.bindings.items()}
    except (KeyError, IndexError) as exc:
        raise ValueError("Missing required observation for the bound report section") from exc
    return validate_fields(part, values)
