"""Localized library-call choices on existing Spread and Relay fixtures."""

from pathlib import Path
# Keep historical direct-file entry points working alongside python -m.
if not __package__:
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))


import ast
import sys
from dataclasses import dataclass

from microforge.bench import command_args, read_support
from microforge.workspace import snapshot, verify

from research.expanded.call_binding import Bindings, Routine, Site
from research.expanded.causal_cases import ROOT
from research.expanded.spread_repair_cases import feedback, initial_candidate
from research.expanded.swarm_lendline import read, sha


NAMES = ("spread", "relay")
MANIFESTS = {"spread": "spread-stability.json", "relay": "relay-plugins.json"}
PUBLIC_RELAY = Path(__file__).parent.resolve() / "public_checks" / "relay_lifecycle_public.py"

SPREAD_SITES = (
    Site("mean", "summarize", "fsum(values) / count", (("values",),), (
        Routine("statistics.fmean", (1,), "Arithmetic mean from float-converted inputs using a floating-point sum."),
        Routine("statistics.median", (1,), "Middle ordered value, or the average of the middle pair."),
        Routine("statistics.mean", (1,), "Arithmetic mean of the input values using an exact-ratio summation."),
    )),
    Site("variance", "summarize", "fsum((value - mean) * (value - mean) for value in values) / count",
         (("values",), ("mean",)), (
             Routine("statistics.variance", (1, 2), "Sample variance, with the sample-size-minus-one denominator."),
             Routine("statistics.pstdev", (1, 2), "Square root of the population variance."),
             Routine("statistics.pvariance", (1, 2), "Population variance. Omitting the optional mean computes the "
                                                      "center from the original inputs without a premature round."),
         )),
)
RELAY_SITES = (
    Site("plugin_options", "render", "options.copy()", (("options",),), (
        Routine("dict", (1,), "Construct a dictionary; existing nested values remain shared."),
        Routine("copy.copy", (1,), "Make a shallow copy of an object."),
        Routine("copy.deepcopy", (1,), "Recursively copy an object and its nested contents."),
    )),
)
AUTHORED_CHOICES = {
    "spread": {"mean": {"call": "statistics.mean", "arguments": ["values"]},
               "variance": {"call": "statistics.pvariance", "arguments": ["values"]}},
    "relay": {"plugin_options": {"call": "copy.deepcopy", "arguments": ["options"]}},
}


@dataclass(frozen=True)
class Case:
    name: str
    files: dict
    bindings: Bindings
    packet: dict
    commands: dict
    manifest_sha256: str
    judge_sha256: dict
    public_evidence_sha256: str

    def review_public(self, candidate):
        result = verify(candidate, self.commands["verify"], 25)
        if result.status != "passed":
            return result.status
        if self.name == "relay":
            result = verify(candidate, (sys.executable, str(PUBLIC_RELAY)), 25)
            return result.status
        try:
            return "failed" if feedback(candidate, isolate=False) else "passed"
        except ValueError:
            return "failed"


def load(name):
    manifest = ROOT / MANIFESTS[name]
    suite = read(manifest)
    case, = suite["cases"]
    original = snapshot(ROOT / case["repo"])
    support = read_support(ROOT, suite["support_files"])
    commands = {phase: command_args(case[phase], ROOT, support) for phase in ("verify", "accept", "regression")}
    if name == "spread":
        files = initial_candidate(original, "rounded_center")
        path, specification, sites = "spread.py", "TASK.md", SPREAD_SITES
        goal = "Correct the mean and population variance while preserving the existing validation and iterable interface."
        public_basis = (Path(__file__).parent / "spread_repair_cases.py").read_bytes()
    else:
        path, specification, sites = "relay.py", "REQUIREMENTS.md", RELAY_SITES
        reference = snapshot(ROOT / "references" / "relay-plugins")
        data, mode = reference[path]
        if data.count(b"deepcopy(options)") != 1 or data.count(b"from copy import deepcopy\n") != 1:
            raise ValueError("Relay reference no longer has the expected authored fault site")
        faulty = data.replace(b"deepcopy(options)", b"options.copy()").replace(b"from copy import deepcopy\n", b"")
        files = original | {path: (faulty, mode)}
        goal = "Prevent plugins from mutating caller-owned nested options. Keep the plugin lifecycle and CLI behavior."
        public_basis = PUBLIC_RELAY.read_bytes()
    binding = Bindings(files, path, sites)
    source = files[path][0].decode()
    owners = {site.function for site in sites}
    excerpts = {node.name: ast.get_source_segment(source, node) for node in ast.parse(source).body
                 if isinstance(node, ast.FunctionDef) and node.name in owners}
    packet = {"assignment": goal, "specification": files[specification][0].decode(),
              "source": excerpts, "slots": binding.packet()}
    return Case(name, files, binding, packet, commands, sha(manifest.read_bytes()),
                {path: sha(data) for path, data in support.items()}, sha(public_basis))
