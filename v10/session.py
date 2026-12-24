"""Ask, get a reply, check again, choose again, until there is a reason to stop.

Every turn starts from nothing but the records, the rights as they are now, and what was learned. So a
right taken back in the middle, an answer withdrawn or a record that changed takes its results with it.
A reply is evidence and not a verdict: records are judged by the same check as before, and a paper settles
only what it was seen to show.

Nothing is asked twice while nothing has changed, and every request costs something, so a session ends.
"""

import json
from collections.abc import Callable, Iterable, Mapping, Sequence
from fractions import Fraction
from pathlib import Path
from typing import NamedTuple

from v90 import repair
from v90.base import rights
from v90.core.graph import ACT, CASE, key
from v90.logic.assumptions import NO, UNK, YES

from . import actions, choose, desk, explain, intake, scope
from .actions import CONFIRM, FIND_RECORD, PROOF, RECORDS
from .choose import Action, Content, Costs, Duty, Known
from .store import Answers

# What came back
ANSWERED, REFUSED, SILENT, WRONG, LATE = (
    "đã trả lời",
    "bị từ chối",
    "không có phản hồi",
    "sai hồ sơ, loại bản ghi hoặc offer",
    "bỏ qua vì quyền đã bị thu hồi",
)
# Why it ended
DONE, BUDGET, WAITS, NO_VALID, NO_PROGRESS, REVOKED = (
    "hoàn tất",
    "hết ngân sách",
    "chờ người có thẩm quyền",
    "không còn hành động hợp lệ",
    "không có tiến triển",
    "không còn quyền trên hồ sơ nào",
)
SCOPES = {"trong": scope.CLEAR, "ngoài": scope.APPLIES}


class Reply(NamedTuple):
    status: str = ANSWERED
    rows: Sequence[Mapping] = ()  # records from their source
    proven: Mapping[Content, str] = {}  # what a paper was seen to show: YES, or NO for a breach it confirms
    answer: str = ""  # of policy ("có", "không") or on the scope ("trong", "ngoài"); "" while waiting
    by: str = ""  # who answered


class Loan(NamedTuple):
    first: Sequence[Mapping]  # as opened: rights rest on these, so no reply can widen them
    rows: Sequence[Mapping]
    known: Known = Known()


class Turn(NamedTuple):
    """For the record of a session. Kept to what the person's own screen may say."""

    request: tuple[str, ...]
    asked: str
    cost: float
    closes: int  # the estimate
    score: float
    considered: tuple[tuple[str, float], ...]  # the others that were valid, with their scores
    inputs: tuple[tuple[str, str], ...]  # (case, check) of the open duties the choice was made on
    result: str
    open: int  # duties left before this turn


class Result(NamedTuple):
    stop: str
    turns: tuple[Turn, ...]
    spent: float
    open: tuple[Duty, ...]
    loans: Mapping[str, Loan]
    lost: tuple[str, ...]  # loans the person may not work on, or no longer


class Setting(NamedTuple):
    desk: Callable[[], desk.Desk]  # read again every turn
    answers: Answers
    person: str
    purpose: str
    ask: Callable[[Action], Reply]
    budget: float
    costs: Costs = Costs()
    # From the open duties to the valid requests, the first one next. Others are for comparison only.
    pick: Callable[[Sequence[Duty], Costs], list[Action]] = choose.best
    codes: Sequence[str] | None = None
    limit: int | None = None  # of requests


def allowed(s: Setting, d: desk.Desk, loans: Mapping[str, Loan]) -> dict[str, rights.Access]:
    found = {c: rights.decide(d.policy, s.person, s.purpose, x.first) for c, x in loans.items()}
    return {c: a for c, a in found.items() if a is not None and not intake.refusal(loans[c].rows)}


def duties(
    s: Setting, d: desk.Desk, loans: Mapping[str, Loan], may: Mapping[str, rights.Access], cache: dict
) -> list[Duty]:
    said, out = s.answers.current(), []
    same = key(
        [rights.version(d.policy), repr(d.grants), repr(d.checks), repr(d.exceptions), repr(d.choices)]
    )
    for case, access in may.items():
        x = loans[case]
        known = x.known._replace(answers=said)
        old = cache.get(case)
        looked = old is not None and old[0] is x.rows and old[1] == (same, access)
        if not looked or old[2] != known:
            view = old[3] if looked else desk._look(d, x.rows, access)
            found = choose.duties(d, case, x.rows, access, known, s.codes, s.answers.law, view)
            cache[case] = old = x.rows, (same, access), known, view, found
        out += old[4]
    return out


def stop(open_: Sequence[Duty], valid: Sequence[Action], may: Mapping) -> str:
    if not may:
        return REVOKED
    if not open_:
        return DONE
    if valid:
        return BUDGET
    why = {w for u in open_ for w in u.barred.values()}
    waits = choose.WAITING in why or choose.RIGHTS in why
    return WAITS if waits else NO_PROGRESS if why - {choose.PREREQUISITE, choose.RUNNING} else NO_VALID


def run(s: Setting, cases: Mapping[str, Sequence[Mapping]], names: Sequence[str]) -> Result:
    loans = {c: Loan(rows, rows) for c in names for rows in [intake.alone(c, cases)]}
    turns, spent, cache = [], Fraction(0), {}
    budget = Fraction(str(s.budget))
    while True:
        d = s.desk()
        may = allowed(s, d, loans)
        open_ = duties(s, d, loans, may, cache)
        valid = s.pick(open_, s.costs)
        out = s.limit is not None and len(turns) >= s.limit
        within = [] if out else [a for a in valid if spent + a.cost <= budget]
        if not within:
            lost = tuple(c for c in loans if c not in may)
            return Result(stop(open_, valid, may), tuple(turns), float(spent), tuple(open_), loans, lost)
        best = within[0]
        granted = d.grants
        reply = s.ask(best)
        spent += best.cost
        # Rights are read again before anything that came back is looked at.
        d = s.desk()
        now = allowed(s, d, loans)
        same = d.grants == granted
        kept = {u.case for u in best.serves if same and now.get(u.case) == may[u.case]}
        # What policy says is about no loan. Anything else is for the loan it was asked for.
        if not kept or (
            best.step.kind not in choose.SHARED and len(kept) < len({u.case for u in best.serves})
        ):
            reply = Reply(LATE)
        loans, result = _applied(s, d, loans, best, reply, now)
        turns.append(_turn(best, within, open_, result))


def _turn(best: Action, within: Sequence[Action], open_: Sequence[Duty], result: str) -> Turn:
    others = tuple((a.step.kind, float(a.score)) for a in within[1:])
    asked = desk.say(best.step)
    inputs = tuple(sorted({(u.unit.case, u.unit.code) for u in open_}))
    numbers = float(best.cost), len(best.closes), float(best.score)
    return Turn(best.request, asked, *numbers, others, inputs, result, len(open_))


def save(path: Path, s: Setting, r: Result) -> None:
    """The session as evidence, in a new file. It holds what the person was shown and no offer number and no
    digest: a digest that follows a masked value would tell when two masked values differ."""
    held = {
        "person": s.person,
        "purpose": s.purpose,
        "budget": None if s.budget == float("inf") else s.budget,
        "costs": {**s.costs._asdict(), "open": dict(s.costs.open), "weights": dict(s.costs.weights)},
        "turns": [t._asdict() | {"request": t.request[:3]} for t in r.turns],
        "spent": r.spent,
        "stop": r.stop,
        "open": sorted({(u.unit.case, u.unit.code, *sorted(set(u.barred.values()))) for u in r.open}),
        "lost": r.lost,
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8", newline="\n") as f:
        json.dump(held, f, ensure_ascii=False, indent=1)


def nobody(a: Action) -> Reply:
    return Reply(SILENT)


# --- what a reply changes -------------------------------------------------------------------


def _marked(loans: Mapping[str, Loan], a: Action, why: str, only: Iterable[Content] = ()) -> dict[str, Loan]:
    """These requests are not made again while what they rest on stays the same."""
    tried = dict.fromkeys(set(only) or a.contents, why)
    about = {u.case for u in a.serves}
    return {
        c: x._replace(known=x.known._replace(tried={**x.known.tried, **tried})) if c in about else x
        for c, x in loans.items()
    }


def _applied(
    s: Setting,
    d: desk.Desk,
    loans: Mapping[str, Loan],
    a: Action,
    reply: Reply,
    may: Mapping[str, rights.Access],
) -> tuple[dict[str, Loan], str]:
    kind = a.step.kind
    if reply.status == LATE:
        return dict(loans), LATE
    if kind in choose.SHARED or kind in choose.AHEAD:
        return _decided(s, loans, a, reply)
    if reply.status != ANSWERED:
        return _marked(loans, a, choose.TRIED), reply.status
    if kind in RECORDS:
        return _records(loans, a, reply, may)
    # A paper settles what it was asked for and was seen to show, and nothing else it may have been read for.
    seen = {
        c: v
        for c, v in reply.proven.items()
        if c in a.contents and v in ((YES, NO) if c.kind == CONFIRM else (YES,))
    }
    out = (
        _marked(loans, a, choose.TRIED, a.contents - seen.keys())
        if len(seen) < len(a.contents)
        else dict(loans)
    )
    for c, shown in seen.items():
        x = out[c.case]
        out[c.case] = x._replace(known=x.known._replace(proven={**x.known.proven, c: shown}))
    return out, f"thấy {len(seen)}/{len(a.contents)} nội dung"


def _decided(s: Setting, loans: Mapping[str, Loan], a: Action, reply: Reply) -> tuple[dict[str, Loan], str]:
    """What only somebody with the authority can settle. Without their answer it waits."""
    kind, what = a.step.kind, a.step.what[0]
    if kind == actions.ASK_POLICY:
        s.answers.raise_once([what])
    said = reply.status == ANSWERED and reply.answer and reply.by.strip()
    if said and kind == actions.ASK_POLICY:
        s.answers.settle(what, reply.answer, reply.by)
        return dict(loans), ANSWERED
    if said and kind == actions.SCOPE and reply.answer in SCOPES:
        case = a.serves[0].case
        x = loans[case]
        known = x.known._replace(scope={**x.known.scope, what: SCOPES[reply.answer]})
        return {**loans, case: x._replace(known=known)}, ANSWERED
    status = choose.TRIED if reply.status == REFUSED else choose.WAITING
    return _marked(loans, a, status), reply.status if reply.status != ANSWERED else choose.WAITING


def _fits(a: Action, x: Loan, rows: Sequence[Mapping]) -> bool:
    """Records of this loan and of its source, of the kind asked for, and of the offers asked for, where any
    was named."""
    act, asked = a.step.what[0], {c.offer for c in a.contents}
    own = {r[CASE] for r in x.first}  # as the records name it: on dev the loans are listed under a digest
    stamps = {(r.get("source"), r.get("version")) for r in x.first}
    if any((r.get("source"), r.get("version")) not in stamps for r in rows):
        return False
    if any(r.get(CASE) not in own or r.get(ACT) != act or repair.when(r) is None for r in rows):
        return False
    if not act.startswith("O_"):
        return True
    got = {repair.offer(r) for r in rows}
    return None not in got and ("" in asked or got <= asked)


def _records(
    loans: Mapping[str, Loan], a: Action, reply: Reply, may: Mapping[str, rights.Access]
) -> tuple[dict[str, Loan], str]:
    case, act = a.serves[0].case, a.step.what[0]
    x, out = loans[case], _marked(loans, a, choose.TRIED)
    if not reply.rows:
        # Looked up at its source and not there. The check decides what that is worth.
        known = out[case].known
        looked = {f"{act}/{c.offer}" if c.offer else act for c in a.contents}
        return {**out, case: x._replace(known=known._replace(held=known.held | looked))}, "không có bản ghi"
    types = may[case].activities
    if not _fits(a, x, reply.rows) or not (types is None or act in types):
        return out, WRONG
    got = {repair.offer(r) for r in reply.rows}
    names = {r.get("EventID") for r in reply.rows}
    checks = any(c.kind != FIND_RECORD for c in a.contents)

    def stays(r: Mapping) -> bool:
        if r[ACT] != act:
            return True
        if not checks:
            return r.get("EventID") not in names
        # The source replaces what was in doubt. Another offer's sound record is not touched.
        return act.startswith("O_") and repair.offer(r) not in {*got, None}

    # Only what the check reads is taken over, so a reply cannot bring in a column of its own.
    columns = {k for r in x.first for k in r}
    fresh = [{k: v for k, v in r.items() if k in columns} for r in reply.rows]
    rows = [*(r for r in x.rows if stays(r)), *fresh]
    return {**out, case: out[case]._replace(rows=rows)}, f"nhận {len(fresh)} bản ghi"


# --- where it ended -------------------------------------------------------------------------


def verdicts(s: Setting, r: Result) -> dict[tuple[str, str], str]:
    """(case, check) -> YES, NO, OFF, or UNK while anything about it is open."""
    d, out = s.desk(), {}
    said = s.answers.current()
    waits = {(u.unit.case, u.unit.code) for u in r.open}
    for case, access in allowed(s, d, r.loans).items():
        x = r.loans[case]
        codes = list(s.codes or desk.names(d))
        for t in explain.trace(d, x.rows, access, codes, said, sorted(x.known.held), x.known.scope):
            if (case, t.code) in waits or t.applies == explain.OPEN:
                out[case, t.code] = UNK
            else:
                out[case, t.code] = _settled(t, x.known)
    return out


def _settled(t: explain.Record, known: Known) -> str:
    if t.order != NO:
        return t.order
    # The last word for each offer: an earlier one rested on records that have changed since.
    paper = {c.offer: v for c, v in known.proven.items() if c.kind == CONFIRM and c.what == t.code}
    return YES if paper and NO not in paper.values() else NO


def papers(r: Result) -> int:
    return sum(c.kind == PROOF for x in r.loans.values() for c in x.known.proven)
