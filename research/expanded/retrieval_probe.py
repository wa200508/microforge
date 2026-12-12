"""Compare bounded repository retrieval separately from model task success."""

import argparse
import hashlib
import json
import re
from pathlib import Path

from microforge.bench import digest
from microforge.retrieval import Section, SectionIndex, python_symbols
from microforge.workspace import snapshot, source_context

HEADER = re.compile(r"\n--- ([^\n]+) ---\n")

def whole_files(files, query, budget, ranked):
    text = source_context(files, query, budget, ranked)
    headers = list(HEADER.finditer(text))
    sections = []
    for header, stop in zip(headers, [match.start() for match in headers[1:]] + [len(text)]):
        path = header[1]
        fragment = text[header.end():stop]
        complete = (len(fragment) == len(files[path][0].decode("utf-8")))
        lines = len(fragment.splitlines()) if complete else fragment.count("\n")
        sections.append(Section(path, "", 1, lines, fragment))
    return sections


def expected_ranges(files, names):
    ranges = []
    for reference in names:
        path, symbol = reference.rsplit(":", 1)
        for name, first, last in python_symbols(files[path][0].decode()):
            if name == symbol:
                ranges.append((path, first, last))
                break
        else:
            raise ValueError(f"Unknown symbol: {reference}")
    return ranges


def hit(expected, sections):
    path, first, last = expected
    covered = {line for part in sections if part.path == path
               for line in range(max(first, part.first), min(last, part.last) + 1)}
    return len(covered) == last - first + 1


def compare(root, queries, budgets):
    files = snapshot(root)
    index = SectionIndex(files)
    result = []
    for budget in budgets:
        for strategy in ("path", "lexical", "sections"):
            hits = []
            for query in queries:
                expected = expected_ranges(files, query["sources"])
                sections = (index.rank(query["question"], budget) if strategy == "sections"
                            else whole_files(files, query["question"], budget, strategy == "lexical"))
                hits.append({"id": query["id"], "paths_found": sum(
                    any(part.path == source[0] for part in sections) for source in expected),
                    "symbols_found": sum(hit(source, sections) for source in expected),
                    "symbols": len(expected)})
            result.append({"strategy": strategy, "budget_chars": budget,
                           "paths_found": sum(row["paths_found"] for row in hits),
                           "symbols_found": sum(row["symbols_found"] for row in hits),
                           "symbols": sum(row["symbols"] for row in hits), "queries": hits})
    return {"evidence": "deterministic_retrieval", "snapshot_sha256": digest(files),
            "source_bytes": sum(len(data) for data, _ in files.values()), "results": result}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repo", type=Path)
    parser.add_argument("queries", type=Path)
    parser.add_argument("--budget", type=int, action="append", default=[])
    args = parser.parse_args()
    raw = args.queries.read_bytes()
    report = compare(args.repo, json.loads(raw), args.budget or [2400, 6000, 12000])
    report["query_sha256"] = hashlib.sha256(raw).hexdigest()
    report["probe_sha256"] = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
