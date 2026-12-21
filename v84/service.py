"""Trusted offline boundary for v8.3. Never expose Scenario, Ledger or menus to recipients."""

import hashlib
import json
import re
import sqlite3
import threading
import time
from dataclasses import asdict, dataclass

from v5.graph import catalog
from v5.symbolic import guard
from v60.policy import Grant
from v80.core import Case
from v83.integration import evaluate_case

from .cqe import DENY, Choices, choose, encode
from .evidence import Limit, covers, paths
from .legal import Context, scope


@dataclass(frozen=True)
class Scenario:
    rows: list
    secret: str | None = None
    context: Context | None = None


@dataclass(frozen=True)
class Audience:
    subject: str
    grant: Grant
    mode: str
    status: frozenset
    evidence: frozenset
    fields: frozenset = frozenset({"activity"})
    allow_context: bool = False
    valid_from: int = 0
    valid_until: int = 2**62
    actor_ids: frozenset = frozenset()

    def valid(self, code, now):
        permissions = (
            self.status,
            self.evidence,
            self.fields,
            self.actor_ids,
            self.grant.events,
        )
        return (
            all(
                isinstance(p, frozenset) and all(type(s) is str and s for s in p)
                for p in permissions
            )
            and self.mode in ("strict", "history", "permitted")
            and self.evidence <= self.status <= catalog().keys()
            and code in self.status
            and self.fields <= {"activity", "lifecycle", "predicate"}
            and type(self.allow_context) is bool
            and type(self.valid_from) is int
            and type(self.valid_until) is int
            and self.valid_from <= now < self.valid_until
        )


def digest(value):
    return hashlib.sha256(encode(value).encode()).hexdigest()


class Ledger:
    """Keep one private database for all sessions. In-memory mode is for fixtures."""

    def __init__(self, path=":memory:"):
        self.lock = threading.Lock()
        self.db = sqlite3.connect(path, timeout=15, check_same_thread=False)
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS state(
          owner TEXT PRIMARY KEY, binding TEXT NOT NULL, possible TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS audit(
          id INTEGER PRIMARY KEY, at_time INTEGER, owner TEXT, binding TEXT, purpose TEXT,
          rule TEXT, request TEXT, kind TEXT);
        """)

    def close(self):
        self.db.close()

    def transact(self, owner, binding, audience, query, request, now, initial, respond):
        with self.lock, self.db:
            self.db.execute("BEGIN IMMEDIATE")
            state = self.db.execute(
                "SELECT binding,possible FROM state WHERE owner=?", (owner,)
            ).fetchone()
            body = DENY
            if not state or state[0] == binding:
                live = initial if not state else tuple(json.loads(state[1]))
                body, remaining = respond(live)
                if body != DENY or len(remaining) != len(live):
                    self.db.execute(
                        "INSERT OR REPLACE INTO state VALUES(?,?,?)",
                        (owner, binding, encode(remaining)),
                    )
            public = json.loads(body)
            purpose = audience.grant.purpose
            self.db.execute(
                "INSERT INTO audit(at_time,owner,binding,purpose,rule,request,kind) VALUES(?,?,?,?,?,?,?)",
                (
                    now,
                    owner,
                    binding,
                    purpose if purpose in ("audit", "reconcile", "status") else "-",
                    query if query in catalog() else "-",
                    request if request in ("status", "explain") else "-",
                    public["kind"],
                ),
            )
            return public


class Snapshot:
    """Run the unchanged operator path and cross-check the technical state."""

    def __init__(self, scenario):
        self.case = Case(scenario.rows)
        self.context = scenario.context
        self.secret = scenario.secret
        self.actors = frozenset(
            str(row["org:resource"])
            for row in scenario.rows
            if row.get("org:resource") is not None
        )
        record = evaluate_case(scenario.rows)
        if any(
            self.case.record["decisions"][k] != item["decision"]
            for k, item in record["rules"].items()
        ):
            raise ValueError("Technical decision drift")
        self.signature = (
            self.case.graph.revision,
            self.secret,
            sorted(self.actors),
            asdict(self.context) if self.context is not None else None,
        )

    def eligible(self, a):
        g = a.grant
        level = g.level(self.case.graph.case)
        if self.context is not None and self.context.case != self.case.graph.case:
            return None
        if level == "P2" and self.actors & (a.actor_ids | {a.subject}):
            return None
        return level


def menu(snapshot, a, code, request="explain", strategy="alternative"):
    """All return values are private until the policy has checked the whole response."""
    case = snapshot.case
    level = snapshot.eligible(a)
    if not level or code not in a.status:
        return Choices()
    context = snapshot.context if a.allow_context and level == "P2" else None
    meta = {
        "rule": code,
        "status": case.record["decisions"][code],
        "technical_only": True,
        "policy": scope(code, context),
    }
    label = encode(dict(meta, kind="status"))
    general = (
        encode(dict(meta, kind="status", policy=scope(code))) if context else label
    )
    if (
        request == "status"
        or level != "P2"
        or code not in a.evidence
        or "activity" not in a.fields
    ):
        return Choices(label, public_label=general)
    graph = case.graph
    candidates = case.paths(code) if strategy == "legacy" else paths(case, code)
    aliases = {eid: "E" + str(i) for i, eid in enumerate(sorted(a.grant.events), 1)}
    valid = {
        eid: e for eid in graph.ids if (e := graph.one(eid)) and not graph.issue(e)
    }
    allowed = set(valid) & set(aliases)
    if strategy == "fixed":
        original = covers(candidates, set(valid))[:1]
        options = [x for x in original if set(x) <= allowed]
    else:
        options = covers(candidates, allowed)
    packets = []
    for ids in options:
        evidence = []
        for eid in ids:
            event = valid[eid]
            item = {"ref": aliases[eid], "activity": event.act}
            if "lifecycle" in a.fields:
                item["lifecycle"] = event.life
            rule = graph.rules[code]
            if "predicate" in a.fields and rule.guard and event.act == rule.a:
                result = guard(event, rule)
                if type(result) is bool:
                    field, operator, threshold = rule.guard
                    item["predicate"] = {
                        "field": field,
                        "operator": operator,
                        "threshold": threshold,
                        "holds": result,
                    }
            evidence.append(item)
        packets.append(encode(dict(meta, kind="exact", evidence=evidence)))
    return Choices(label, tuple(packets), general)


class Session:
    """Trusted caller supplies the actual record first, plus the policy's entire domain."""

    def __init__(self, worlds, audience, ledger):
        if not isinstance(audience, Audience) or not isinstance(audience.grant, Grant):
            raise TypeError("Trusted audience required")
        if not re.fullmatch("[A-Za-z0-9_-]{1,64}", audience.subject):
            raise ValueError("Use a pseudonymous subject")
        self._a = audience
        self._ledger = ledger
        self._owner = digest([audience.subject, audience.grant.case])
        snapshots = [Snapshot(w) for w in worlds]
        # A fixed ordering is essential. Optimizing with the actual world first
        # could reveal its position when equally good assignments exist.
        pool = {digest(s.signature): s for s in snapshots}
        keys = sorted(pool)
        self._actual = keys.index(digest(snapshots[0].signature)) if keys else -1
        self._worlds = tuple(pool[k] for k in keys)
        policy = json.dumps(asdict(audience), default=sorted, sort_keys=True)
        self._binding = digest(["v84.1", policy, self._actual, keys])

    def ask(self, code, request="explain"):
        if type(code) is not str or type(request) is not str:
            code = request = "-"
        now = int(time.time())
        a = self._a

        def reply(live):
            if (
                not live
                or self._actual not in live
                or not a.valid(code, now)
                or request not in ("status", "explain")
                or not all(s.eligible(a) for s in self._worlds)
            ):
                return DENY, live
            try:
                menus = [menu(self._worlds[i], a, code, request) for i in live]
                outputs = choose(menus, [self._worlds[i].secret for i in live], a.mode)
            except Limit:
                return DENY, live
            chosen = outputs[live.index(self._actual)]
            return chosen, tuple(
                i for i, y in zip(live, outputs, strict=True) if y == chosen
            )

        try:
            return self._ledger.transact(
                self._owner,
                self._binding,
                a,
                code,
                request,
                now,
                tuple(range(len(self._worlds))),
                reply,
            )
        except (sqlite3.Error, ValueError, TypeError, IndexError, OverflowError):
            return {"kind": "withheld"}
