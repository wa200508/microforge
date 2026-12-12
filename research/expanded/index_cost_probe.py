"""Measure section indexing and query costs on a fixed repository snapshot."""
import argparse
import gc
import hashlib
import json
import platform
import statistics
import tracemalloc
from pathlib import Path
from time import process_time_ns

from microforge.bench import digest, runtime_fingerprint
from microforge.retrieval import SectionIndex
from microforge.workspace import snapshot


def sha(data):
    return hashlib.sha256(data).hexdigest()


def fingerprint(ranks):
    spans = [[(section.path, section.label, section.first, section.last) for section in row]
             for row in ranks]
    return sha(json.dumps(spans, ensure_ascii=False).encode())


def profile(repository, queries_path, repeats):
    files = snapshot(repository)
    data = queries_path.read_bytes()
    queries = [row["question"] for row in json.loads(data)]
    budgets = [2400, 6000, 12000]
    builds, retrievals = [], []
    fingerprints = set()
    for _ in range(repeats):
        gc.collect()
        start = process_time_ns()
        index = SectionIndex(files)
        built = process_time_ns()
        ranked = [index.rank(query, limit) for query in queries for limit in budgets]
        retrievals.append(process_time_ns() - built)
        builds.append(built - start)
        fingerprints.add(fingerprint(ranked))
        del index, ranked
    if len(fingerprints) != 1:
        raise ValueError("Retrieval order changed between samples")

    gc.collect()
    tracemalloc.start()
    try:
        index = SectionIndex(files)
        _, build_peak = tracemalloc.get_traced_memory()
        tracemalloc.reset_peak()
        ranked = [index.rank(query, limit) for query in queries for limit in budgets]
        _, query_peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    assert fingerprint(ranked) in fingerprints

    return {"evidence": "deterministic_retrieval_profile", "snapshot_sha256": digest(files),
            "runtime_sha256": runtime_fingerprint(), "query_sha256": sha(data),
            "probe_sha256": sha(Path(__file__).read_bytes()), "rank_sha256": fingerprints.pop(),
            "python": platform.python_version(), "platform": platform.platform(),
            "sections": len(index.sections), "query_budgets_chars": budgets,
            "queries_per_sample": len(queries) * len(budgets),
            "build_cpu_ns": builds, "build_median_cpu_ns": statistics.median(builds),
            "rank_cpu_ns": retrievals, "rank_median_cpu_ns": statistics.median(retrievals),
            "peak_build_python_bytes": build_peak, "peak_rank_with_index_python_bytes": query_peak}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repository", type=Path)
    parser.add_argument("queries", type=Path)
    parser.add_argument("--repeats", type=int, default=5)
    args = parser.parse_args()
    if args.repeats < 1:
        parser.error("--repeats must be positive")
    print(json.dumps(profile(args.repository, args.queries, args.repeats), indent=2))
