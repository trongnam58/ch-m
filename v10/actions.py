"""The next thing a person should do about a check that is not settled, and why.

v9.0 says what it can conclude. When it cannot, or when the conclusion hangs on a reading of the
law, the reason decides who can help:

ASK_POLICY   the readings differ: one question to whoever sets the policy, once for all cases
ROUTE        the evidence is withheld from this person: a role that may see it
SCOPE        a confirmed exception takes this loan out of the clause
FIND_RECORD  a step has no record: look it up at its source
CHECK_LINK, CHECK_TIME, CHECK_RECORD   a record is there but does not say for which offer, when, or what
CONFIRM      v9.0 concluded a violation: compare with the paper before acting on it
PROOF        the order is right, but the log cannot show what the law asks for: the document (lawcheck.py)
DECIDE       a reading of a confirmed rule matters here and nobody has accepted or refused it yet

A step is built from the person's own view and public rules alone. Hidden events cannot change it.
"""

from collections import Counter
from collections.abc import Container, Iterable, Mapping, Sequence
from typing import NamedTuple

from openlaw import layer, questions
from v90 import repair
from v90.base import rights
from v90.base.gate import CONCLUDED, SCORED
from v90.base.kg import READ, Knowledge
from v90.core.graph import ACT, CREATE, LIFE, catalog, identifier
from v90.core.sql import sql
from v90.gate import Gate
from v90.judge import CHAINS, judge, mend
from v90.logic.assumptions import NO, OFF, UNK, YES, activities
from v90.logic.invariants import Model

from . import absence, intake

(ASK_POLICY, ROUTE, SCOPE, FIND_RECORD, CHECK_LINK, CHECK_TIME, CHECK_RECORD, CONFIRM, PROOF, DECIDE) = (
    KINDS
) = (
    "ASK_POLICY",
    "ROUTE",
    "SCOPE",
    "FIND_RECORD",
    "CHECK_LINK",
    "CHECK_TIME",
    "CHECK_RECORD",
    "CONFIRM",
    "PROOF",
    "DECIDE",
)
RECORDS = frozenset((FIND_RECORD, CHECK_LINK, CHECK_TIME, CHECK_RECORD))
AUDITOR = rights.AUDITOR
FIELDS = {
    "R14": "OfferedAmount",
    "R17": "CreditScore",
    "R18": "NumberOfTerms",
    "R19": "Selected",
    "R20": "case:RequestedAmount",
    "R21": "MonthlyCost",
}


NOT_NUMBER = "Trường {} không phải là một số hợp lệ."
SEARCHED = "Đã tra nguồn mà không có bước luật đòi. Đối chiếu chứng từ trước khi kết luận."
VAGUE = "Các bản ghi có nhưng chưa đủ chắc."


class Step(NamedTuple):
    kind: str
    what: tuple[str, ...]  # an activity type, a question, a role or a document
    offers: tuple[str, ...] = ()  # those in doubt, as a hint; the look-up covers the whole case
    rules: tuple[str, ...] = ()
    why: str = ""
    parts: tuple[tuple[tuple[str, ...], tuple[str, ...], str], ...] = ()  # (rules, offers, why) once merged

    @property
    def key(self) -> tuple:
        """Opening one type of record in one case is one request, whatever is wrong with it."""
        return ("record" if self.kind in RECORDS else self.kind), self.what


class Look(NamedTuple):
    """What one person sees of one case, and what v9.0 makes of it."""

    rows: Sequence[Mapping]
    hidden: frozenset
    known: repair.Dependencies
    findings: Mapping
    levels: Mapping  # rule -> (level, statement, probability)
    notes: Mapping  # rule -> openlaw note on a conclusion


def look(
    rows: Sequence[Mapping],
    hidden: frozenset,
    known: repair.Dependencies,
    model: Model,
    gate: Gate,
    book: Mapping[str, questions.Question],
) -> Look:
    """`rows` is already the person's view."""
    found = judge(mend(rows, hidden, known), model)
    levels = {k: gate.level(found[k], bool(hidden)) for k in SCORED}
    said = {k: v for k, (level, v, _) in levels.items() if level == CONCLUDED}
    return Look(rows, hidden, known, found, levels, layer.qualify(book, rows, hidden, known, said))


def _named(offer: str | None) -> tuple[str, ...]:
    return () if offer is None else (offer,)


def _withheld(view: Look, code: str) -> frozenset:
    return view.hidden if code in CHAINS else view.hidden & activities(code)


def route(graph: Knowledge, needed: frozenset, name: str) -> Step:
    """To a role that may read everything the check needs, or else that role sends it back."""
    able = graph.holders(needed) if needed <= graph.policy.vocabulary else []  # a type no role was given
    return Step(ROUTE, (able[0] if able else AUDITOR,), (), (name,), "Phần cần xem nằm ngoài quyền của bạn.")


def _offers(view: Look) -> list[str]:
    return list(dict.fromkeys(o for r in view.rows if r[ACT].startswith("O_") and (o := repair.offer(r))))


def _faulty(view: Look, code: str) -> list[Step]:
    """Records of this rule that are there and cannot be used."""
    field = (catalog()[code].a, CREATE) if code in FIELDS else ()
    return faulty(view, activities(code), code, FIELDS.get(code), field)


def faulty(
    view: Look, reads: Iterable[str], code: str, field: str | None = None, where: Sequence[str] = ()
) -> list[Step]:
    """The same for any activities. `field` has to be filled in on the records of `where`."""
    reads, out = frozenset(reads), []
    if any(a.startswith("O_") for a in reads):
        reads = reads | {CREATE}  # every other record of an offer leans on its creation
    mine = [r for r in view.rows if r[ACT] in reads]
    seen = [identifier(r.get("EventID")) for r in view.rows]
    for r in mine:
        act, o = r[ACT], repair.offer(r)
        if act.startswith("O_") and o is None:
            out.append(Step(CHECK_LINK, (act,), (), (code,), "Bản ghi không cho biết thuộc offer nào."))
        elif act.startswith("O_") and act != CREATE and o not in seen and CREATE not in view.hidden:
            out.append(Step(FIND_RECORD, (CREATE,), _named(o), (code,), "Offer này không có bản ghi tạo."))
        if repair.when(r) is None:
            out.append(Step(CHECK_TIME, (act,), _named(o), (code,), "Bản ghi thiếu thời điểm."))
        broken = act[0] in "AO" and (identifier(r.get(LIFE)) or "").lower() != "complete"
        value = field and act in where and act[0] in "AO" and r.get(field) in (None, "")
        odd = field in intake.NUMBERS and act in where and not intake.empty(r.get(field))
        if odd and intake.number(r.get(field)) is None:
            out.append(Step(CHECK_RECORD, (act,), _named(o), (code,), NOT_NUMBER.format(field)))
        elif broken or value or seen.count(identifier(r.get("EventID"))) > 1:
            out.append(
                Step(
                    CHECK_RECORD,
                    (act,),
                    _named(o),
                    (code,),
                    "Bản ghi thiếu dữ liệu hoặc có hai bản trái nhau.",
                )
            )
    return out


def early(view: Look, acts: Iterable[str], name: str) -> list[Step]:
    """Events of an offer dated before that offer was made. One of the two times is wrong."""
    made: dict[str | None, object] = {}
    for r in view.rows:
        if r[ACT] == CREATE and (t := repair.when(r)) is not None:
            made[repair.offer(r)] = min(t, made.get(repair.offer(r), t))
    out = []
    for r in view.rows:
        o, t = repair.offer(r) if r[ACT].startswith("O_") else None, repair.when(r)
        if r[ACT] in acts and o in made and t is not None and t < made[o]:
            out.append(Step(CHECK_TIME, (r[ACT],), (o,), (name,), "Bản ghi có trước cả lúc tạo offer."))
    return out


def doubts(view: Look, acts: Iterable[str], name: str) -> list[Step]:
    """Records of these types whose offer or time is not known, or cannot be right."""
    acts, out = frozenset(acts), []
    for r in view.rows:
        if r[ACT] not in acts:
            continue
        o = repair.offer(r)
        if r[ACT].startswith("O_") and o is None:
            out.append(Step(CHECK_LINK, (r[ACT],), (), (name,), "Bản ghi không cho biết thuộc offer nào."))
        if repair.when(r) is None:
            out.append(Step(CHECK_TIME, (r[ACT],), _named(o), (name,), "Bản ghi thiếu thời điểm."))
    return out + early(view, acts, name)


def _absent(view: Look, code: str, acts: Iterable[str]) -> list[Step]:
    """Which of these have no record. For an offer, only that offer's record counts."""
    out = []
    for act in sorted(acts):
        for o in _offers(view) if act.startswith("O_") and act != CREATE else [None]:
            why = absence.explain(view.rows, (act,), o, view.known)
            if why is not None:
                step = Step(FIND_RECORD, (act,), _named(o), (code,), absence.SAY[why])
                out.append((why != absence.LOST, step))
    # A record that may be lost comes before a step that was perhaps never taken.
    return [s for _, s in sorted(out, key=lambda x: x[0])]


def looked(held: Container[str], act: str, offer: str | None = None) -> bool:
    """Has somebody looked for this record at its source? Said for one offer, it holds for that offer only."""
    return act in held or bool(offer) and f"{act}/{offer}" in held


def _left(view: Look, code: str, acts: Iterable[str], held: Container[str]) -> list[Step]:
    return [s for s in _absent(view, code, acts) if not looked(held, s.what[0], *s.offers)]


def searched(view: Look, code: str, held: Container[str]) -> str | None:
    """The plain verdict, once somebody has looked at the source for every record of this check that is
    missing and found none. Then nothing was lost, and what v9.0 could not rule out is ruled out. None
    while a record is in doubt, may still be found, or is withheld from this person."""
    if view.levels[code][0] == CONCLUDED or _withheld(view, code) or _faulty(view, code):
        return None
    acts = activities(code)
    if not _absent(view, code, acts) or _left(view, code, acts, held):
        return None
    return sql(list(view.rows), True)[code]


def _open(view: Look, code: str, graph: Knowledge, held: Container[str] = ()) -> list[Step]:
    if _withheld(view, code) and not view.findings[code].sight.satisfied:
        reads = graph.policy.vocabulary | READ if code in CHAINS else activities(code)
        return [route(graph, reads, code)]
    acts, needed = sorted(activities(code)), repair.NEED.get(code, frozenset())
    # With the needed step on record, the doubt is about the event that calls for it.
    if (said := searched(view, code, held)) in (YES, OFF):
        return []
    if said == NO:
        return [Step(CONFIRM, (code,), (), (code,), SEARCHED)]
    missing = [_left(view, code, a, held) for a in (needed, {*acts} - needed)]
    steps = _faulty(view, code) or missing[0] or missing[1]
    if steps:
        return steps
    return [Step(CHECK_RECORD, (a,), (), (code,), VAGUE) for a in acts]


def _concluded(view: Look, code: str, book: Mapping, answers: Mapping[str, str]) -> list[Step]:
    note, said = view.notes.get(code), view.levels[code][1]
    if note is not None and note.status == layer.DEPENDS:
        left = [q for q in note.questions if q not in answers]
        if left:
            return [Step(ASK_POLICY, (q,), (), (code,), book[q].ask) for q in left]
        # Every question has its answer: what counts is the verdict under exactly those answers.
        said = _under(view, code, book, answers)
    acts = activities(code)
    if said == NO:
        why = "Nhật ký cho thấy không đạt. Đối chiếu chứng từ trước khi kết luận."
        return doubts(view, acts, code) or [Step(CONFIRM, (code,), (), (code,), why)]
    if said == UNK:
        why = "Theo cách hiểu đã chốt, các bản ghi chưa đủ để kết luận."
        return _faulty(view, code) or [Step(CHECK_RECORD, (a,), (), (code,), why) for a in sorted(acts)]
    if said != YES:
        return []
    # Right only after a missing link or time was filled in: that is a guess to verify first.
    ids = Counter(identifier(r.get("EventID")) for r in view.rows if r[ACT] in acts | {CREATE})
    guessed = max(ids.values(), default=0) > 1 or sql(list(view.rows), True)[code] != YES
    return early(view, acts, code) or (_faulty(view, code) if guessed else [])


def _under(view: Look, code: str, book: Mapping, answers: Mapping[str, str]) -> str:
    other = tuple(q for q in questions.of(book, code) if answers.get(q, book[q].now) != book[q].now)
    logs, _ = repair.worlds(view.rows, view.known)
    said = {layer.verdicts(book, log, [code])[code][other] for log in logs}
    return next((v for v in (NO, UNK) if v in said), YES)


def steps(
    view: Look,
    code: str,
    graph: Knowledge,
    book: Mapping[str, questions.Question],
    answers: Mapping[str, str] | None = None,
    held: Container[str] = (),
) -> list[Step]:
    """What to do about one control of v9.0, the most useful first. [] when nothing is left to do.

    `answers`: question -> "có" or "không", settled before by whoever sets the policy
    `held`: activities whose missing record somebody has looked for at its source, see `looked`
    """
    if view.levels[code][0] != CONCLUDED:
        return _open(view, code, graph, held)
    return _concluded(view, code, book, answers or {})


def tied(view: Look, acts: Iterable[str], needed: Iterable[str], name: str) -> list[Step]:
    """Needed steps recorded at the very instant of the event they should come before or after."""
    others = [r for r in view.rows if r[ACT] in set(acts) - set(needed)]
    at = {(repair.offer(r), repair.when(r)) for r in others if repair.when(r) is not None}
    same = {r[ACT] for r in view.rows if r[ACT] in needed and (repair.offer(r), repair.when(r)) in at}
    why = "Hai việc ghi cùng một thời điểm, chưa biết việc nào trước."
    return [Step(CHECK_TIME, (a,), (), (name,), why) for a in sorted(same)]


def named(view: Look, code: str, found: list[Step]) -> list[Step]:
    """The measured choice only says "compare these records" when their times are odd. Say that."""
    if found and all(s.why == VAGUE for s in found):
        return (
            early(view, activities(code), code)
            or tied(view, activities(code), repair.NEED.get(code, ()), code)
            or found
        )
    return found


def _joined(same: Sequence[Step]) -> Step:
    """Independent of the order the rules came in."""
    parts = sorted({p for s in same for p in s.parts or [(s.rules, s.offers, s.why)]})
    whys = dict.fromkeys(why for *_, why in parts)
    said = {w: ", ".join(sorted({r for rs, _, why in parts if why == w for r in rs})) for w in whys}
    return min(same, key=lambda s: KINDS.index(s.kind))._replace(
        rules=tuple(sorted({r for s in same for r in s.rules})),
        offers=tuple(sorted({o for s in same for o in s.offers})),
        why=" ".join(f"[{said[w]}] {w}" for w in whys) if len(whys) > 1 else same[0].why,
        parts=tuple(parts),
    )


def merged(found: Iterable[Step]) -> list[Step]:
    """One request for all the rules it serves. It says for each rule what has to be seen: opening a
    paper once is not the same as finding everything in it."""
    same: dict[tuple, list[Step]] = {}
    for s in found:
        same.setdefault(s.key, []).append(s)
    out = {k: _joined(ss) for k, ss in same.items()}
    return sorted(out.values(), key=lambda s: (-len(s.rules), KINDS.index(s.kind), str(s.key)))
