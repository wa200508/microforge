"""Persistent organization and blackboard for the serial virtual kernel."""

import hashlib
import json
import re
from contextlib import closing
from dataclasses import asdict, dataclass, replace

from .kernel import Agent
from .workspace import safe_path


@dataclass(frozen=True)
class Role:
    responsibility: str
    namespace: str
    contract: str
    manages: bool = False


ROLES = {
    "executive": Role("Choose decomposition, contracts and assignments", "history", "plan", True),
    "manager": Role("Resolve blocked work and reallocate responsibilities", "history", "plan", True),
    "architect": Role("Propose interfaces and dependency boundaries", "architecture", "finding"),
    "researcher": Role("Analyze supplied technical evidence", "research", "finding"),
    "analyst": Role("Investigate behavior and candidate causes", "research", "finding"),
    "engineer": Role("Propose a component change", "engineering", "proposal"),
    "critic": Role("Identify counterexamples and unsupported assumptions", "quality", "assessment"),
    "verifier": Role("Assess supplied verification evidence", "quality", "assessment"),
    "integrator": Role("Propose an assembled artifact", "engineering", "proposal"),
    "optimizer": Role("Propose a measured performance improvement", "engineering", "proposal"),
}
IDENTIFIER = re.compile(r"[a-z][a-z0-9_-]{0,47}\Z")
ROOT = "/blackboard"
MAX_ASSIGNMENTS = 128


def encoded(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


def address(value):
    if value == ROOT:
        return value
    if not isinstance(value, str) or not value.startswith(ROOT + "/") or len(value) > 180:
        raise ValueError("Expected a canonical blackboard address")
    safe_path(value.removeprefix(ROOT + "/"))
    if value != value.casefold():
        raise ValueError("Blackboard addresses use lowercase names")
    return value


def covers(scopes, target):
    return any(target == scope or target.startswith(scope + "/") for scope in scopes)


@dataclass(frozen=True)
class Assignment:
    identity: str
    role: str
    supervisor: str | None
    objective: str
    tokens: int
    reads: tuple[str, ...] = ()
    grants: tuple[str, ...] = ()
    requires: tuple[str, ...] = ()
    output: str | None = None
    state: str = "ready"
    delegation_tokens: int = 0

    @classmethod
    def parse(cls, document):
        if not isinstance(document, dict) or not {"identity", "role", "supervisor", "objective", "tokens"} <= document.keys():
            raise ValueError("Assignment is missing required fields")
        if document.keys() - set(cls.__dataclass_fields__):
            raise ValueError("Assignment has unknown fields")
        record = dict(document)
        for key in ("reads", "grants", "requires"):
            values = record.get(key, ())
            if not isinstance(values, (list, tuple)) or len(values) > 32 or any(not isinstance(v, str) for v in values):
                raise ValueError(f"Expected a bounded list of {key}")
            record[key] = tuple(dict.fromkeys(values))
        assignment = cls(**record)
        if (not isinstance(assignment.identity, str) or not IDENTIFIER.fullmatch(assignment.identity)
                or not isinstance(assignment.role, str) or assignment.role not in ROLES
                or not isinstance(assignment.objective, str) or not 0 < len(assignment.objective.strip()) <= 1600
                or type(assignment.tokens) is not int or assignment.tokens < 0
                or type(assignment.delegation_tokens) is not int or assignment.delegation_tokens < 0
                or (assignment.supervisor is not None and not isinstance(assignment.supervisor, str))
                or assignment.state not in ("ready", "suspended", "completed", "retired")):
            raise ValueError("Invalid assignment identity, role, objective, state, or budget")
        for path in (*assignment.reads, *assignment.grants):
            address(path)
        if assignment.output is not None:
            address(assignment.output)
        return assignment


def ancestors(assignments, identity):
    seen = {identity}
    parent = assignments[identity].supervisor
    while parent is not None:
        if parent not in assignments or parent in seen:
            raise ValueError("Invalid supervision chain")
        seen.add(parent)
        yield assignments[parent]
        parent = assignments[parent].supervisor


@dataclass(frozen=True)
class ExceptionPolicy:
    failures: int = 2
    cooldown: int = 2

    def __post_init__(self):
        if type(self.failures) is not int or type(self.cooldown) is not int or self.failures < 1 or self.cooldown < 1:
            raise ValueError("Escalation thresholds require positive integers")


class Organization:
    """Keep policy state beside a single Kernel's dispatch and findings ledger."""

    def __init__(self, kernel, *, quota, executive_tokens, read_scope, write_scope):
        if type(quota) is not int or type(executive_tokens) is not int or not 0 <= executive_tokens <= quota:
            raise ValueError("Executive and global token budgets must be consistent")
        self.kernel = kernel
        self.quota = quota
        root = Assignment.parse(dict(identity="executive", role="executive", supervisor=None,
                                     objective="Design and monitor the organization", tokens=executive_tokens,
                                     reads=read_scope, grants=write_scope, delegation_tokens=quota-executive_tokens))
        self.root = root
        with closing(self.kernel.connect()) as db, db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS organization (
                    id INTEGER PRIMARY KEY CHECK (id=1), quota INTEGER, revision INTEGER, plan TEXT
                );
                CREATE TABLE IF NOT EXISTS organization_events (
                    seq INTEGER PRIMARY KEY, kind TEXT, agent TEXT, data TEXT
                );
                CREATE TABLE IF NOT EXISTS blackboard_records (
                    seq INTEGER PRIMARY KEY, address TEXT, author TEXT, digest TEXT, data TEXT,
                    status TEXT, provenance TEXT
                );
                CREATE TABLE IF NOT EXISTS organization_dispatch (
                    id INTEGER PRIMARY KEY, agent TEXT, tokens INTEGER
                );
                CREATE TABLE IF NOT EXISTS organization_interventions (
                    issue INTEGER PRIMARY KEY
                );
            """)
            db.execute("BEGIN IMMEDIATE")
            db.execute("INSERT OR IGNORE INTO organization VALUES (1, ?, 0, ?)", (quota, encoded({root.identity: asdict(root)})))
            current, plan = db.execute("SELECT quota,plan FROM organization WHERE id=1").fetchone()
            if current != quota or Assignment.parse(json.loads(plan)["executive"]) != root:
                raise ValueError("Saved organization has a different owner scope or budget")

    def _plan(self, db):
        revision, raw = db.execute("SELECT revision,plan FROM organization WHERE id=1").fetchone()
        return revision, {key: Assignment.parse(value) for key, value in json.loads(raw).items()}

    def inspect(self):
        with closing(self.kernel.connect()) as db:
            return self._plan(db)

    def _event(self, db, kind, actor, value):
        db.execute("INSERT INTO organization_events(kind,agent,data) VALUES (?,?,?)", (kind, actor, encoded(value)))

    def events(self):
        with closing(self.kernel.connect()) as db:
            rows = db.execute("SELECT seq,kind,agent,data FROM organization_events ORDER BY seq")
            return [dict(sequence=seq, kind=kind, agent=agent, data=json.loads(data)) for seq, kind, agent, data in rows]

    def _budget(self, db):
        return dict(db.execute("SELECT agent,SUM(tokens) FROM organization_dispatch GROUP BY agent"))

    def available_tokens(self, actor):
        with closing(self.kernel.connect()) as db:
            _, plan = self._plan(db)
            spent = self._budget(db)
            return max(0, min(plan[actor].tokens - spent.get(actor, 0), self.quota - sum(spent.values())))

    def dispatch_accounting(self):
        """Join reservations to the kernel journal, including unfinished dispatches."""
        history = {}
        if self.kernel.journal_dispatch:
            for event in self.kernel.dispatch_history():
                history.setdefault(event["id"], []).append(event)
        with closing(self.kernel.connect()) as db:
            rows = db.execute("SELECT id,agent,tokens FROM organization_dispatch ORDER BY id").fetchall()
        return [{"job": f"org-{identity}", "agent": agent, "reserved_tokens": tokens,
                 "attempts": history.get(f"org-{identity}", [])} for identity, agent, tokens in rows]

    def _validate(self, plan, spent):
        if len(plan) > MAX_ASSIGNMENTS:
            raise ValueError("Too many assignments")
        if sum(max(entry.tokens if entry.state != "retired" else 0, spent.get(name, 0))
               for name, entry in plan.items()) > self.quota:
            raise ValueError("Plan exceeds the shared token budget")
        owners = set()
        descendant_costs = {name: 0 for name in plan}
        for name, entry in plan.items():
            if name == "executive":
                continue
            if entry.role == "executive" or entry.supervisor is None:
                raise ValueError("Only the owner executive may lack a supervisor")
            chain = list(ancestors(plan, name))
            parent = chain[0]
            if (not ROLES[parent.role].manages or (entry.state != "retired" and parent.state == "retired")
                    or entry.delegation_tokens > parent.delegation_tokens
                    or (entry.delegation_tokens and not ROLES[entry.role].manages)
                    or not all(covers(parent.reads, path) for path in entry.reads)
                    or not all(covers(parent.grants, path) for path in entry.grants)):
                raise ValueError("Supervisor cannot delegate that role or scope")
            for ancestor in chain:
                descendant_costs[ancestor.identity] += max(entry.tokens if entry.state != "retired" else 0, spent.get(name, 0))
            if entry.output is not None:
                root = ROOT + "/" + ROLES[entry.role].namespace
                if not entry.output.startswith(root + "/") or not covers(entry.grants, entry.output):
                    raise ValueError("Output must be in the role's authorized namespace")
                if entry.state != "retired":
                    if any(covers((owner,), entry.output) or covers((entry.output,), owner) for owner in owners):
                        raise ValueError("Conflicting output ownership")
                    owners.add(entry.output)
            if not ROLES[entry.role].manages and entry.output is None:
                raise ValueError("Operational roles require an output address")
            for dependency in entry.requires:
                prior = plan.get(dependency)
                if (prior is None or prior.output is None or (entry.state != "retired" and prior.state == "retired")
                        or not covers(entry.reads, prior.output)):
                    raise ValueError("Dependency output is unavailable or outside read scope")
        if any(cost > plan[name].delegation_tokens for name, cost in descendant_costs.items()):
            raise ValueError("Department exceeds the supervisor's delegation budget")
        ready = {name for name, entry in plan.items() if not entry.requires}
        pending = set(plan) - ready
        while pending:
            new = {name for name in pending if set(plan[name].requires) <= ready}
            if not new:
                raise ValueError("Dependency cycle")
            ready.update(new)
            pending.difference_update(new)

    def _proposed_plan(self, db, actor, revision, operations):
        if not isinstance(operations, list) or len(operations) > MAX_ASSIGNMENTS:
            raise ValueError("Expected a bounded list of plan operations")
        current, original = self._plan(db)
        manager = original.get(actor)
        if current != revision:
            raise ValueError("Stale organization revision")
        if manager is None or manager.state != "ready" or not ROLES[manager.role].manages:
            raise ValueError("Only an active supervisor may revise assignments")
        new = original.copy()
        touched = set()
        for action in operations:
            if not isinstance(action, dict):
                raise ValueError("Plan operations must be objects")
            operation = action.get("op")
            if operation == "assign" and action.keys() == {"op", "assignment"}:
                entry = Assignment.parse(action["assignment"])
                if entry.state != "ready":
                    raise ValueError("Assign requires a ready assignment")
                name = entry.identity
            elif operation == "lifecycle" and action.keys() == {"op", "identity", "state"}:
                name = action["identity"]
                prior = new.get(name) if isinstance(name, str) else None
                if prior is None or action["state"] not in ("ready", "suspended", "retired"):
                    raise ValueError("Invalid lifecycle action")
                entry = replace(prior, state=action["state"])
            else:
                raise ValueError("Unknown or malformed organization operation")
            if name in ("executive", actor):
                raise ValueError("Supervisor authority is fixed for the acting agent")
            if name in touched:
                raise ValueError("A plan batch may modify an assignment only once")
            touched.add(name)
            prior = original.get(name)
            if prior is not None:
                if actor not in {parent.identity for parent in ancestors(original, name)}:
                    raise ValueError("Assignment belongs to another department")
                if prior.state in ("completed", "retired") and entry.state != "retired":
                    raise ValueError("Completed and retired work is immutable")
            new[name] = entry
        self._validate(new, self._budget(db))
        for entry in new.values():
            if entry == original.get(entry.identity):
                continue
            if (actor not in {parent.identity for parent in ancestors(new, entry.identity)}
                    or not all(covers(manager.reads, path) for path in entry.reads)
                    or not all(covers(manager.grants, path) for path in entry.grants)):
                raise ValueError("Supervisor lacks authority over the requested assignment")
        return new

    def preview(self, actor, revision, operations):
        """Validate a proposed batch without changing the plan or reserving resources."""
        with closing(self.kernel.connect()) as db, db:
            db.execute("BEGIN")
            return self._proposed_plan(db, actor, revision, operations)

    def apply(self, actor, revision, operations):
        """Apply a typed batch atomically. Empty batches record a decision to retain the plan."""
        with closing(self.kernel.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            new = self._proposed_plan(db, actor, revision, operations)
            db.execute("UPDATE organization SET revision=?,plan=? WHERE id=1",
                       (revision + 1, encoded({key: asdict(entry) for key, entry in new.items()})))
            self._event(db, "plan", actor, {"revision": revision + 1, "operations": operations})
            return revision + 1

    def _write(self, db, path, author, value, status, provenance):
        content = encoded(value)
        if len(content) > 48000 or len(encoded(provenance)) > 4800:
            raise ValueError("Blackboard record exceeds its storage bounds")
        digest = hashlib.sha256(content.encode()).hexdigest()
        db.execute("INSERT INTO blackboard_records(address,author,digest,data,status,provenance) VALUES (?,?,?,?,?,?)",
                   (address(path), author, digest, content, status, encoded(provenance)))
        return digest

    def observe(self, path, value, *, provenance):
        """Publish an operator-supplied fact from trusted observation or verification."""
        if not provenance:
            raise ValueError("An observed fact requires provenance")
        with closing(self.kernel.connect()) as db, db:
            return self._write(db, path, "runtime", value, "verified", provenance)

    def submit(self, actor, path, value, *, provenance):
        with closing(self.kernel.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            _, plan = self._plan(db)
            entry = plan.get(actor)
            if entry is None or entry.state != "ready" or entry.output != address(path) or not covers(entry.grants, path):
                raise ValueError("Assignment does not own this output")
            if not isinstance(value, dict) or value.keys() != {"content"} or not isinstance(value["content"], str):
                raise ValueError("Expected the role's content envelope")
            return self._write(db, path, actor, value, "hypothesis", provenance)

    def context(self, actor, paths, *, chars=5400):
        """Load selected accessible records, including provenance, within one prompt budget."""
        if not isinstance(paths, (list, tuple)) or len(paths) > 32 or type(chars) is not int or chars < 2:
            raise ValueError("Invalid context selection")
        with closing(self.kernel.connect()) as db:
            _, plan = self._plan(db)
            entry = plan.get(actor)
            if entry is None or entry.state == "retired":
                raise ValueError("Unknown or retired reader")
            requested = [address(path) for path in paths]
            if not all(covers(entry.reads, path) for path in requested):
                raise ValueError("Blackboard read outside assignment scope")
            context = []
            for path in dict.fromkeys(requested):
                row = db.execute("SELECT author,digest,data,status,provenance FROM blackboard_records WHERE address=? "
                                 "ORDER BY seq DESC LIMIT 1", (path,)).fetchone()
                if row is not None:
                    author, digest, data, status, provenance = row
                    record = dict(address=path, author=author, digest=digest, content=json.loads(data), status=status,
                                  provenance=json.loads(provenance))
                    if len(encoded([*context, record])) <= chars:
                        context.append(record)
            return context

    def call(self, actor, paths, *, tokens, seconds, seed, schema, extra=None):
        """Construct an authorized context and use one dispatch on the shared kernel."""
        with closing(self.kernel.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            _, plan = self._plan(db)
            entry = plan.get(actor)
            if entry is None or entry.state != "ready" or any(plan[dep].state != "completed" for dep in entry.requires):
                raise ValueError("Assignment is inactive or waiting on dependencies")
            consumed = self._budget(db)
            if type(tokens) is not int or not 0 < tokens <= entry.tokens - consumed.get(actor, 0):
                raise ValueError("Dispatch exceeds assignment budget")
            if sum(consumed.values()) + tokens > self.quota:
                raise ValueError("Dispatch exceeds shared token budget")
            needed = [plan[dep].output for dep in entry.requires]
            context = self.context(actor, tuple(dict.fromkeys([*needed, *paths])))
            if not set(needed) <= {record["address"] for record in context}:
                raise ValueError("Required blackboard records exceed the context budget or are missing")
            sequence = db.execute("INSERT INTO organization_dispatch(agent,tokens) VALUES (?,?)", (actor, tokens)).lastrowid
        job = f"org-{sequence}"
        self.kernel.add(Agent(job, entry.role, entry.objective, {"selected_records": context, "assignment": extra or {}},
                              max_tokens=tokens, max_seconds=seconds, output_schema=schema))
        dispatch = self.kernel.dispatch(tokens=tokens, seconds=seconds, seed=seed, identity=job)
        state = self.kernel.results()[job]
        with closing(self.kernel.connect()) as db, db:
            self._event(db, "dispatch", actor, {"id": job, "events": dispatch})
        return state["output"] if state["state"] == "completed" else None

    def outcome(self, actor, status, fingerprint, *, evidence):
        if status not in ("verified", "behavior_failure", "recoverable", "evidence_required", "conflict") or not evidence:
            raise ValueError("An outcome requires a recognized status and recorded evidence")
        if not isinstance(fingerprint, str) or not 0 < len(fingerprint) <= 120:
            raise ValueError("An outcome requires a bounded fingerprint")
        with closing(self.kernel.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            _, plan = self._plan(db)
            entry = plan.get(actor)
            if entry is None or entry.state != "ready":
                raise ValueError("Verification refers to an inactive assignment")
            if status == "verified":
                output = db.execute("SELECT author FROM blackboard_records WHERE address=? ORDER BY seq DESC LIMIT 1",
                                    (entry.output,)).fetchone() if entry.output else None
                if entry.output and output != (actor,):
                    raise ValueError("The verified assignment has no published output")
                plan[actor] = replace(entry, state="completed")
                db.execute("UPDATE organization SET revision=revision+1,plan=? WHERE id=1",
                           (encoded({name: asdict(item) for name, item in plan.items()}),))
            self._event(db, "outcome", actor, dict(status=status, fingerprint=fingerprint, evidence=evidence))

    def request(self, actor, proposal):
        """Record a worker's evidence request tied to an authorized, current record."""
        if (not isinstance(proposal, dict) or proposal.keys() != {"kind", "detail", "address", "digest"}
                or proposal["kind"] not in ("evidence", "conflict") or not isinstance(proposal["detail"], str)
                or not 0 < len(proposal["detail"].strip()) <= 500):
            raise ValueError("Malformed investigation request")
        records = self.context(actor, [proposal["address"]])
        if not records or records[0]["digest"] != proposal["digest"]:
            raise ValueError("Investigation request must cite a current accessible record")
        status = "evidence_required" if proposal["kind"] == "evidence" else "conflict"
        self.outcome(actor, status, proposal["digest"], evidence=proposal)

    def exception(self, actor, policy=ExceptionPolicy()):
        """Return an escalation only for actionable evidence after the observation window."""
        events = [event for event in self.events() if event["agent"] == actor]
        outcomes = [event for event in events if event["kind"] == "outcome"]
        if not outcomes:
            return None
        latest = outcomes[-1]
        intervention = max((event["sequence"] for event in events if event["kind"] == "intervention"), default=0)
        recent = sum(event["sequence"] > intervention for event in outcomes)
        if intervention and recent < policy.cooldown:
            return None
        issue = latest["data"]
        if issue["status"] == "behavior_failure":
            matching = 0
            for event in reversed(outcomes):
                if (event["sequence"] <= intervention or event["data"]["status"] != issue["status"]
                        or event["data"]["fingerprint"] != issue["fingerprint"]):
                    break
                matching += 1
            if matching < policy.failures:
                return None
        elif issue["status"] not in ("evidence_required", "conflict"):
            return None
        return latest

    def record_intervention(self, actor, issue_sequence, decision):
        with closing(self.kernel.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            issue = db.execute("SELECT 1 FROM organization_events WHERE seq=? AND kind='outcome' AND agent=?",
                               (issue_sequence, actor)).fetchone()
            if issue is None:
                raise ValueError("Intervention must cite a recorded outcome")
            if not db.execute("INSERT OR IGNORE INTO organization_interventions(issue) VALUES (?)", (issue_sequence,)).rowcount:
                raise ValueError("The outcome already has an intervention decision")
            self._event(db, "intervention", actor, {"issue_sequence": issue_sequence, "decision": decision})
