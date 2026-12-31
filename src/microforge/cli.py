"""Command-line entry points."""
import argparse
import json
import sys
from contextlib import nullcontext
from pathlib import Path
from threading import Lock
from zipfile import BadZipFile

from .agent import Budget, run
from .strategies import STRATEGIES, describe, resolve
from .backend import LocalBackend, Replay
from .bench import evaluate
from .bundle import create_bundle, json_bytes, private_open, unpack_bundle
from .journal import read_journal
from .workspace import snapshot


class ListStrategies(argparse.Action):
    def __call__(self, parser, namespace, values, option_string=None):
        print(describe())
        parser.exit()


def common(parser):
    parser.add_argument("--strategy", choices=STRATEGIES, default="baseline")
    parser.add_argument("--list-strategies", action=ListStrategies, nargs=0,
                        help="Show workflow profiles and their purposes")
    parser.add_argument("--api", choices=("ollama", "openai"), default="ollama")
    parser.add_argument("--endpoint", help="HTTP loopback address, including /v1 for OpenAI")
    parser.add_argument("--model", help="Model name configured on the local server")
    parser.add_argument("--temperature", type=float, default=0.2, help="Sampling temperature for local inference")
    parser.add_argument("--attempts", type=int, default=3)
    parser.add_argument("--context-chars", type=int, default=8000)
    parser.add_argument("--output-tokens", type=int, default=1536)
    parser.add_argument("--seconds", type=float, default=120)
    parser.add_argument("--check-seconds", type=float, default=30)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--permissive-json", action="store_true",
                        help="Recover JSON edit replies embedded in prose or fenced blocks")
    parser.add_argument("--permissive-blocks", action="store_true",
                        help="Recover scaffold FILE/PYTHON blocks in prose or fences and tolerate <<<END>>>>")


def local(args):
    if not args.model:
        raise ValueError("--model is required for local inference")
    default = "http://127.0.0.1:11434" if args.api == "ollama" else "http://127.0.0.1:8080/v1"
    return LocalBackend(args.endpoint or default, args.model, args.api, args.temperature)


def budget(args):
    return Budget(args.attempts, args.context_chars, args.output_tokens, args.seconds, args.check_seconds)


def main():
    parser = argparse.ArgumentParser(description="Generate a candidate patch with a local model")
    common(parser)
    parser.add_argument("task")
    parser.add_argument("--repo", type=Path, default=Path.cwd())
    parser.add_argument("--replay", type=Path)
    parser.add_argument("--trace", type=Path, help="Write private replay replies to a new file")
    parser.add_argument("--require-artifact", action="append", default=[], metavar="PATH",
                        help="Require a repository-relative output path")
    parser.add_argument("--focus", action="append", default=[], metavar="QUESTION",
                        help="Supply a question for focused or observed retrieval (repeatable)")
    parser.add_argument("--observations", type=Path, help="Trusted observation plan JSON")
    parser.add_argument("--report-contract", type=Path, help="JSON contract for the structured-report strategy")
    parser.add_argument("--verify", nargs=argparse.REMAINDER, help="Trusted verifier argv, must appear last")
    args = parser.parse_args()
    try:
        if args.focus and not resolve(args.strategy).focus:
            raise ValueError("--focus requires the focused or observed strategy")
        plan = json.loads(args.observations.read_bytes()) if args.observations else None
        contract = json.loads(args.report_contract.read_bytes()) if args.report_contract else None
        result = run(snapshot(args.repo), args.task,
                     Replay.load(args.replay) if args.replay else local(args),
                     args.verify, args.strategy, budget(args), args.seed, artifacts=args.require_artifact, focus=args.focus,
                     observation_plan=plan, report_contract=contract, permissive_json=args.permissive_json,
                     permissive_blocks=args.permissive_blocks)
        if args.trace:
            with private_open(args.trace) as handle:
                handle.write(json_bytes(result.replay))
    except (ValueError, OSError, LookupError, TypeError) as exc:
        parser.exit(2, f"microforge: {exc}\n")
    report = {"status": result.status, "seconds": result.elapsed_seconds, "attempts": result.events}
    if result.observations is not None:
        report["observations"] = result.observations
    if result.bound_sections:
        report["bound_report_sections"] = result.bound_sections
    print(json.dumps(report), file=sys.stderr)
    if result.patch:
        sys.stdout.buffer.write(result.patch.encode("utf-8"))
        return 0
    return 1


def bench_main():
    if sys.argv[1:2] == ["unpack"]:
        parser = argparse.ArgumentParser(prog="microbench unpack")
        parser.add_argument("bundle", type=Path)
        parser.add_argument("destination", type=Path)
        args = parser.parse_args(sys.argv[2:])
        try:
            unpack_bundle(args.bundle, args.destination)
        except (ValueError, OSError, BadZipFile) as exc:
            parser.exit(2, f"microbench unpack: {exc}\n")
        return 0
    parser = argparse.ArgumentParser(description="Evaluate MicroForge on a MicroBench manifest")
    common(parser)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--case", action="append", default=[], help="Run the given case ID (repeatable)")
    parser.add_argument("--workers", type=int, default=1, help="Maximum benchmark cases in flight")
    parser.add_argument("--progress", action="store_true", help="Report each completed case to stderr")
    parser.add_argument("--journal", type=Path, help="Write completed case rows to a new private JSON Lines file")
    parser.add_argument("--inference-journal", type=Path,
                        help="Checkpoint inference reservations and reported usage in a private JSON Lines file")
    parser.add_argument("--resume-from", type=Path, help="Reuse completed cases from a matching benchmark journal")
    parser.add_argument("--evidence", required=True, choices=("mock", "replay", "cpu", "deployment"))
    parser.add_argument("--trace", action="store_true", help="Include private model replies and patches")
    parser.add_argument("--check-artifacts", action="store_true", help="Enforce each case's declared artifact paths")
    parser.add_argument("--replay-report", type=Path, help="Private trace report to replay")
    parser.add_argument("--bundle", type=Path, help="Export snapshots and traces to a new private ZIP")
    args = parser.parse_args()

    lock = Lock()

    def write_record(stream, record):
        with lock:
            stream.write((json.dumps(record, separators=(",", ":")) + "\n").encode())
            stream.flush()

    def on_start(configuration):
        if journal is not None:
            write_record(journal, {"type": "microbench-run", "configuration": configuration})
        if inference_journal is not None:
            write_record(inference_journal, {"type": "microbench-inference", "configuration": configuration})

    def progress(row):
        if args.progress:
            outcome = "passed" if row["success"] else row["failure"]
            print(f"{row['id']}: {outcome} ({row['total_seconds']:.1f}s)", file=sys.stderr, flush=True)
        if journal is not None:
            write_record(journal, row)

    try:
        saved = json.loads(args.replay_report.read_text(encoding="utf-8")) if args.replay_report else None
        resume = read_journal(args.resume_from) if args.resume_from else None
        with (create_bundle(args.bundle) if args.bundle else nullcontext() as archive,
              private_open(args.journal) if args.journal else nullcontext() as journal,
              private_open(args.inference_journal) if args.inference_journal else nullcontext() as inference_journal):
            report = evaluate(args.manifest, args.strategy, budget(args), args.seed,
                              lambda: local(args), args.evidence, args.model, args.trace,
                              saved, archive, args.case, progress if args.progress or journal else None,
                              args.workers, {"temperature": args.temperature}
                              if args.evidence in ("cpu", "deployment") else None,
                              resume=resume, on_start=on_start, check_artifacts=args.check_artifacts,
                              on_inference=(lambda event: write_record(inference_journal, event)) if inference_journal else None,
                              permissive_json=args.permissive_json,
                              permissive_blocks=args.permissive_blocks)
    except (ValueError, OSError, LookupError, TypeError) as exc:
        parser.exit(2, f"microbench: {exc}\n")
    print(json.dumps(report, indent=2))
    return 0
