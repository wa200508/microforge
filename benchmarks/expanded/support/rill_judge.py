"""Differential correctness, deterministic work limits and a separate resource profile."""
import importlib.util
import json
import random
import statistics
import sys
import time
import tracemalloc
from pathlib import Path


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


STARTER = load("rill_baseline", Path(__file__).with_name("rill_baseline.py"))
CANDIDATE = load("rill_candidate", Path.cwd() / "rill.py")
SEED = 19173


def compare(source):
    expected = STARTER.evaluate(source)
    original = json.dumps(source)
    result = CANDIDATE.evaluate(source)
    assert result == expected and all(type(item) is bool for item in result)
    assert json.dumps(source) == original


def regression():
    rng = random.Random(SEED)
    compare({"stations": [], "edges": [], "queries": [["outside", "outside"]]})
    for length in (1, 2, 7, 25, 70):
        for density in (0, 1, 3, 7):
            stations = [f"station {n} ö" for n in range(length)]
            edges = [rng.choices(stations, k=2) for _ in range(density * length)]
            edges.extend(edges[:5])
            queries = [rng.choices(stations + ["NEW"], k=2) for _ in range(3 * length)]
            queries.extend([[name, name] for name in stations])
            compare({"stations": stations, "edges": edges, "queries": queries + queries[:7]})
    network = {"l": ["r"], "r": ["l"], "a": []}
    queries = [("l", "r"), ("l", "a"), ("a", "a")]
    assert CANDIDATE.connections(network, queries) == [True, False, True]
    network["l"].clear()
    network["r"].clear()
    assert CANDIDATE.connections(network, queries) == [False, False, True]
    for invalid in ([], [23], [["lake", "unknown"]]):
        document = {"stations": ["lake"], "edges": invalid, "queries": [[3, 2]]}
        for solver in (STARTER, CANDIDATE):
            try:
                solver.evaluate(document)
            except (ValueError, TypeError, KeyError):
                continue
            raise AssertionError("Invalid station or query identifiers accepted")


class MeteredGraph(dict):
    def __init__(self, graph):
        super().__init__(graph)
        self.reads = 0

    def __getitem__(self, name):
        self.reads += 1
        return super().__getitem__(name)

    def get(self, name, default=None):
        self.reads += 1
        return super().get(name, default)

    def items(self):
        self.reads += len(self)
        return super().items()

    def values(self):
        self.reads += len(self)
        return super().values()


def workload(size):
    rng = random.Random(SEED + size)
    network = {f"node-{i}": [] for i in range(size)}
    stations = list(network)
    for offset in (0, size // 2):
        component = stations[offset:offset + size // 2]
        for left, right in zip(component, component[1:] + component[:1]):
            network[left].append(right)
            network[right].append(left)
        for _ in range(size // 8):
            left, right = rng.sample(component, 2)
            network[left].append(right)
            network[right].append(left)
    queries = [(stations[index], stations[(index + size // 2) % size]) for index in range(size)]
    queries += [tuple(rng.sample(stations, 2)) for _ in range(size // 2)]
    rng.shuffle(queries)
    return network, queries


def accept():
    regression()
    for size in (160, 480, 1200):
        graph, queries = workload(size)
        expected = STARTER.connections(graph, queries)
        measured = MeteredGraph(graph)
        assert CANDIDATE.connections(measured, queries) == expected
        assert measured.reads <= 6 * (len(graph) + len(queries)), "Adjacency work grows faster than graph and batch sizes"
    times = [[timed(module, graph, queries, expected) for _ in range(3)] for module in (STARTER, CANDIDATE)]
    assert statistics.median(times[1]) * 2 <= statistics.median(times[0]), "Large batches need a twofold CPU speedup"


def timed(module, graph, queries, expected):
    start = time.process_time_ns()
    result = module.connections(graph, queries)
    elapsed = time.process_time_ns() - start
    assert result == expected
    return elapsed


def profile():
    rows = []
    for size in (160, 480, 1200):
        graph, queries = workload(size)
        baseline = STARTER.connections(graph, queries)
        row = {"stations": size, "queries": len(queries), "measurements": {}}
        for name, module in (("starter", STARTER), ("candidate", CANDIDATE)):
            elapsed = [timed(module, graph, queries, baseline) for _ in range(5)]
            tracemalloc.start()
            result = module.connections(graph, queries)
            _, peak = tracemalloc.get_traced_memory()
            tracemalloc.stop()
            assert result == baseline
            measured = MeteredGraph(graph)
            module.connections(measured, queries)
            row["measurements"][name] = {
                "cpu_ns": elapsed, "median_cpu_ns": statistics.median(elapsed),
                "peak_python_allocation_bytes": peak, "adjacency_reads": measured.reads,
            }
        rows.append(row)
    print(json.dumps({"seed": SEED, "profile": rows}, indent=2))


if __name__ == "__main__":
    {"accept": accept, "regression": regression, "profile": profile}[sys.argv[1]]()
