"""Case studies: everything that needs a person, not only a table of verdicts.

For each person who worked on a clean case this counts how often a right is mistaken for
a damaged log, tests that hidden events cannot reach an answer, compares graph and SQL
retrieval, routes open checks to one other role, checks the wording, and lets the access
log audit itself. Counts only.
"""

import json
import tempfile
from collections import Counter
from collections.abc import Mapping, Sequence
from pathlib import Path
from random import Random

from ..core import sql as controls
from ..core.graph import catalog, key
from ..logic.assumptions import BINARY
from . import ask, explain, facts, gate, noise, rights, service
from .judge import judge, observe
from .kg import sql_retrieve

QUESTIONS = (
    "Hồ sơ này có vấn đề gì, xem gì trước?",
    "Vì sao R{:02}?",
    "R{:02} còn thiếu gì?",
    "R{:02} thì hỏi vai trò nào?",
    "R{:02} căn cứ điều luật nào?",
)


def answers(desk: service.Desk, rows: Sequence[Mapping], access: rights.Access) -> str:
    """Everything the system could tell this person about this case."""
    sight = desk.look(rows, access)
    return json.dumps([desk.overview(sight), *(desk.packet(sight, k) for k in catalog())])


def blame(desk, rows, access, sight) -> Counter:
    """Does the system call a sound log damaged because a right hides part of it?"""
    blind = judge(observe(rights.view(rows, access)), desk.model)
    return Counter(
        {
            "views": 1,
            "declared": int(any(f.doubted for f in sight.findings.values())),
            "undeclared": int(any(f.doubted for f in blind.values())),
        }
    )


def retrieval(desk, rows, access) -> Counter:
    """Checking each hop, filtering at the end and one SQL join: same events or not."""
    out = Counter()
    for code in catalog():
        early = desk.graph.retrieve(code, rows, access)
        late = desk.graph.retrieve(code, rows, access, early=False)
        joined = sql_retrieve(code, rows, desk.policy, access)
        out["queries"] += 1
        out["equal"] += early.events == late.events == joined
        out["early held"] += early.held
        out["early forbidden"] += early.forbidden
        out["late held"] += late.held
        out["late forbidden"] += late.forbidden
    return out


def rewrites(rows: Sequence[Mapping], access: rights.Access, rng: Random) -> list:
    """The same visible part with four different hidden parts."""
    seen = rights.view(rows, access)
    unseen = [r for r in rows if not access.sees(r)]
    half = [r for r in unseen if rng.random() < 0.5]
    damaged = [r for r in noise.corrupt(unseen, rng) if not access.sees(r)] if unseen else []
    doubled = [*unseen, *({**r, "EventID": key(r["EventID"], "twin")} for r in unseen)]
    return [controls.visible([*seen, *part]) for part in ([], half, damaged, doubled)]


def leaks(desk, rows, access, gold, rng) -> Counter:
    """Do the hidden events show in our answers, or in the verdict on the whole log?"""
    out = Counter()
    mine, changed = answers(desk, rows, access), set()
    for other in rewrites(rows, access, rng):
        out["rewrites"] += 1
        out["answers changed"] += answers(desk, other, access) != mine
        sql = controls.sql(other, True)
        changed |= {k for k, y in gold.items() if sql[k] != y}
    out["label pairs"] += len(gold)
    out["label pairs changed"] += len(changed)
    return out


def routing(desk, rows, sight, gold) -> Counter:
    """One hand-over: an open check goes to the least privileged role that may see the rest."""
    out, looked = Counter(), {}
    for code, y in gold.items():
        level, statement, _ = sight.levels[code]
        if y not in BINARY:
            continue
        out["pairs"] += 1
        if level == gate.CONCLUDED:
            out["first"] += 1
            out["first wrong"] += statement != y
            continue
        types = explain.hidden_types(sight.findings[code], sight.withheld)
        if not types:
            out["not a matter of rights"] += 1
            continue
        able = desk.graph.holders(types)
        if not able:
            out["no role may see it"] += 1
            continue
        role = able[0]
        if role not in looked:
            colleague = rights.Access("", role, rights.HANDLE, desk.policy.roles[role])
            looked[role] = desk.look(rows, colleague)
        out["sent"] += 1
        level, statement, _ = looked[role].levels[code]
        if level == gate.CONCLUDED:
            out["second"] += 1
            out["second wrong"] += statement != y
    return out


def wording(desk, sight, rng) -> Counter:
    """Template texts must pass, harmless rewordings too, and every planted mistake must not."""
    out = Counter()
    for intent in (*ask.ABOUT_A_RULE, ask.OVERVIEW):
        whole = intent == ask.OVERVIEW
        packet = desk.overview(sight) if whole else desk.packet(sight, rng.choice(list(catalog())))
        text = explain.narrate(packet, intent)
        out["texts"] += 1
        out["words"] += sum(len(s["text"].split()) for s in text)
        out["template refused"] += bool(explain.check(text, packet, intent))
        out["rewordings"] += 1
        out["rewording refused"] += bool(explain.check(explain.reword(text, rng), packet, intent))
        for mistake, wrong in explain.falsify(text, desk.names, rng).items():
            out["mistake", mistake, "made"] += 1
            out["mistake", mistake, "caught"] += bool(explain.check(wrong, packet, intent))
    return out


def reseal(lines: Sequence[Mapping]) -> list:
    """An insider who edits the access log and also recomputes every hash."""
    out, prev = [], ""
    for x in lines:
        body = {**{k: v for k, v in x.items() if k != "hash"}, "prev": prev}
        out.append({**body, "hash": key(body)})
        prev = out[-1]["hash"]
    return out


def _without(*events):
    return lambda lines, _: reseal([x for x in lines if x["event"] not in events])


def _refused(change):
    """Apply `change` to the last line of every refused request."""

    def alter(lines, _):
        refused = {x["request"] for x in lines if x["event"] == service.DENIED}
        closing = [x["request"] in refused and x["event"] == service.CLOSED for x in lines]
        return reseal([change(x) if hit else x for x, hit in zip(lines, closing, strict=True)])

    return alter


def _as_stranger(lines, stranger, **detail):
    """Every granted request, rewritten as if a stranger had made it."""
    granted = {x["request"] for x in lines if x["event"] == service.ALLOWED}

    def change(x):
        extra = detail if x["event"] == service.ALLOWED else {}
        return {**x, "person": stranger, "detail": {**x["detail"], **extra}}

    return reseal([change(x) if x["request"] in granted else x for x in lines])


# name -> (how an insider who can recompute every hash alters the log, who must notice)
BREACHES = {
    "line deleted": (lambda lines, _: [*lines[:2], *lines[3:]], "chain"),
    "lines reordered": (lambda lines, _: reseal(lines[::-1]), "chain"),
    "access decision removed": (_without(service.ALLOWED), "controls"),
    "text check removed": (_without(service.CHECKED), "controls"),
    "request never closed": (_without(service.CLOSED), "controls"),
    "data read after a refusal": (_refused(lambda x: {**x, "event": service.FETCHED}), "controls"),
    "answer after a refusal": (_refused(lambda x: {**x, "event": service.ANSWERED}), "paths"),
    "reading left out": (_without(service.FETCHED, service.CHECKED, service.ANSWERED), "paths"),
    "stranger let in": (_as_stranger, "decisions"),
    "grant without a role": (lambda lines, who: _as_stranger(lines, who, role=None), "decisions"),
    "grant under an unknown policy": (
        lambda lines, who: _as_stranger(lines, who, policy="x"),
        "decisions",
    ),
}


def sessions(desk, cid, rows, people, rng) -> Counter:
    """Everyone asks once, plus a colleague who never touched the case."""
    out = Counter()
    strangers = sorted(set(desk.policy.people) - set(people))
    with tempfile.TemporaryDirectory() as folder:
        ledger = service.Ledger(Path(folder) / "access.jsonl")
        session = service.Session(desk, {cid: rows}, ledger)
        for person in [*people, *strangers[:1]]:
            text = rng.choice(QUESTIONS).format(rng.randint(1, 22))
            got = session.ask(person, rights.HANDLE, cid, text)
            out["asked"] += 1
            out["refused"] += got["text"] == [service.REFUSED]
        lines = ledger.lines()
    policies = {rights.version(desk.policy): desk.policy}
    audit = service.audit(lines, policies, {cid: rows})
    out["false alarms"] += sum(len(audit[k]) for k in service.PROBLEMS)
    for name, (alter, part) in BREACHES.items():
        stranger = strangers[0] if strangers else ""
        found = service.audit(alter(lines, stranger), policies, {cid: rows})
        out["breach", name, "made"] += 1
        out["breach", name, "found"] += bool(found[part])
    return out


def case(world: facts.World, desk: service.Desk, cid: str) -> dict[str, Counter]:
    rows, gold, rng = world.clean[cid], world.gold[cid], Random("study/" + cid)
    out = {n: Counter() for n in ("blame", "retrieval", "leaks", "routing", "wording")}
    people = facts.team(rows, world.policy)
    for person in people:
        access = rights.decide(world.policy, person, rights.HANDLE, rows)
        sight = desk.look(rows, access)
        out["blame"].update(blame(desk, rows, access, sight))
        out["retrieval"].update(retrieval(desk, rows, access))
        out["leaks"].update(leaks(desk, rows, access, gold, rng))
        out["routing"].update(routing(desk, rows, sight, gold))
        out["wording"].update(wording(desk, sight, rng))
    return out | {"sessions": sessions(desk, cid, rows, people, rng)}
