"""Which valid request to make next, over every open duty of the loans one person may work on.

The old choice (desk.ask) keeps the first step of each check. Here every step a check still needs becomes a
condition of its duty, requests that serve several duties are joined, and the ones that may be made now are
ranked. What may not be made is left out before anything is counted, whatever it would bring.

    gain  = the weights of the duties a request would close if it were answered in full
    score = gain / cost

This is an estimate on that condition and not a forecast: no probability is made up, and what was really
settled is known only after the check has been run again (session.py). Where no request closes a duty, the
conditions it clears decide. The choice is greedy, one step at a time. Nothing says it is the best chain.

It reads the person's own view, the public rules and what was answered before. It is never given a label,
a clean log, a hidden event or a reply that is still to come.
"""

from collections.abc import Container, Iterable, Mapping, Sequence
from fractions import Fraction
from typing import NamedTuple

from openlaw import questions
from v90.base import rights
from v90.core.graph import ACT, key

from . import actions, desk, lawcheck, rules
from .actions import RECORDS, Step

(PREREQUISITE, RUNNING, RIGHTS, WAITING, TRIED) = (
    "phải xong bước trước",
    "chưa hết thời hạn",
    "ngoài quyền người hỏi",
    "đang chờ người có thẩm quyền",
    "đã hỏi, chưa có gì mới",
)
SHARED = frozenset((actions.ASK_POLICY, actions.DECIDE))  # about the law, so about no case
AHEAD = frozenset((actions.ROUTE, actions.SCOPE))  # they open the way and never close a duty


class Content(NamedTuple):
    """One thing to learn. Opening a paper is one request; each thing it has to show is one of these."""

    case: str  # "" when it is about no case
    version: str  # of what it rests on: when that changes, this is another thing to learn
    kind: str
    what: str
    offer: str = ""
    claim: str = ""

    @property
    def request(self) -> tuple[str, ...]:
        same = "" if self.kind in RECORDS or self.kind in (actions.PROOF, actions.CONFIRM) else self.version
        return (self.case, "record" if self.kind in RECORDS else self.kind, self.what, same)


class Unit(NamedTuple):
    case: str
    code: str
    offer: str
    version: str  # of the rule


class Duty(NamedTuple):
    unit: Unit
    needs: tuple[frozenset[Content], ...]  # each has to be met, and any one content of it meets it
    barred: Mapping[Content, str] = {}  # what may not be asked for now, and why

    @property
    def ready(self) -> frozenset[Content]:
        return frozenset().union(*self.needs) - self.barred.keys()


class Known(NamedTuple):
    """What was learned on one loan beyond its records."""

    answers: Mapping[str, str] = {}
    held: frozenset[str] = frozenset()
    scope: Mapping[str, str] = {}
    proven: Mapping[Content, str] = {}  # a paper showed it -> what it showed
    tried: Mapping[Content, str] = {}  # asked before, and why asking again brings nothing


class Costs(NamedTuple):
    """In one unit. Not minutes: nobody has been timed."""

    open: Mapping[str, float] = {}  # by kind of request; 1 when not named
    content: float = 1
    transfer: float = 1
    weights: Mapping[str, float] = {}  # by check; 1 when not named


class Action(NamedTuple):
    request: tuple[str, ...]
    contents: frozenset[Content]
    step: Step  # in the words of the screen
    closes: tuple[Unit, ...]
    serves: tuple[Unit, ...]
    clears: int
    gain: Fraction
    cost: Fraction

    @property
    def score(self) -> Fraction:
        return self.gain / self.cost


def costs(data: Mapping) -> Costs:
    """From a file. Every cost and weight is above zero."""
    parts = (data, data.get("open", {}), data.get("weights", {})) if isinstance(data, Mapping) else (data,)
    if not all(isinstance(x, Mapping) for x in parts):
        raise ValueError("Cấu hình chi phí, mục open và mục weights phải là đối tượng JSON")
    if odd := data.keys() - set(Costs._fields):
        raise ValueError(f"Cấu hình chi phí có mục lạ: {', '.join(sorted(odd))}")
    made = Costs(**data)
    if odd := made.open.keys() - set(actions.KINDS):
        raise ValueError(f"Không có loại việc {', '.join(sorted(odd))}")
    numbers = [*made.open.values(), made.content, made.transfer, *made.weights.values()]
    if not all(
        isinstance(x, int | float) and not isinstance(x, bool) and 0 < x < float("inf") for x in numbers
    ):
        raise ValueError("Mọi chi phí và trọng số phải là số dương")
    return made


# --- from the checks of one loan to its open duties -----------------------------------------


class _Loan(NamedTuple):
    d: desk.Desk
    case: str
    version: str  # of the source of its records
    scope: str  # the law and the source that an answer of policy was asked for
    view: actions.Look
    known: Known


def _rules(d: desk.Desk, code: str, document: str = "") -> list[rules.Rule]:
    """All rules of this check: a control can have several."""
    mine = [c.rule for c in d.checks if c.name == code and (not document or c.document == document)]
    return mine or [r for r in [rules.catalogue().get(code)] if r]


def _said(x: _Loan, acts: Container[str]) -> str:
    """These records as text: a number that is no number cannot be written as JSON."""
    return repr([sorted(r.items(), key=lambda p: p[0]) for r in x.view.rows if r[ACT] in acts])


def _reading(x: _Loan, code: str) -> str:
    """The rule as policy has it read. An answer that leaves the reading as it was changes nothing."""
    said = x.known.answers
    if checks := [c for c in x.d.checks if c.name == code]:
        taken = [(c, lawcheck._taken(c, said)) for c in checks]
        return repr(
            [lawcheck._read(c.rule, [v for n, v in c.readings.items() if t.get(n) == "có"]) for c, t in taken]
        )
    return repr(
        [
            (q, said[q])
            for q in questions.of(x.d.book, code)
            if said.get(q, x.d.book[q].now) != x.d.book[q].now
        ]
    )


def _rests_on(x: _Loan, code: str, step: Step) -> str:
    """What this has to be learned again for, once it changes."""
    if step.kind in SHARED:  # the same question on another law, wording or approved scope is another one
        asked = {**x.d.book, **lawcheck.book(x.d.checks)}.get(step.what[0])
        return key([repr(asked), step.why, x.scope])[:12]
    if step.kind in RECORDS:
        return key([x.version, _said(x, step.what)])[:12]
    # A paper is about its offer and not about the log, which is judged again each time.
    basis = [x.version, repr(_rules(x.d, code, step.what[0] if step.kind == actions.PROOF else ""))]
    if step.kind == actions.CONFIRM:
        basis += [_said(x, desk.reads(x.d, code)), _reading(x, code)]
    return key(basis)[:12]


def _offers(x: _Loan, code: str, step: Step) -> tuple[str, ...]:
    if step.offers or step.kind not in (actions.PROOF, actions.CONFIRM):
        return step.offers or ("",)
    mine = _rules(x.d, code, step.what[0] if step.kind == actions.PROOF else "")
    found = [i for rule in mine for i in rules.instances(rule, x.view.rows)]
    said = rules.NO if step.kind == actions.CONFIRM else rules.YES
    return tuple(
        sorted({i.offer or "" for i in found if i.verdict == said} or {i.offer or "" for i in found})
    ) or ("",)


def _contents(x: _Loan, code: str, step: Step) -> list[Content]:
    case = "" if step.kind in SHARED else x.case
    version, what = _rests_on(x, code, step), ", ".join(step.what)
    return [Content(case, version, step.kind, what, o, step.why) for o in _offers(x, code, step)]


def _alternatives(x: _Loan, code: str, records: Sequence[Step]) -> list[frozenset[Content]]:
    """A step the law asks for may be on record under one of several activities: one of them is enough."""
    acts = {s.what[0] for s in records if s.kind == actions.FIND_RECORD}
    # The rule these records are missing for
    needed = next((r.needed for r in _rules(x.d, code) if acts <= {a for g in r.needed for a in g}), ())
    group = {a: i for i, g in enumerate(needed) for a in g}
    out: dict[tuple, set[Content]] = {}
    for n, s in enumerate(records):
        either = s.kind == actions.FIND_RECORD and s.what[0] in group
        for c in _contents(x, code, s):
            out.setdefault((group[s.what[0]], c.offer) if either else (n, c.offer, ""), set()).add(c)
    return [frozenset(g) for g in out.values()]


def _needs(x: _Loan, code: str, found: Sequence[Step]) -> tuple[list[frozenset[Content]], dict[Content, str]]:
    """One rule: the conditions left, and those whose turn has not come."""
    records, barred = [s for s in found if s.kind in RECORDS], {}
    needs = _alternatives(x, code, records)
    runs = any(rules.deadlines(r, x.view.rows) for r in _rules(x.d, code))
    for s in (s for s in found if s.kind not in RECORDS):
        if s.kind == actions.CONFIRM and records:
            continue  # only if the records do not settle it
        made = _contents(x, code, s)
        needs += [frozenset((c,)) for c in made]
        if s.kind == actions.PROOF and records:
            barred |= dict.fromkeys(made, PREREQUISITE)
        if s.kind == actions.CONFIRM and runs:
            barred |= dict.fromkeys(made, RUNNING)
        if s.kind in AHEAD:
            later = made[0]._replace(what="việc còn lại sau bước này", claim="")
            needs.append(frozenset((later,)))
            barred[later] = RIGHTS if s.kind == actions.ROUTE else PREREQUISITE
    return needs, barred


def _papers(x: _Loan, code: str, found: Sequence[Step]) -> list[Content]:
    """Papers that will still be due when the steps of today are done."""
    if not found or {s.kind for s in found} & {actions.PROOF, actions.CONFIRM, *AHEAD} - _maybe(found):
        return []
    seen = {(c.what, c.offer) for c in x.known.proven if c.kind == actions.PROOF}
    due = [c for c in x.d.checks if c.name == code and c.document and c.always]
    out = []
    for c in due:
        # Of every offer the rule speaks of, also of those whose records are still in doubt
        offers = {i.offer or "" for i in rules.instances(c.rule, x.view.rows)} or {""}
        if any((c.document, o) not in seen for o in offers):
            step = Step(actions.PROOF, (c.document,), (), (code,), "")
            out += [m._replace(offer="") for m in _contents(x, code, step)[:1]]
    return out


def _maybe(found: Sequence[Step]) -> frozenset[str]:
    """A comparison that comes after records is not due yet, so a paper may be."""
    return frozenset((actions.CONFIRM,)) if any(s.kind in RECORDS for s in found) else frozenset()


def _duties(x: _Loan, code: str, lists: Sequence[Sequence[Step]]) -> list[Duty]:
    needs, barred = [], {}
    for found in lists:
        more, shut = _needs(x, code, found)
        needs, barred = needs + more, barred | shut
    for c in _papers(x, code, [s for f in lists for s in f]):
        needs.append(frozenset((c,)))
        barred[c] = PREREQUISITE
    needs = [n for n in dict.fromkeys(needs) if not n & x.known.proven.keys()]
    barred |= {c: why for c, why in x.known.tried.items() if any(c in n for n in needs)}
    offers = {c.offer for n in needs for c in n} - {""} or {""}
    version = key(repr(_rules(x.d, code)))[:12]
    out = []
    for o in sorted(offers):
        mine = tuple(n for n in needs if {c.offer for c in n} & {o, ""})
        here = {c: why for c, why in barred.items() if any(c in n for n in mine)}
        out.append(Duty(Unit(x.case, code, o, version), mine, here))
    return [u for u in out if u.needs]


def duties(
    d: desk.Desk,
    case: str,
    rows: Sequence[Mapping],
    access: rights.Access,
    known: Known = Known(),  # noqa: B008 - immutable
    codes: Sequence[str] | None = None,
    law: str = "",
    view: actions.Look | None = None,
) -> list[Duty]:
    """The open duties of one loan, from this person's own view, with every condition left. `law`: the
    version of its text. `view`: these rows as this person sees them, when that is known already."""
    view = view or desk._look(d, rows, access)
    open_, shut = desk._split(d, access, codes or desk.names(d))
    source, version = (next((str(r[k]) for r in rows if r.get(k)), "") for k in ("source", "version"))
    x = _Loan(d, case, version, f"{law}/{source}", view, known)
    out = [
        u for c in open_ for u in _duties(x, c, desk._one(d, view, c, known.answers, known.held, known.scope))
    ]
    return out + [u for s in shut for u in _duties(x, s.rules[0], [[s]])]


# --- the requests, and their order ----------------------------------------------------------


def _cost(contents: Iterable[Content], costs_: Costs) -> Fraction:
    contents = list(contents)
    kind = min((c.kind for c in contents), key=actions.KINDS.index)
    moved = costs_.transfer if kind == actions.ROUTE else 0
    parts = costs_.open.get(kind, 1), costs_.content * len(contents), moved
    return sum((Fraction(str(p)) for p in parts), Fraction(0))


def requests(
    open_: Iterable[Duty],
    costs_: Costs = Costs(),  # noqa: B008 - immutable
    merge: bool = True,
    share: bool = True,
) -> list[Action]:
    """Every request that may be made now. `merge` and `share` off show what joining brings: each duty then
    makes its own request, or each loan puts its own question of policy."""
    open_ = list({u.unit: u for u in open_}.values())
    by: dict[tuple, dict[Content, list[Duty]]] = {}
    for u in open_:
        for c in u.ready:
            own = () if merge or (share and not c.case) else (u.unit.code, u.unit.offer)
            own += () if share or c.case else (u.unit.case,)
            by.setdefault((*c.request, *own), {}).setdefault(c, []).append(u)
    return [_action(name, found, costs_) for name, found in sorted(by.items())]


def _action(name: tuple, found: Mapping[Content, Sequence[Duty]], costs_: Costs) -> Action:
    contents = frozenset(found)
    served = {u.unit: u for us in found.values() for u in us}
    met = {n: sum(bool(need & contents) for need in u.needs) for n, u in served.items()}
    closes = tuple(sorted(n for n, u in served.items() if met[n] == len(u.needs)))
    gain = sum((Fraction(str(costs_.weights.get(n.code, 1))) for n in closes), Fraction(0))
    steps = [
        Step(c.kind, (c.what,), (c.offer,) if c.offer else (), (u.unit.code,), c.claim)
        for c, us in sorted(found.items(), key=lambda p: _plain(p[0]))
        for u in us
    ]
    step = actions.merged(steps)[0]
    return Action(
        name, contents, step, closes, tuple(sorted(served)), sum(met.values()), gain, _cost(contents, costs_)
    )


def _plain(c: Content) -> tuple[str, ...]:
    """Without the version: that is a digest of the whole source, and an order that follows it would change
    with a field the person may not see."""
    return c.case, c.kind, c.what, c.offer, c.claim


def _tie(a: Action) -> tuple:
    return actions.KINDS.index(a.step.kind), sorted(map(_plain, a.contents)), a.serves


def ranked(found: Iterable[Action]) -> list[Action]:
    """Most closed for its cost, then most cleared for its cost, then a fixed order of kinds and names."""
    return sorted(found, key=lambda a: (-a.score, -a.clears / a.cost, *_tie(a)))


def best(open_: Sequence[Duty], costs_: Costs) -> list[Action]:
    """The choice of this version."""
    return ranked(requests(open_, costs_))


def most_duties(found: Iterable[Action]) -> list[Action]:
    """For comparison: whatever serves most duties, at any cost."""
    return sorted(found, key=lambda a: (-len(a.serves), *_tie(a)))


def why(a: Action) -> str:
    """For the screen. An estimate, and said to be one."""
    if a.closes:
        what = f"có thể khép {len(a.closes)} nghĩa vụ"
    else:
        what = f"chưa khép được nghĩa vụ nào, làm rõ {a.clears} điều kiện"
    return f"Nếu được đáp ứng đủ: {what}, chi phí giả định {float(a.cost):g}."
