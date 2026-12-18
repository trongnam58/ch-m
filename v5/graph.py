"""Single case graph, immutable observations and explicit, versioned evidence edges."""

from __future__ import annotations

import hashlib
import json
import math
from collections import defaultdict
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from types import MappingProxyType

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DEV = ROOT / "results/loan/qa_v2_dev/dev.parquet"
DEV_SHA = "f867c2b7575bb57ad6a88b4e11cb02df171429f6fa244c35928bb420c03a1a35"
RESERVED = "da4d608c212dba2d3a23b6d52adb5fc7c36f7b4fd37b7f690b6fe17aeec834c9"
CASE, ACT, TIME, LIFE = (
    "case:concept:name",
    "concept:name",
    "time:timestamp",
    "lifecycle:transition",
)
CREATE, CREATED, ACCEPT, CANCEL, REFUSE = (
    "O_Create Offer",
    "O_Created",
    "O_Accepted",
    "O_Cancelled",
    "O_Refused",
)
SENT, ONLINE = "O_Sent (mail and online)", "O_Sent (online only)"
PENDING = "A_Pending"
TERMINAL = frozenset((ACCEPT, CANCEL, REFUSE))
STAGES = {CREATED: 0, SENT: 1, ONLINE: 1, ACCEPT: 2, CANCEL: 3}
LINKABLE = frozenset(STAGES) | {REFUSE, "O_Returned"}
INCOMPLETE = frozenset({"schedule", "start", "resume", "suspend", "ate_abort"})
PHASE = {
    CREATED: 1,
    SENT: 2,
    ONLINE: 2,
    "O_Returned": 3,
    ACCEPT: 4,
    REFUSE: 4,
    CANCEL: 4,
}
CHANNELS = ("mail_and_online", "either")
DAY = 86400 * 10**9


def encode(x):
    return json.dumps(
        x, sort_keys=True, ensure_ascii=False, allow_nan=False, separators=(",", ":")
    )


def sha(data):
    return hashlib.sha256(data).hexdigest()


def key(*args):
    return sha(encode(args).encode())


def text(x):
    return x.strip() if isinstance(x, str) and x.strip() else None


def identifier(value):
    """Null-like export tokens must never join two unrelated rows."""
    token = text(value)
    return (
        None
        if not token or token.casefold() in {"null", "none", "<na>", "nan"}
        else token
    )


def scalar(x):
    if not pd.api.types.is_scalar(x):
        raise ValueError("Nested event value")
    if pd.isna(x):
        return None
    if hasattr(x, "isoformat"):
        return x.isoformat()
    if hasattr(x, "item"):
        x = x.item()
    if isinstance(x, float) and not math.isfinite(x):
        raise ValueError("Nonfinite value")
    return x


@dataclass(frozen=True)
class Rule:
    key: str
    clause: str
    template: str
    a: str
    b: str | None = None
    guard: tuple | None = None
    days: int | None = None


@lru_cache(maxsize=1)
def sources():
    def pinned(name, digest):
        data = (ROOT / name).read_bytes().replace(b"\r\n", b"\n")
        if sha(data) != digest:
            raise ValueError("Rule or policy snapshot changed: " + name)
        return json.loads(data)

    config = pinned(
        "configs/loan_workflow.json",
        "51ae02a613f9ef1146859156d1bdec34929d9d746bd1917616c930d4ac86f3cd",
    )
    legal = pinned(
        "data/processed/loan_policy_2008_48.json",
        "9b7d73ea6d8bd7ac04905bcef6b2cec1e5fec18f9d9f361582dd703a82d82ec5",
    )
    return config, legal


@lru_cache(maxsize=1)
def catalog():
    config, legal = sources()
    nodes = {n["id"]: n for n in legal["policy"]["nodes"]}
    rules = {}
    for spec in config["application_controls"]:
        rule = Rule(
            **(spec | {"guard": tuple(spec["guard"]) if spec.get("guard") else None})
        )
        if rule.clause not in nodes or any(
            a and a not in legal["activities"] for a in (rule.a, rule.b)
        ):
            raise ValueError("Unresolved legal or activity reference")
        rules[rule.key] = rule
    if list(rules) != [f"R{i:02}" for i in range(1, 23)]:
        raise ValueError("Expected 22 controls")
    return MappingProxyType(rules)


def clause_index():
    policy = sources()[1]["policy"]
    wanted = {r.clause for r in catalog().values()}
    return {
        n["id"]: {
            "text": n["props"].get("text", ""),
            "links": [
                [e["type"], e["target"]]
                for e in policy["edges"]
                if e["source"] == n["id"]
            ],
        }
        for n in policy["nodes"]
        if n["id"] in wanted
    }


@dataclass(frozen=True, eq=False)
class Event:
    uid: str
    pos: int
    eid: str | None
    act: str
    life: str
    time: int | None
    values: MappingProxyType

    @property
    def owner(self):
        return (
            self.eid if self.act == CREATE else identifier(self.values.get("OfferID"))
        )


def check_link(g, e, owner, *, confirm=False):
    """Apply the same identity, timing and stage checks to new and recorded links."""
    if (
        e.act not in LINKABLE
        or (e.owner and not (confirm and e.owner == owner))
        or not identifier(owner)
        or identifier(owner) != owner
    ):
        return "unavailable_target"
    if issue := g.issue(e):
        return issue
    c = g.origin(owner)
    if not c or g.issue(c):
        return "missing_or_invalid_origin"
    if c.time >= e.time:
        return "invalid_time"
    if g.warning(owner):
        return "inconsistent_offer"
    # Inspect all neighbors. Report structural contradictions ahead of missing data,
    # independent of the order in which conflicting rows appeared in an export.
    problems = set()
    for other in g.offers.get(owner, ()):
        if other is e or other.act not in LINKABLE:
            continue
        if g.issue(other, True):
            problems.add("unreliable_history")
            continue
        if other.time == e.time:
            problems.add("ambiguous_time")
        if PHASE[e.act] in (1, 2) and PHASE[e.act] == PHASE[other.act]:
            problems.add("duplicate_stage")
        if other.act in TERMINAL and (other.time < e.time or e.act in TERMINAL):
            problems.add("terminal_conflict")
        if e.act in TERMINAL and other.time > e.time:
            problems.add("event_after_terminal")
        if (PHASE[other.act] - PHASE[e.act]) * (other.time - e.time) < 0:
            problems.add("inconsistent_order")
    priorities = (
        "terminal_conflict",
        "event_after_terminal",
        "duplicate_stage",
        "inconsistent_order",
        "unreliable_history",
        "ambiguous_time",
    )
    return next((problem for problem in priorities if problem in problems), None)


def index(events, attr):
    groups = defaultdict(list)
    for e in events:
        val = getattr(e, attr)
        if val is not None:
            groups[val].append(e)
    return MappingProxyType({k: tuple(v) for k, v in groups.items()})


@dataclass(frozen=True)
class Graph:
    case: str
    source: str
    revision: str
    events: tuple
    ids: MappingProxyType
    activities: MappingProxyType
    offers: MappingProxyType
    rules: MappingProxyType
    changes: tuple

    @classmethod
    def build(cls, rows, source):
        if not rows or not text(source):
            raise ValueError("Missing source or case")
        case = identifier(rows[0][CASE])
        if not case or any(r.get(CASE) != case for r in rows):
            raise ValueError("Mixed applications")
        for field in ("source", "version"):
            if any(field in r for r in rows):
                values = {identifier(r.get(field)) for r in rows}
                if None in values or len(values) != 1:
                    raise ValueError("Mixed or missing " + field)
        events = []
        seen = set()
        repeats = defaultdict(int)
        for pos, raw in enumerate(rows):
            row = {k: scalar(v) for k, v in raw.items()}
            a = identifier(row.get(ACT))
            if not a:
                raise ValueError("Missing activity")
            for k in ("EventID", "OfferID"):
                if row.get(k) is not None and not isinstance(row[k], str):
                    raise ValueError("Non-string identifier")
            eid = identifier(row.get("EventID"))
            sig = key(source, row)
            if eid and sig in seen:
                continue
            seen.add(sig)
            t = pd.to_datetime(row.get(TIME), errors="coerce")
            stamp = None if pd.isna(t) or t.tzinfo is None else int(t.value)
            events.append(
                Event(
                    key(sig, repeats[sig]),
                    pos,
                    eid,
                    a,
                    (text(row.get(LIFE)) or "").lower(),
                    stamp,
                    MappingProxyType(row),
                )
            )
            repeats[sig] += 1
        revision = key("v5.1", source, case, sorted(e.uid for e in events))
        return cls._make(case, source, revision, events, ())

    @classmethod
    def _make(cls, case, source, revision, events, changes):
        seq = tuple(sorted(events, key=lambda e: (e.time is None, e.time or 0, e.uid)))
        return cls(
            case,
            source,
            revision,
            seq,
            index(seq, "eid"),
            index(seq, "act"),
            index(seq, "owner"),
            catalog(),
            changes,
        )

    def members(self, act, channel=CHANNELS[0]):
        if act == SENT and channel == "either":
            return tuple(e for e in self.events if e.act in (SENT, ONLINE))
        return self.activities.get(act, ())

    def one(self, eid):
        hits = self.ids.get(eid, ())
        return hits[0] if len(hits) == 1 else None

    def origin(self, owner):
        e = self.one(owner)
        return e if e and e.act == CREATE else None

    def issue(self, e, linked=False):
        if not e.eid:
            return "missing_identity"
        if self.one(e.eid) is not e:
            return "conflict_identity"
        if e.time is None:
            return "missing_time"
        if e.life != "complete":
            return "missing_completion"
        if e.act == CREATE and identifier(e.values.get("OfferID")) not in (None, e.eid):
            return "conflict_origin"
        if linked and e.act != CREATE:
            c = self.origin(e.owner)
            if not e.owner:
                return "missing_link"
            if not c:
                return "conflict_origin" if e.owner in self.ids else "missing_origin"
            problem = self.issue(c)
            if problem:
                return problem
            if c.time >= e.time:
                return "conflict_time" if c.time > e.time else "ambiguous_time"
        return None

    def warning(self, owner, until=None):
        if not owner:
            return False
        acts = [
            e.act
            for e in self.offers.get(owner, ())
            if e.life == "complete"
            and (until is None or e.time is None or e.time <= until)
        ]
        return any(
            sum(a in group for a in acts) > 1
            for group in ({CREATED}, {SENT, ONLINE}, TERMINAL)
        )

    def edges(self):
        """Typed, case-local adjacency. Raw link assertions may still be inconsistent."""
        for k, r in self.rules.items():
            yield (k, "REFERENCES", r.clause)
            yield (k, "TEMPLATE", r.template)
            if r.guard:
                yield (k, "FILTER_A", encode(r.guard))
            if r.days:
                yield (k, "WITHIN_DAYS", str(r.days))
            for kind, act in (("A", r.a), ("B", r.b)):
                if act:
                    yield (k, kind, "activity:" + act)
        for e in self.events:
            yield ("case:" + self.case, "HAS_EVENT", e.uid)
            yield (e.uid, "ACTIVITY", "activity:" + e.act)
            if e.owner:
                yield (
                    e.uid,
                    "CREATES" if e.act == CREATE else "CLAIMS_OFFER",
                    "offer:" + e.owner,
                )
        for item in self.changes:
            yield (
                self.one(item["event"]).uid,
                "SUPPORTED_BY",
                "document:" + item["document"],
            )
