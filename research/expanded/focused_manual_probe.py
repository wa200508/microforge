"""Score full handbook section coverage for focused and single-query retrieval."""

from pathlib import Path
# Keep historical direct-file entry points working alongside python -m.
if not __package__:
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import argparse
import hashlib
import json

from microforge.bench import digest, runtime_fingerprint
from microforge.retrieval import SectionIndex, focused_sections
from microforge.workspace import snapshot

from research.expanded.lendline_prompt_probe import round_robin
from research.expanded.retrieval_probe import hit


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1] / "benchmarks" / "expanded"


def compare(configuration, budgets):
    raw = configuration.read_bytes()
    records = []
    for spec in json.loads(raw):
        manifest = (ROOT / spec["manifest"]).read_bytes()
        case, = json.loads(manifest)["cases"]
        files = snapshot(ROOT / case["repo"])
        index = SectionIndex(files)
        manual = spec["document"]
        headings = {section.label for section in index.sections if section.path == manual}
        if not headings:
            raise ValueError(f"Reference document has no indexed sections: {manual}")
        for budget in budgets:
            variants = {
                "indexed": index.rank(case["task"], budget),
                "round_robin": round_robin(index, spec["focus"], budget),
                "focused": focused_sections(index, case["task"], spec["focus"], budget),
            }
            for method, selected in variants.items():
                matched = sorted(label for label in headings if all(
                    hit((manual, section.first, section.last), selected)
                    for section in index.sections if section.path == manual and section.label == label
                ))
                records.append({"case": case["id"], "snapshot_sha256": digest(files),
                                "manifest_sha256": hashlib.sha256(manifest).hexdigest(),
                                "budget_chars": budget, "method": method,
                                "selected_chars": sum(len(section.render()) for section in selected),
                                "complete_sections": len(matched), "total_sections": len(headings),
                                "covered_headings": matched})
    return {"evidence": "deterministic_document_retrieval", "runtime_sha256": runtime_fingerprint(),
            "configuration_sha256": hashlib.sha256(raw).hexdigest(),
            "probe_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(), "results": records}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=HERE / "focus" / "manuals.json")
    args = parser.parse_args()
    print(json.dumps(compare(args.config, [2400, 6000]), indent=2))
