"""Named, immutable workflow profiles shared by the CLI, runner and benchmarks."""

from dataclasses import dataclass
from types import MappingProxyType


@dataclass(frozen=True)
class Strategy:
    name: str
    purpose: str
    context: str = "path"
    editor: str = "anchored"
    retry: str = "original"
    flow: str = "edit"
    traceback_repair: bool = False
    planning: bool = False
    model_free_search: bool = False
    declarative: bool = False
    focus: bool = False
    observations: bool = False
    constrained: bool = False

    def __post_init__(self):
        if self.context not in {"path", "ranked", "indexed"}:
            raise ValueError("Unknown context policy")
        if self.editor not in {"anchored", "file", "symbol", "range", "json"}:
            raise ValueError("Unknown editor")
        if self.retry not in {"original", "independent", "adaptive", "retained"}:
            raise ValueError("Unknown retry policy")
        if self.flow not in {"edit", "report", "regression"}:
            raise ValueError("Unknown workflow")
        if self.constrained and self.editor != "json":
            raise ValueError("Schema constraints require the JSON editor")
        if self.declarative and self.retry != "adaptive":
            raise ValueError("Declarative recipes require adaptive retries")

    @property
    def adaptive(self):
        return self.retry == "adaptive"

    @property
    def retains_edits(self):
        return self.retry == "retained"

    @property
    def iterative(self):
        return self.adaptive or self.retains_edits

    @property
    def symbol_only(self):
        return self.editor == "symbol"

    @property
    def typed_edits(self):
        return self.editor == "json"

    @property
    def range_repair(self):
        return self.editor in {"range", "json"}

    @property
    def indexed(self):
        return self.context == "indexed"

    @property
    def use_scaffold(self):
        return self.editor != "anchored"

    @property
    def independent(self):
        return self.retry == "independent"


_PROFILES = (
    Strategy("baseline", "Exact-text edits with path-ordered context"),
    Strategy("hybrid", "Exact-text edits with ranked context", context="ranked"),
    Strategy("candidates", "Independent exact-text proposals", retry="independent"),
    Strategy("scaffold", "Ranked source with checked file blocks", context="ranked", editor="file"),
    Strategy("scaffold-candidates", "Independent file-block proposals", context="ranked", editor="file", retry="independent"),
    Strategy("adaptive", "Retained repairs and deterministic helpers", context="ranked", editor="file", retry="adaptive", model_free_search=True),
    Strategy("planned", "Planning followed by adaptive file editing", context="ranked", editor="file", retry="adaptive", planning=True),
    Strategy("declarative", "Bind supported deterministic operations", context="ranked", editor="file", retry="adaptive", model_free_search=True, declarative=True),
    Strategy("indexed", "Indexed excerpts with checked file blocks", context="indexed", editor="file"),
    Strategy("regression-first", "Write a failing test before repairing", flow="regression"),
    Strategy("indexed-repair", "Indexed edits with closure-scope recovery", context="indexed", editor="file", traceback_repair=True),
    Strategy("focused", "Retrieve evidence for supplied questions", context="indexed", editor="file", focus=True),
    Strategy("observed", "Retrieve source and trusted command evidence", context="indexed", editor="file", focus=True, observations=True),
    Strategy("structured-report", "Assemble a typed report", flow="report", observations=True),
    Strategy("symbols", "Edit named Python declarations", context="indexed", editor="symbol", traceback_repair=True),
    Strategy("adaptive-symbols", "Refine retained declaration edits", context="indexed", editor="symbol", retry="retained", traceback_repair=True),
    Strategy("range-repair", "Refine visible source-line edits", context="indexed", editor="range", retry="retained"),
    Strategy("structured-edit", "Refine JSON span and creation operations", context="indexed", editor="json", retry="retained"),
    Strategy("constrained-edit", "JSON edits with backend schema constraints", context="indexed", editor="json", retry="retained", constrained=True),
)
PROFILES = MappingProxyType({profile.name: profile for profile in _PROFILES})
STRATEGIES = tuple(PROFILES)


def resolve(name):
    try:
        return PROFILES[name]
    except (KeyError, TypeError):
        raise ValueError(f"Unknown strategy: {name}") from None


def describe():
    return "\n".join(f"{p.name:20} {p.purpose}" for p in _PROFILES)
