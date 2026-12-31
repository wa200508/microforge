"""Compare single-task and supplied-question contexts at the same total budget."""

from pathlib import Path
# Keep historical direct-file entry points working alongside python -m.
if not __package__:
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import argparse
import ast
import hashlib
import json
from itertools import zip_longest

from microforge.bench import digest, runtime_fingerprint
from microforge.retrieval import SectionIndex, focused_sections
from microforge.workspace import snapshot

from research.expanded.retrieval_probe import expected_ranges, hit, whole_files


def round_robin(index, questions, budget):
    ranked = [index.rank(question, budget) for question in questions]
    seen = set()
    output = []
    remaining = budget
    for candidates in zip_longest(*ranked):
        for section in candidates:
            if section is None or section in seen:
                continue
            seen.add(section)
            size = len(section.render())
            if size <= remaining:
                output.append(section)
                remaining -= size
    return output


def compare(manifest, questions_file, budget):
    raw = manifest.read_bytes()
    case, = json.loads(raw)["cases"]
    base = manifest.parent
    files = snapshot(base / case["repo"])
    reference = base / "support" / "lendline_judge.py"
    declarations = ast.parse(reference.read_bytes()).body
    roles_value, = (node.value for node in declarations if isinstance(node, ast.Assign)
                    and any(isinstance(target, ast.Name) and target.id == "SOURCES" for target in node.targets))
    roles = ast.literal_eval(roles_value)
    ranges = {role: expected_ranges(files, names) for role, names in roles.items()}
    questions = questions_file.read_bytes()
    index = SectionIndex(files)
    methods = {
        "single_lexical_query": whole_files(files, case["task"], budget, True),
        "single_indexed_query": index.rank(case["task"], budget),
        "round_robin_supplied_questions": round_robin(
            index, [entry["question"] for entry in json.loads(questions)], budget),
    }
    focus = case.get("retrieval_focus", ())
    if focus:
        methods["round_robin_case_focus"] = round_robin(index, focus, budget)
        methods["focused_case_focus"] = focused_sections(index, case["task"], focus, budget)
    rows = []
    for method, sections in methods.items():
        found = [role for role, options in ranges.items() if any(hit(span, sections) for span in options)]
        rows.append({"method": method, "complete_roles": len(found), "roles_found": found,
                     "expected_roles": len(ranges), "section_count": len(sections),
                     "indexed_context_chars": sum(len(section.render()) for section in sections)
                     if method != "single_lexical_query" else None})
    return {"evidence": "deterministic_prompt_coverage", "context_budget_chars": budget,
            "runtime_sha256": runtime_fingerprint(), "snapshot_sha256": digest(files),
            "manifest_sha256": hashlib.sha256(raw).hexdigest(),
            "supplied_questions_sha256": hashlib.sha256(questions).hexdigest(),
            "probe_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            "role_judge_sha256": hashlib.sha256(reference.read_bytes()).hexdigest(), "results": rows}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("questions", type=Path)
    parser.add_argument("--budget", type=int, default=6000)
    args = parser.parse_args()
    if args.budget < 1:
        parser.error("--budget must be positive")
    print(json.dumps(compare(args.manifest, args.questions, args.budget), indent=2))
