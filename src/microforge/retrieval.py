"""Deterministic, bounded retrieval over source declarations and documentation."""

import ast
import math
import re
from collections import Counter, defaultdict
from dataclasses import dataclass


WORD = re.compile(r"[A-Za-z0-9]+")
CAMEL = re.compile(r"(?<=[a-z0-9])(?=[A-Z])")
HEADING = re.compile(r"^#{1,6}\s")


@dataclass(frozen=True)
class Section:
    path: str
    label: str
    first: int
    last: int
    source: str

    def render(self):
        return f"\n--- {self.path}:{self.first}-{self.last} {self.label} ---\n{self.source}"


def words(text):
    return WORD.findall(CAMEL.sub(" ", text).lower())


def python_symbols(source):
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return []
    symbols = []
    for node in tree.body:
        name = getattr(node, "name", None)
        if isinstance(node, ast.Assign) and len(node.targets) == 1:
            name = getattr(node.targets[0], "id", None)
        if name is not None and hasattr(node, "lineno"):
            first = min([node.lineno, *(item.lineno for item in getattr(node, "decorator_list", []))])
            symbols.append((name, first, node.end_lineno))
    return symbols


def split_source(path, source, maximum=1450):
    lines = source.splitlines(keepends=True)
    if path.endswith(".py"):
        symbols = python_symbols(source)
        starts = [(name, first) for name, first, _ in symbols]
    else:
        starts = [(line.strip().lstrip("# "), index) for index, line in enumerate(lines, 1)
                  if HEADING.match(line)]
    if not starts or starts[0][1] > 1:
        starts.insert(0, ("module", 1))
    for (label, first), (_, stop) in zip(starts, starts[1:] + [("", len(lines) + 1)], strict=True):
        segment, length, start = [], 0, first
        for index in range(first, stop):
            line = lines[index - 1]
            if segment and length + len(line) > maximum:
                yield Section(path, label, start, index - 1, "".join(segment))
                segment, length, start = [], 0, index
            segment.append(line)
            length += len(line)
        if segment:
            yield Section(path, label, start, stop - 1, "".join(segment))


class SectionIndex:
    def __init__(self, files):
        self.sections = []
        self.postings = defaultdict(list)
        self.sizes = []
        for path, (data, _) in sorted(files.items()):
            if b"\x00" in data:
                continue
            try:
                source = data.decode("utf-8")
            except UnicodeDecodeError:
                continue
            for section in split_source(path, source):
                counts = Counter(words(section.source))
                descriptor = set(words(section.path + " " + section.label))
                index = len(self.sections)
                self.sections.append(section)
                self.sizes.append(len(section.render()))
                for word in counts.keys() | descriptor:
                    strength = min(2, counts[word]) + (2 if word in descriptor else 0)
                    self.postings[word].append((index, strength))

    def rank(self, query, budget):
        contributions = {}
        count = len(self.sections)
        for word in sorted(set(words(query))):
            matches = self.postings.get(word, ())
            weight = math.log1p(count / (1 + len(matches)))
            for index, strength in matches:
                contributions.setdefault(index, []).append(weight * strength)
        scores = {index: sum(parts) for index, parts in contributions.items()}
        # Sections are already in path and line order. Stable sorting preserves ties.
        ranking = sorted(range(count), key=lambda index: scores.get(index, 0.0), reverse=True)
        output = []
        remaining = budget
        for index in ranking:
            size = self.sizes[index]
            if size <= remaining:
                output.append(self.sections[index])
                remaining -= size
            if remaining <= 0:
                break
        return output


def section_context(files, query, budget, *, complete=None):
    sections = SectionIndex(files).rank(query, budget)
    paths = {path: index for index, path in enumerate(dict.fromkeys(section.path for section in sections))}
    if complete is not None:
        covered = {}
        for section in sections:
            covered.setdefault(section.path, set()).update(range(section.first, section.last + 1))
        for path, lines in covered.items():
            if len(lines) == len(files[path][0].decode("utf-8").splitlines()):
                complete.add(path)
    return "".join(section.render() for section in sorted(sections, key=lambda part: (paths[part.path], part.first)))
