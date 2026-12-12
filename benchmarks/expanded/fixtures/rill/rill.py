"""Report the connectivity of station pairs in one irrigation network."""
import argparse
import json
from collections import deque
from pathlib import Path


def connections(graph, queries):
    result = []
    for origin, target in queries:
        if origin not in graph or target not in graph:
            result.append(False)
            continue
        seen = {origin}
        pending = deque([origin])
        while pending and target not in seen:
            for neighbor in graph[pending.popleft()]:
                if neighbor not in seen:
                    seen.add(neighbor)
                    pending.append(neighbor)
        result.append(target in seen)
    return result


def evaluate(source):
    graph = {name: [] for name in source["stations"]}
    if any(not isinstance(name, str) for name in graph):
        raise ValueError("Station identifiers must be strings")
    for origin, target in source["edges"]:
        graph[origin].append(target)
        graph[target].append(origin)
    queries = source["queries"]
    if any(not isinstance(name, str) for left, right in queries for name in (left, right)):
        raise ValueError("Query identifiers must be strings")
    return connections(graph, queries)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    args = parser.parse_args()
    try:
        result = evaluate(json.loads(args.input.read_bytes()))
    except (OSError, ValueError, TypeError, KeyError) as exc:
        parser.exit(2, str(exc) + "\n")
    print(json.dumps(result))


if __name__ == "__main__":
    main()
