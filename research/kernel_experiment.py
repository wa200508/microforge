"""Run the virtual-agent lifecycle and a two-agent contract experiment."""
import argparse
import json
import tempfile
from pathlib import Path
from time import monotonic

from microforge.backend import LocalBackend, Replay
from microforge.kernel import Agent, Kernel
from microforge.workspace import parse_edits, verify


def experiment(backend, evidence, population=100, activate_standby=False):
    with tempfile.TemporaryDirectory() as temp:
        path = Path(temp) / "agents.sqlite"
        kernel = Kernel(path, backend)
        started = monotonic()
        kernel.add(Agent("contract", "interface designer",
                         'Specify how to clamp a number inclusively. Return {"contract": "<one sentence>"}.',
                         max_tokens=128))
        source = "def clamp(x, low, high):\n    return x\n"
        kernel.add(Agent("implement", "implementer",
                         'Use the contract to fix limits.py. Return {"edits": [{"path": "limits.py", '
                         '"old": "<exact text>", "new": "<replacement>"}]}.',
                         {"source": source}, ("contract",), max_tokens=256))
        for index in range(population - 2):
            identity = f"idle-{index:02d}"
            kernel.add(Agent(identity, "standby", "Return an empty JSON object.",
                             priority=-1, max_tokens=8))
            if not activate_standby:
                kernel.transition(identity, "suspend")
        setup_seconds = monotonic() - started
        kernel = Kernel(path, backend)
        tokens = 384 + (8 * (population - 2) if activate_standby else 0)
        events = kernel.dispatch(tokens=tokens, seconds=60)
        states = kernel.results()
        original = {"limits.py": (source.encode(), 0o644)}
        passed = False
        error = None
        if states["implement"]["state"] == "completed":
            import sys

            try:
                changed = parse_edits(json.dumps(states["implement"]["output"]["edits"]), original)
                check = verify(original | changed, [
                    sys.executable, "-c", "from limits import clamp; "
                    "assert [clamp(x, 0, 2) for x in (-1, 1, 3)] == [0, 1, 2]",
                ], 10)
                passed = check.status == "passed"
                kernel.record_finding("clamp", "integration-check", "implement",
                                      "verified" if passed else "hypothesis", check.status)
            except (ValueError, KeyError) as exc:
                error = str(exc)
        return {
            "evidence": evidence, "logical_agents": len(states), "activated_agents": len(events),
            "suspended_agents": sum(s["state"] == "suspended" for s in states.values()),
            "backend_instances": 1, "max_inference_concurrency": 1, "setup_seconds": setup_seconds,
            "dispatch": events, "integration_passed": passed, "error": error,
        }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--endpoint")
    parser.add_argument("--population", type=int, default=100)
    parser.add_argument("--activate-standby", action="store_true", help="Activate every agent using mocks")
    parser.add_argument("--model")
    parser.add_argument("--evidence", choices=("cpu", "deployment"))
    args = parser.parse_args()
    if not 2 <= args.population <= 1000:
        parser.error("--population must be between 2 and 1000")
    if args.activate_standby and args.endpoint:
        parser.error("--activate-standby is a mock load test")
    if len({bool(args.endpoint), bool(args.model), bool(args.evidence)}) != 1:
        parser.error("--endpoint, --model and --evidence must be supplied together")
    backend = LocalBackend(args.endpoint, args.model, "openai") if args.endpoint else Replay([
        {"text": '{"contract":"Return x bounded between low and high."}'},
        {"text": '{"edits":[{"path":"limits.py","old":"return x","new":"return max(low, min(high, x))"}]}'},
    ] + ([{"text": "{}"}] * (args.population - 2) if args.activate_standby else []))
    report = experiment(backend, args.evidence or "mock", args.population, args.activate_standby)
    report["model"] = args.model
    print(json.dumps(report, indent=2))
