"""Deterministic, bounded retrieval over source declarations and documentation."""

import ast
import math
import re
from collections import Counter, defaultdict
from dataclasses import dataclass

from .workspace import PYTHON_FRAME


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

    def render(self, *, numbered=False):
        source = self.source
        if numbered:
            source = "".join(f"{number}|{line}" for number, line in enumerate(source.splitlines(keepends=True), self.first))
        return f"\n--- {self.path}:{self.first}-{self.last} {self.label} ---\n{source}"


def words(text):
    return WORD.findall(CAMEL.sub(" ", text).lower())


def traceback_locations(output, files):
    """Find a few local source locations in the latest Python traceback frames."""
    locations = {}
    for raw_path, number, _ in reversed(PYTHON_FRAME.findall(output)):
        path = raw_path.replace("\\", "/").removeprefix("<repo>/")
        if path in files and len(number) <= 9 and int(number) > 0:
            locations[(path, int(number))] = None
        if len(locations) == 4:
            break
    return tuple(locations)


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
    def __init__(self, files, *, numbered=False):
        self.sections = []
        self.postings = defaultdict(list)
        self.sizes = []
        self.numbered = numbered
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
                self.sizes.append(len(self.render(section)))
                for word in counts.keys() | descriptor:
                    strength = min(2, counts[word]) + (2 if word in descriptor else 0)
                    self.postings[word].append((index, strength))

    def render(self, section):
        return section.render(numbered=self.numbered)

    def rank(self, query, budget, *, locations=()):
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
        selected = {}
        remaining = budget
        pinned = budget // 2
        for path, line in locations:
            for index, section in enumerate(self.sections):
                if section.path == path and section.first <= line <= section.last:
                    size = self.sizes[index]
                    if index not in selected and size <= pinned:
                        selected[index] = section
                        remaining -= size
                        pinned -= size
                    break
        for index in ranking:
            size = self.sizes[index]
            if index not in selected and size <= remaining:
                selected[index] = self.sections[index]
                remaining -= size
            if remaining <= 0:
                break
        return list(selected.values())


def focused_sections(index, task, focus, budget):
    """Choose excerpts that improve coverage across several supplied questions."""
    candidates = defaultdict(list)
    for topic, question in enumerate(focus):
        if not any(word in index.postings for word in words(question)):
            continue
        for rank, section in enumerate(index.rank(question, budget)[:8], 1):
            candidates[section].append((topic, 1 / rank))
    sizes = {section: len(index.render(section)) for section in candidates}
    covered = [0.0] * len(focus)
    selected = []
    remaining = budget
    while candidates and remaining:
        def gain(section):
            return sum(max(0, credit - covered[topic]) for topic, credit in candidates[section])

        fitting = (section for section in candidates if sizes[section] <= remaining)
        best = min(fitting, key=lambda section: (-gain(section) / math.sqrt(sizes[section]),
                                                 section.path, section.first), default=None)
        if best is None or gain(best) == 0:
            break
        for topic, credit in candidates.pop(best):
            covered[topic] = max(covered[topic], credit)
        selected.append(best)
        remaining -= sizes[best]
    selected_set = set(selected)
    for section in index.rank(task, budget):
        size = len(index.render(section))
        if section not in selected_set and size <= remaining:
            selected.append(section)
            remaining -= size
        if not remaining:
            break
    return selected


def section_context(files, query, budget, *, complete=None, focus=(), visible_lines=None, locations=()):
    numbered = visible_lines is not None
    index = SectionIndex(files, numbered=numbered)
    sections = focused_sections(index, query, focus, budget) if focus else index.rank(query, budget, locations=locations)
    paths = {path: index for index, path in enumerate(dict.fromkeys(section.path for section in sections))}
    if complete is not None or numbered:
        covered = {}
        for section in sections:
            covered.setdefault(section.path, set()).update(range(section.first, section.last + 1))
        if complete is not None:
            for path, lines in covered.items():
                if len(lines) == len(files[path][0].decode("utf-8").splitlines()):
                    complete.add(path)
        if numbered:
            visible_lines.clear()
            visible_lines.update(covered)
    return "".join(map(index.render, sorted(sections, key=lambda part: (paths[part.path], part.first))))
