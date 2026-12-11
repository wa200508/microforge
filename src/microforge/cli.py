"""Command-line entry points."""
import argparse
import json
import sys
from contextlib import nullcontext
from pathlib import Path
from zipfile import BadZipFile

from .agent import STRATEGIES, Budget, run
from .backend import LocalBackend, Replay
from .bench import evaluate
from .bundle import create_bundle, json_bytes, private_open, unpack_bundle
from .workspace import snapshot


def common(parser):
    parser.add_argument("--strategy", choices=STRATEGIES, default="baseline")
    parser.add_argument("--api", choices=("ollama", "openai"), default="ollama")
    parser.add_argument("--endpoint", help="HTTP loopback address, including /v1 for OpenAI")
    parser.add_argument("--model", help="Model name configured on the local server")
    parser.add_argument("--attempts", type=int, default=3)
    parser.add_argument("--context-chars", type=int, default=8000)
    parser.add_argument("--output-tokens", type=int, default=1536)
    parser.add_argument("--seconds", type=float, default=120)
    parser.add_argument("--check-seconds", type=float, default=30)
    parser.add_argument("--seed", type=int, default=0)


def local(args):
    if not args.model:
        raise ValueError("--model is required for local inference")
    default = "http://127.0.0.1:11434" if args.api == "ollama" else "http://127.0.0.1:8080/v1"
    return LocalBackend(args.endpoint or default, args.model, args.api)


def budget(args):
    return Budget(args.attempts, args.context_chars, args.output_tokens, args.seconds, args.check_seconds)


def main():
    parser = argparse.ArgumentParser(description="Generate a candidate patch with a local model")
    common(parser)
    parser.add_argument("task")
    parser.add_argument("--repo", type=Path, default=Path.cwd())
    parser.add_argument("--replay", type=Path)
    parser.add_argument("--trace", type=Path, help="Write private replay replies to a new file")
    parser.add_argument("--verify", nargs=argparse.REMAINDER, help="Trusted verifier argv, must appear last")
    args = parser.parse_args()
    try:
        result = run(snapshot(args.repo), args.task,
                     Replay.load(args.replay) if args.replay else local(args),
                     args.verify, args.strategy, budget(args), args.seed)
        if args.trace:
            with private_open(args.trace) as handle:
                handle.write(json_bytes(result.replay))
    except (ValueError, OSError, LookupError, TypeError) as exc:
        parser.exit(2, f"microforge: {exc}\n")
    print(json.dumps({"status": result.status, "seconds": result.elapsed_seconds,
                      "attempts": result.events}), file=sys.stderr)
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
    parser.add_argument("--evidence", required=True, choices=("mock", "replay", "cpu", "deployment"))
    parser.add_argument("--trace", action="store_true", help="Include private model replies and patches")
    parser.add_argument("--replay-report", type=Path, help="Private trace report to replay")
    parser.add_argument("--bundle", type=Path, help="Export snapshots and traces to a new private ZIP")
    args = parser.parse_args()
    try:
        saved = json.loads(args.replay_report.read_text(encoding="utf-8")) if args.replay_report else None
        with create_bundle(args.bundle) if args.bundle else nullcontext() as archive:
            report = evaluate(args.manifest, args.strategy, budget(args), args.seed,
                              lambda: local(args), args.evidence, args.model, args.trace,
                              saved, archive)
    except (ValueError, OSError, LookupError, TypeError) as exc:
        parser.exit(2, f"microbench: {exc}\n")
    print(json.dumps(report, indent=2))
    return 0
