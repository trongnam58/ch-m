"""Access-aware graph retrieval: rule, law, activity types, roles, events, people.

A walk starts at a rule, reaches its legal text and the case events it reads. With
early=True a node is checked before it enters the queue, so a forbidden event is never
held. early=False filters at the end and is kept as a control. `sql_retrieve` states the
same right as one SQL predicate and must return the same events: the graph adds the
path from law to event to role, not extra answers.
"""

import sqlite3
from collections import defaultdict, deque
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass

from ..core.graph import ACT, CREATE, catalog, clause_index, identifier
from ..logic.assumptions import activities
from .rights import RESOURCE, Access, Policy


@dataclass(frozen=True)
class Retrieval:
    clause: str
    references: tuple  # provisions the clause points to
    events: tuple  # positions of the events the viewer may read
    offers: Mapping  # event position -> offer it belongs to, when recorded
    roles: Mapping  # event position -> role of its performer, when known
    held: int  # event nodes that entered the queue
    forbidden: int  # of those, nodes the viewer may not see


def reads(rule: str) -> frozenset:
    return activities(rule)


READ = frozenset().union(*map(reads, catalog()))


class Knowledge:
    """The public part of the graph, joined to one case at a time."""

    def __init__(self, policy: Policy):
        self.policy = policy
        self.edges = defaultdict(list)
        self.sees = defaultdict(set)  # activity type -> roles
        clauses = clause_index()
        for code, rule in catalog().items():
            self.edges["rule", code].append(("law", rule.clause))
            self.edges["rule", code] += [("type", a) for a in sorted(reads(code))]
            self.edges["law", rule.clause] = [("cited", t) for _, t in clauses[rule.clause]["links"]]
        for person, role in policy.people.items():
            self.edges["person", person].append(("role", role))
        for role, types in policy.roles.items():
            for a in types:
                self.sees[a].add(role)

    def holders(self, types: Iterable[str]) -> list:
        """Roles that may see all these types, the least privileged first."""
        able = set.intersection(*(self.sees[a] for a in types)) if types else set()
        return sorted(able, key=lambda r: (len(self.policy.roles[r]), r))

    def retrieve(self, rule: str, rows: Sequence[Mapping], access: Access, early: bool = True) -> Retrieval:
        case = defaultdict(list)
        for i, r in enumerate(rows):
            case["type", r[ACT]].append(("event", i))
            if (who := identifier(r.get(RESOURCE))) is not None:
                case["event", i].append(("person", who))
            offer = r.get("EventID") if r[ACT] == CREATE else r.get("OfferID")
            if (o := identifier(offer)) is not None:
                case["event", i].append(("offer", o))
        start = ("rule", rule)
        queue, reached = deque([start]), {start: None}
        while queue:
            node = queue.popleft()
            for nxt in (*self.edges.get(node, ()), *case.get(node, ())):
                if nxt in reached:
                    continue
                if early and nxt[0] == "event" and not access.sees(rows[nxt[1]]):
                    continue
                reached[nxt] = node
                queue.append(nxt)
        held = [i for kind, i in reached if kind == "event"]
        events = tuple(sorted(i for i in held if access.sees(rows[i])))
        linked = {(i, kind): x for i in events for kind, x in case["event", i]}
        return Retrieval(
            clause=catalog()[rule].clause,
            references=tuple(t for kind, t in reached if kind == "cited"),
            events=events,
            offers={i: o for (i, kind), o in linked.items() if kind == "offer"},
            roles={
                i: self.policy.people[p]
                for (i, kind), p in linked.items()
                if kind == "person" and p in self.policy.people
            },
            held=len(held),
            forbidden=sum(not access.sees(rows[i]) for i in held),
        )


def sql_retrieve(rule: str, rows: Sequence[Mapping], policy: Policy, access: Access) -> tuple:
    """The control with equal rights: one join over the same facts."""
    with sqlite3.connect(":memory:") as db:
        db.executescript(
            "CREATE TABLE event(i, act, who); CREATE TABLE reads(act);"
            "CREATE TABLE member(who, role); CREATE TABLE may(role, act);"
        )
        db.executemany(
            "INSERT INTO event VALUES (?,?,?)",
            [(i, r[ACT], identifier(r.get(RESOURCE))) for i, r in enumerate(rows)],
        )
        db.executemany("INSERT INTO reads VALUES (?)", [(a,) for a in reads(rule)])
        db.executemany("INSERT INTO member VALUES (?,?)", policy.people.items())
        db.executemany("INSERT INTO may VALUES (?,?)", [(r, a) for r, s in policy.roles.items() for a in s])
        found = db.execute(
            """SELECT DISTINCT e.i FROM event e JOIN reads USING (act)
            WHERE :all OR e.who = :who OR e.act IN
              (SELECT act FROM may JOIN member USING (role) WHERE who = :who) ORDER BY e.i""",
            {"who": access.person, "all": access.activities is None},
        ).fetchall()
    return tuple(i for (i,) in found)
