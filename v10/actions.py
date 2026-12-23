"""The next thing a person should do about a check that is not settled, and why.

v9.0 says what it can conclude. When it cannot, or when the conclusion hangs on a reading of the
law, the reason decides who can help:

ASK_POLICY   the readings differ: one question to whoever sets the policy, once for all cases
ROUTE        the evidence is withheld from this person: a role that may see it
FIND_RECORD  a step has no record: look it up at its source
CHECK_LINK, CHECK_TIME, CHECK_RECORD   a record is there but does not say for which offer, when, or what
CONFIRM      v9.0 concluded a violation: compare with the paper before acting on it
PROOF        the order is right, but the log cannot show what the law asks for: the document

A step is built from the person's own view and public rules alone. Hidden events cannot change it.
"""

from collections.abc import Iterable, Mapping, Sequence
from typing import NamedTuple

from openlaw import layer, questions
from v90 import repair
from v90.base import rights
from v90.base.gate import CONCLUDED, SCORED
from v90.base.kg import READ, Knowledge
from v90.core.graph import ACT, CREATE, LIFE, catalog, identifier
from v90.gate import Gate
from v90.judge import CHAINS, judge, mend
from v90.logic.assumptions import NO, UNK, YES, activities
from v90.logic.invariants import Model

from . import absence

ASK_POLICY, ROUTE, FIND_RECORD, CHECK_LINK, CHECK_TIME, CHECK_RECORD, CONFIRM, PROOF = KINDS = (
    "ASK_POLICY",
    "ROUTE",
    "FIND_RECORD",
    "CHECK_LINK",
    "CHECK_TIME",
    "CHECK_RECORD",
    "CONFIRM",
    "PROOF",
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


class Step(NamedTuple):
    kind: str
    what: tuple[str, ...]  # an activity type, a question, a role or a document
    offers: tuple[str, ...] = ()  # those in doubt, as a hint; the look-up covers the whole case
    rules: tuple[str, ...] = ()
    why: str = ""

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


def _route(view: Look, code: str, graph: Knowledge) -> Step:
    # Everything the rule reads, not only what is missing here: else the next role sends it back.
    needed = graph.policy.vocabulary | READ if code in CHAINS else activities(code)
    able = graph.holders(needed) if needed <= graph.policy.vocabulary else []  # a type no role was given
    return Step(ROUTE, (able[0] if able else AUDITOR,), (), (code,), "Phần cần xem nằm ngoài quyền của bạn.")


def _offers(view: Look) -> list[str]:
    return list(dict.fromkeys(o for r in view.rows if r[ACT].startswith("O_") and (o := repair.offer(r))))


def _faulty(view: Look, code: str) -> list[Step]:
    """Records of this rule that are there and cannot be used."""
    reads, out, field = activities(code), [], FIELDS.get(code)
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
        value = field and act in (catalog()[code].a, CREATE) and act[0] in "AO" and r.get(field) in (None, "")
        if broken or value or seen.count(identifier(r.get("EventID"))) > 1:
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


def _open(view: Look, code: str, graph: Knowledge) -> list[Step]:
    if _withheld(view, code) and not view.findings[code].sight.satisfied:
        return [_route(view, code, graph)]
    acts, needed = sorted(activities(code)), repair.NEED.get(code, frozenset())
    # With the needed step on record, the doubt is about the event that calls for it.
    steps = _faulty(view, code) or _absent(view, code, needed) or _absent(view, code, set(acts) - needed)
    if steps:
        return steps
    return [Step(CHECK_RECORD, (a,), (), (code,), "Các bản ghi có nhưng chưa đủ chắc.") for a in acts]


def _concluded(view: Look, code: str, book: Mapping, answers: Mapping[str, str]) -> list[Step]:
    note, said = view.notes.get(code), view.levels[code][1]
    if note is not None and note.status == layer.DEPENDS:
        left = [q for q in note.questions if q not in answers]
        if left:
            return [Step(ASK_POLICY, (q,), (), (code,), book[q].ask) for q in left]
        # Every question has its answer: what counts is the verdict under exactly those answers.
        said = _under(view, code, book, answers)
    if said == NO:
        return [
            Step(
                CONFIRM,
                (code,),
                (),
                (code,),
                "Nhật ký cho thấy không đạt. Đối chiếu chứng từ trước khi kết luận.",
            )
        ]
    if said == UNK:
        why = "Theo cách hiểu đã chốt, các bản ghi chưa đủ để kết luận."
        return _faulty(view, code) or [
            Step(CHECK_RECORD, (a,), (), (code,), why) for a in sorted(activities(code))
        ]
    return []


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
    proofs: Mapping[str, str] | None = None,
    held: Iterable[str] = (),
) -> list[Step]:
    """What to do about one rule, the most useful first. [] when nothing is left to do.

    `answers`  question -> "có" or "không", settled before by whoever sets the policy
    `proofs`   rule -> the document that shows what the log cannot
    `held`     rules whose document is already in the file
    """
    if view.levels[code][0] != CONCLUDED:
        return _open(view, code, graph)
    out = _concluded(view, code, book, answers or {})
    if not out and view.levels[code][1] == YES and code in (proofs or {}) and code not in held:
        why = "Thứ tự đã đúng. Nhật ký không cho thấy nội dung."
        return [Step(PROOF, (proofs[code],), (), (code,), why)]
    return out


def merged(found: Iterable[Step]) -> list[Step]:
    """One request for all the rules it serves."""
    out: dict[tuple, Step] = {}
    for s in found:
        kept = out.setdefault(s.key, s)
        out[s.key] = kept._replace(
            rules=tuple(sorted({*kept.rules, *s.rules})), offers=tuple(sorted({*kept.offers, *s.offers}))
        )
    return sorted(out.values(), key=lambda s: (-len(s.rules), KINDS.index(s.kind), str(s.key)))
