"""Experimental persistent, serial inference scheduler.

An operator owns one scheduler process per database. Each dispatch uses the same
backend instance and reconstructs its message list from stored task metadata.
"""
import json
import math
import sqlite3
from contextlib import closing
from dataclasses import asdict, dataclass, field
from pathlib import Path
from time import monotonic

from .backend import reply_measurements, request_digest
from .workspace import parse_json

TERMINAL = {"completed", "cancelled", "failed", "blocked"}


@dataclass(frozen=True)
class Agent:
    identity: str
    role: str
    objective: str
    inputs: dict = field(default_factory=dict)
    dependencies: tuple[str, ...] = ()
    priority: int = 0
    max_tokens: int = 256
    max_seconds: float = 30
    permissions: tuple[str, ...] = ("infer",)
    output_schema: dict | None = None


class Kernel:
    def __init__(self, database: Path, backend, max_context_chars=8000,
                 max_agents=1000, max_findings=5000, *, journal_dispatch=False):
        self.database = database
        self.backend = backend
        self.max_context_chars = max_context_chars
        self.max_agents = max_agents
        self.max_findings = max_findings
        self.journal_dispatch = journal_dispatch
        with closing(self.connect()) as db, db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS agents (
                    id TEXT PRIMARY KEY, spec TEXT NOT NULL, priority INTEGER NOT NULL,
                    state TEXT NOT NULL, output TEXT
                );
                CREATE TABLE IF NOT EXISTS facts (
                    key TEXT NOT NULL, digest TEXT NOT NULL, agent TEXT NOT NULL,
                    status TEXT NOT NULL, evidence TEXT NOT NULL,
                    PRIMARY KEY (key, digest, agent)
                );
            """)
            if journal_dispatch:
                db.execute("""CREATE TABLE IF NOT EXISTS dispatch_log (
                    sequence INTEGER PRIMARY KEY, started TEXT NOT NULL, finished TEXT
                )""")

    def connect(self):
        return sqlite3.connect(self.database)

    def add(self, agent: Agent):
        if not agent.identity or not agent.role or not agent.objective:
            raise ValueError("Identity, role and objective are required")
        if (agent.max_tokens <= 0 or agent.max_seconds <= 0
                or not math.isfinite(agent.max_seconds) or agent.permissions != ("infer",)):
            raise ValueError("Agent must have positive limits and infer-only permissions")
        fields = asdict(agent)
        if agent.output_schema is None:
            del fields["output_schema"]
        elif not isinstance(agent.output_schema, dict) or agent.output_schema.get("type") != "object":
            raise ValueError("Agent output schemas must describe a JSON object")
        spec = json.dumps(fields, sort_keys=True)
        if len(spec) > self.max_context_chars:
            raise ValueError("Agent specification exceeds context limit")
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            existing = {row[0] for row in db.execute("SELECT id FROM agents")}
            if len(existing) >= self.max_agents:
                raise ValueError("Agent registry is full")
            if not set(agent.dependencies) <= existing:
                raise ValueError("Register dependencies before their dependents")
            db.execute("INSERT INTO agents VALUES (?, ?, ?, 'pending', NULL)",
                       (agent.identity, spec, agent.priority))

    def transition(self, identity, action):
        moves = {
            "suspend": (("pending",), "suspended"),
            "resume": (("suspended",), "pending"),
            "cancel": (("pending", "suspended", "running"), "cancelled"),
            "recover": (("running",), "pending"),
        }
        previous, target = moves[action]
        placeholders = ",".join("?" for _ in previous)
        with closing(self.connect()) as db, db:
            cursor = db.execute(
                f"UPDATE agents SET state=? WHERE id=? AND state IN ({placeholders})",
                (target, identity, *previous),
            )
            return cursor.rowcount == 1

    def results(self):
        with closing(self.connect()) as db:
            return {row[0]: {"state": row[1], "output": json.loads(row[2]) if row[2] else None}
                    for row in db.execute("SELECT id, state, output FROM agents ORDER BY id")}

    def record_finding(self, key, digest, agent, status, evidence):
        """Store content references and provenance without copying source into messages."""
        if status not in {"hypothesis", "verified", "stale"} or not evidence:
            raise ValueError("A finding needs status and evidence")
        if len(key) + len(digest) + len(evidence) > self.max_context_chars:
            raise ValueError("Finding exceeds storage limit")
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            if not db.execute("SELECT 1 FROM agents WHERE id=?", (agent,)).fetchone():
                raise ValueError("Unregistered finding author")
            exists = db.execute("SELECT 1 FROM facts WHERE key=? AND digest=? AND agent=?",
                                (key, digest, agent)).fetchone()
            if not exists and db.execute("SELECT COUNT(*) FROM facts").fetchone()[0] >= self.max_findings:
                raise ValueError("Finding registry is full")
            db.execute("INSERT OR REPLACE INTO facts VALUES (?, ?, ?, ?, ?)",
                       (key, digest, agent, status, evidence))

    def findings(self, key):
        with closing(self.connect()) as db:
            rows = db.execute("SELECT digest, agent, status, evidence FROM facts WHERE key=? "
                              "ORDER BY digest, agent", (key,)).fetchall()
        active = {digest for digest, _, status, _ in rows if status == "verified"}
        return {"conflict": len(active) > 1, "records": [
            dict(digest=digest, agent=agent, status=status, evidence=evidence)
            for digest, agent, status, evidence in rows
        ]}

    def dispatch_history(self):
        if not self.journal_dispatch:
            raise ValueError("Dispatch journaling was not enabled")
        with closing(self.connect()) as db:
            rows = db.execute("SELECT started, finished FROM dispatch_log ORDER BY sequence").fetchall()
        return [json.loads(finished or started) for started, finished in rows]

    def _claim(self, requested=None):
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            states = dict(db.execute("SELECT id,state FROM agents"))
            if "running" in states.values():
                return None
            for identity, raw in db.execute(
                "SELECT id,spec FROM agents WHERE state='pending' ORDER BY priority DESC,id"
            ).fetchall():
                if requested is not None and identity != requested:
                    continue
                spec = json.loads(raw)
                dependencies = [states[dep] for dep in spec["dependencies"]]
                if any(state in TERMINAL - {"completed"} for state in dependencies):
                    db.execute("UPDATE agents SET state='blocked' WHERE id=?", (identity,))
                    states[identity] = "blocked"
                elif all(state == "completed" for state in dependencies):
                    db.execute("UPDATE agents SET state='running' WHERE id=?", (identity,))
                    spec["dependency_outputs"] = {
                        dep: json.loads(db.execute("SELECT output FROM agents WHERE id=?", (dep,)).fetchone()[0])
                        for dep in spec["dependencies"]
                    }
                    return spec
        return None

    def dispatch(self, *, tokens, seconds, seed=0, identity=None):
        """Spend one aggregate budget. Return reservations and actual reported usage."""
        if tokens < 0 or seconds <= 0 or not math.isfinite(seconds):
            raise ValueError("Dispatch requires nonnegative tokens and positive finite seconds")
        deadline = monotonic() + seconds
        events = []
        while tokens > 0 and monotonic() < deadline:
            switch_started = monotonic()
            spec = self._claim(identity)
            if spec is None:
                break
            agent_id = spec["identity"]
            limit = min(tokens, spec["max_tokens"])
            tokens -= limit
            task = {key: spec[key] for key in ("role", "objective", "inputs", "dependency_outputs")}
            messages = [
                {"role": "system", "content": "Complete the assigned objective. Return a JSON object."},
                {"role": "user", "content": json.dumps(task, sort_keys=True)},
            ]
            call_started = monotonic()
            event = {"id": agent_id, "reserved_tokens": limit,
                     "dispatch_seconds": call_started - switch_started,
                     "input_tokens": None, "output_tokens": None}
            state = "failed"
            sequence = None
            deadline_for_call = min(deadline, call_started + spec["max_seconds"])
            try:
                if sum(len(message["content"]) for message in messages) > self.max_context_chars:
                    raise ValueError("Reconstructed context exceeds budget")
                call_seed = seed + len(events)
                schema = spec.get("output_schema")
                if schema is not None:
                    complete = getattr(self.backend, "complete_structured", None)
                    if complete is None:
                        raise ValueError("This backend has no structured decoding adapter")
                    extra = (schema,)
                else:
                    complete, extra = self.backend.complete, ()
                event["request_sha256"] = request_digest(messages, schema)
                if self.journal_dispatch:
                    event.update(seed=call_seed, schema_requested=schema is not None, inference_requested=True)
                    with closing(self.connect()) as db, db:
                        sequence = db.execute("INSERT INTO dispatch_log (started) VALUES (?)",
                                              (json.dumps(event | {"state": "in_flight"}),)).lastrowid
                reply = complete(messages, limit, max(0.001, deadline_for_call - monotonic()), call_seed, *extra)
                event.update(input_tokens=reply.input_tokens, output_tokens=reply.output_tokens,
                             processed_input_tokens=reply.processed_input_tokens,
                             prompt_seconds=reply.prompt_seconds)
                event.update(reply_measurements(reply, limit))
                if getattr(reply, "finish_reason", None) is not None:
                    event["finish_reason"] = reply.finish_reason
                if reply.output_tokens is not None and reply.output_tokens > limit:
                    raise ValueError("Backend exceeded output budget")
                if monotonic() > deadline_for_call:
                    raise ValueError("Inference exceeded time budget")
                if len(reply.text) > self.max_context_chars:
                    raise ValueError("Agent output exceeds storage limit")
                output = parse_json(reply.text)
                if not isinstance(output, dict):
                    raise ValueError("Agent output must be a JSON object")
                state = "completed"
            except (ValueError, OSError, TypeError, LookupError) as exc:
                output = {"error": str(exc)[:500]}
            event["inference_and_decode_seconds"] = monotonic() - call_started
            if state == "failed":
                event.update(output)
            with closing(self.connect()) as db, db:
                cursor = db.execute(
                    "UPDATE agents SET state=?,output=? WHERE id=? AND state='running'",
                    (state, json.dumps(output), agent_id),
                )
                event["state"] = state if cursor.rowcount else "cancelled"
                if sequence is not None:
                    db.execute("UPDATE dispatch_log SET finished=? WHERE sequence=?",
                               (json.dumps(event), sequence))
            events.append(event)
        return events
