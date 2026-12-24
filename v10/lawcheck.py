"""Rules a person confirmed judge the case, under every reading that person left open.

A confirmed rule stands for its clause. Where a control of v9.0 checks the same order, the rule
takes over once v9.0 has concluded; where none does, it is a check v9.0 never had.

Its readings: one a person refused is gone. One a person accepted may be taken, so a case on which
it matters goes to whoever sets the policy. One nobody decided on changes nothing yet: the work goes
on under the rule as it was confirmed, and a case on which the reading matters says that the form is
not finished. Without a reading that matters, none is asked about. A question written by hand
on a step of the rule is always one of its readings, also when the model did not list it: an answer to
it counts whatever the form says, and a clash between the two is named.

A right order never ends the work by itself: the document that shows the claims the log cannot is
still asked for. Such a check has no measured error rate, unlike the conclusions of v9.0, so a
missing step is looked up before anything is held against the case.
"""

from collections.abc import Container, Iterable, Mapping, Sequence
from itertools import combinations
from typing import NamedTuple

from openlaw import layer, questions
from openlaw.questions import Question
from v90 import repair
from v90.base.kg import Knowledge
from v90.core.graph import ACT, CREATE
from v90.logic.assumptions import NO, OFF, UNK, YES

from . import absence, actions, assume, rules
from .actions import Look, Step

DOCUMENT = "chứng từ của bước này"


class Check(NamedTuple):
    rule: rules.Rule
    clause: str
    control: str | None  # of v9.0, that puts the same two events in the same order
    readings: Mapping[str, assume.Variant]  # candidate id -> a reading nobody refused
    document: str  # what shows the claims the log may not; "" when every activity shows them all
    claims: tuple[str, ...] = ()  # those claims
    pending: frozenset[str] = frozenset()  # readings nobody has decided on
    unsure: frozenset[str] = frozenset()  # activities that may not be the step at all
    refused: frozenset[str] = frozenset()  # readings the form refuses and a handwritten question puts
    partial: Mapping[str, Sequence[str]] = {}  # activity -> claims, one of which it leaves unproven
    always: bool = True  # the document is due whichever activity the order rests on
    shared: bool = False  # another confirmed rule for this control needs another document

    @property
    def name(self) -> str:
        return self.control or self.rule.id

    @property
    def activities(self) -> frozenset[str]:
        found = {a for r in (self.rule, *(v.rule for v in self.readings.values())) for a in r.activities}
        return frozenset(found | ({CREATE} if any(map(rules.is_offer, found)) else set()))


def can_ask(control: str) -> bool:
    """Is every handwritten question on this control one that `with_questions` can put?"""
    book = questions.load()
    return all(book[q].change["kind"] == "treat_as" for q in questions.of(book, control))


def with_questions(check: Check, refused: Container[str]) -> Check:
    """Adds the reading of each handwritten question the check does not have yet. `refused`: the
    activities whose own reading the form refuses."""
    book = questions.load()
    for q in questions.of(book, check.control or ""):
        act, like = book[q].change["activity"], book[q].change["as"]
        if any(v.axis == assume.CHANNEL and v.choice == act for v in check.readings.values()):
            continue
        name = f"{check.rule.id}.{q}"
        # A rule that never named the activity is widened, and the reading narrows it again.
        wide = tuple((*g, act) if like in g and act not in g else g for g in check.rule.needed)
        rule = check.rule._replace(needed=wide)
        narrow = rule._replace(needed=tuple(tuple(a for a in g if a != act) for g in wide))
        kept = {
            n: v if v.axis == assume.CHANNEL else v._replace(rule=v.rule._replace(needed=wide))
            for n, v in check.readings.items()
        }
        if wide != check.rule.needed:  # nobody has said what this activity shows
            check = check._replace(
                unsure=check.unsure | {act},
                document=check.document or DOCUMENT,
                always=check.always and bool(check.document),
            )
        more = {name: assume.Variant(assume.CHANNEL, act, narrow, [])}
        no = check.refused | ({name} if act in refused else set())
        check = check._replace(rule=rule, readings={**kept, **more}, refused=no)
    return check


def by_hand(check: Check) -> dict[str, str]:
    """reading -> the handwritten question on the same point. "có" there means the reading is not taken."""
    return {
        name: q
        for name, v in check.readings.items()
        for q in questions.of(questions.load(), check.control or "")
        if v.axis == assume.CHANNEL
        and (c := questions.load()[q].change)["kind"] == "treat_as"
        and c["activity"] == v.choice
    }


def _taken(check: Check, answers: Mapping[str, str]) -> dict[str, str]:
    """reading -> "có" when policy takes it, "không" when it does not. The rest stays open."""
    same = by_hand(check)
    own = {n: a for n, a in answers.items() if n in check.readings.keys() - check.pending - same.keys()}
    said = {n: "không" if answers[q] == "có" else "có" for n, q in same.items() if q in answers}
    return dict.fromkeys(check.refused, "không") | own | said


def book(checks: Iterable[Check]) -> dict[str, Question]:
    """One question for each accepted reading. It lapses when the rule or the reading changes, or when
    the reading is no longer accepted."""
    return {
        name: Question(
            (c.rule.id,),
            f"{c.clause}: {v.text}. Ngân hàng có theo cách hiểu này không?",
            "không",
            c.document,
            frozenset(v.rule.activities),
            {"axis": v.axis, "choice": v.choice, "rule": repr(c.rule), "reading": repr(v.rule)},
        )
        for c in checks
        for name, v in c.readings.items()
        if name not in c.pending | by_hand(c).keys()
    }


def _read(rule: rules.Rule, chosen: Sequence[assume.Variant]) -> rules.Rule:
    """The rule under several readings at once. Each changes one field; two channels may both be left out."""
    out = rule
    for v in chosen:
        if v.axis == assume.CHANNEL:
            out = out._replace(needed=tuple(tuple(a for a in g if a != v.choice) for g in out.needed))
        else:
            changed = {f: x for f, x in v.rule._asdict().items() if x != getattr(rule, f)}
            out = out._replace(**changed)
    return out


def _judge(rule: rules.Rule, log: Sequence[Mapping]) -> str:
    """As v9.0 does it: a restored event never fulfils the duty it is needed for."""
    if not all(rule.needed):
        return UNK  # every activity for this step was ruled out, so the log cannot show it
    need = {a for g in rule.needed for a in g}
    kept = [
        r
        for r in log
        if not (w := r.get(repair.WITNESS)) or (r[ACT] not in need and w.split("/")[0] not in need)
    ]
    got = rules.verdict(rule, kept)
    lost_trigger = got == OFF and len(kept) < len(log) and rules.verdict(rule, log) != OFF
    return UNK if lost_trigger else got


def _tables(view: Look, check: Check, answers: Mapping[str, str]) -> list[dict[tuple, str]]:
    """For each possible log: set of open readings taken -> verdict."""
    fixed = [v for n, v in check.readings.items() if answers.get(n) == "có"]
    free = [n for n in check.readings if n not in answers]
    taken = [t for k in range(len(free) + 1) for t in combinations(free, k)]
    made = {t: _read(check.rule, [*fixed, *(check.readings[n] for n in t)]) for t in taken}
    # No reading rules out every activity of a step, unless the answers given say so.
    made = {t: r for t, r in made.items() if not t or all(r.needed)}
    logs, _ = repair.worlds(view.rows, view.known)
    return [{t: _judge(r, log) for t, r in made.items()} for log in logs]


def _looked_up(view: Look, check: Check, held: Iterable[str]) -> list[Step]:
    """The records of the steps that are missing, of the offers they are missing for."""
    found: dict[tuple, Step] = {}
    for i in rules.instances(check.rule, view.rows):
        for act in i.missing if i.verdict == NO else ():
            offer = i.offer if rules.is_offer(act) else None
            why = (
                None
                if actions.looked(held, act, offer)
                else absence.explain(view.rows, (act,), offer, view.known)
            )
            if why is not None:
                offers = (offer,) if offer else ()
                step = Step(actions.FIND_RECORD, (act,), offers, (check.name,), absence.SAY[why])
                found.setdefault((act, offers), step)
    return list(found.values())


def _first(view: Look, check: Check) -> list[Step]:
    """Only the first trigger counts, and several may have been it."""
    may = [] if check.rule.every else rules.first(check.rule, view.rows)
    if len(may) < 2:
        return []
    why = "Chưa biết việc nào xảy ra trước, mà chỉ việc đầu tiên quyết định kết quả."
    offers = tuple(sorted({o for r in may if (o := repair.offer(r))}))
    return [Step(actions.CHECK_TIME, (a,), offers, (check.name,), why) for a in sorted({r[ACT] for r in may})]


def _tied(view: Look, check: Check) -> list[Step]:
    return actions.tied(view, check.activities, {a for g in check.rule.needed for a in g}, check.name)


def _flawed(view: Look, check: Check) -> list[Step]:
    """Records of this rule with something wrong. Those of the offers it is about come first."""
    name, field = check.name, check.rule.field
    about = {repair.offer(r) for r in view.rows if r[ACT] in check.rule.trigger}
    where = (CREATE,) if field else ()
    found = actions.faulty(view, check.activities, name, field or None, where)
    found += actions.early(view, check.activities, name)
    return sorted(found, key=lambda s: bool(s.offers) and not about & set(s.offers))


def _unclear(view: Look, check: Check) -> list[Step]:
    """Why the rule cannot say, as records to check."""
    if days := rules.deadlines(check.rule, view.rows):
        why = f"Nhật ký dừng trước khi hết hạn {', '.join(days)}, nên chưa kết luận được. Xem lại sau hạn, hoặc đối chiếu chứng từ."
        return [Step(actions.CONFIRM, (check.name,), (), (check.name,), why + _if(check))]
    name, field, present = check.name, check.rule.field, {r[ACT] for r in view.rows}
    found = _flawed(view, check)
    if not found and field:
        found = [Step(actions.CHECK_RECORD, (CREATE,), (), (name,), f"Trường {field} trống hoặc bằng 0.")]
    rest = [
        Step(actions.CHECK_RECORD, (a,), (), (name,), actions.VAGUE)
        for a in sorted(check.activities & present)
    ]
    return found or _first(view, check) or _tied(view, check) or rest


def verdict(view: Look, check: Check, answers: Mapping[str, str]) -> tuple[str, tuple[str, ...]]:
    """(what the confirmed rule says, the open readings it depends on)"""
    tables = _tables(view, check, answers)
    said = tables[0][()]
    note = layer.compare(said, tables)
    found = {v for t in tables for v in t.values()}
    if note.status == layer.DEPENDS:
        return UNK, note.questions
    return next((v for v in (UNK, NO, YES) if v in found), OFF), ()


def _without(check: Check, out: Container[str]) -> Check:
    """The check without these activities as evidence of the steps it needs, under every reading."""

    def less(rule: rules.Rule) -> rules.Rule:
        return rule._replace(needed=tuple(tuple(a for a in g if a not in out) for g in rule.needed))

    left = {n: v._replace(rule=less(v.rule)) for n, v in check.readings.items()}
    return check._replace(rule=less(check.rule), readings=left)


def _rests_on(view: Look, check: Check, taken: Mapping[str, str]) -> list[str] | None:
    """The activities this right order rests on that do not show, or may not show, every claim. None
    when others show it all, for each offer. The rule engine decides which record serves which offer."""
    there = (check.unsure | check.partial.keys()) & {r[ACT] for r in view.rows}
    calls = there & set(check.rule.trigger)
    open_ = {v.choice for n, v in check.readings.items() if v.axis == assume.CHANNEL and n not in taken}
    # What policy has not settled yet is no evidence either.
    if verdict(view, _without(check, check.unsure | check.partial.keys() | open_), taken)[0] == YES:
        return sorted(calls) or None
    now = _read(check.rule, [v for n, v in check.readings.items() if taken.get(n) == "có"])
    weak = there & {a for g in now.needed for a in g}

    def right(kept: Container[str]) -> list[bool]:
        some = _without(check._replace(rule=now, readings={}), weak - {*kept}).rule
        return [i.verdict == YES for i in rules.instances(some, view.rows)]

    bare = right(())
    used = {a for a in weak if any(x and not y for x, y in zip(right((a,)), bare, strict=True))}
    return sorted(calls | (used or weak))


def steps(
    view: Look,
    check: Check,
    graph: Knowledge,
    asked: Mapping[str, Question],
    answers: Mapping[str, str],
    held: Iterable[str],
) -> list[Step]:
    """What to do about one confirmed rule, the most useful first. [] when nothing is left to do.

    `held`: checks or rules whose document somebody has seen, and activities whose missing record
    somebody has looked for. One is not the other: finding the record does not show what the document says.
    """
    present = {r[ACT] for r in view.rows}
    if not set(check.rule.trigger) & (present | view.hidden):
        return []  # nothing on record calls for this rule
    if check.activities & view.hidden:
        return [actions.route(graph, check.activities, check.name)]
    taken = _taken(check, answers)
    return _settled(view, _decided_on(check), asked, taken, held) + _undecided(view, check, taken)


def _decided_on(check: Check) -> Check:
    left = check.pending - by_hand(check).keys()
    return check._replace(readings={n: v for n, v in check.readings.items() if n not in left})


def _undecided(view: Look, check: Check, taken: Mapping[str, str]) -> list[Step]:
    """Readings that matter here and that the form leaves blank."""
    blank = check.pending - by_hand(check).keys()
    waits = set(verdict(view, check, taken)[1]) & blank if blank else ()
    return [
        Step(actions.DECIDE, (q,), (), (check.name,), f"{check.readings[q].text}?") for q in sorted(waits)
    ]


def undecided(view: Look, check: Check, answers: Mapping[str, str]) -> list[Step]:
    """The same where v9.0 is not sure: only if such a reading would make the order right."""
    return _undecided(view, check, _taken(check, answers)) if _helps(view, check, answers) else []


def settles(view: Look, check: Check, answers: Mapping[str, str]) -> bool:
    """v9.0 is not sure. Is it a reading a person accepted, and not a record, that makes the order right?"""
    return _helps(view, _decided_on(check), answers)


def _helps(view: Look, check: Check, answers: Mapping[str, str]) -> bool:
    if check.activities & view.hidden or not {r[ACT] for r in view.rows} & set(check.rule.trigger):
        return False
    alone, some = (check._replace(readings={}), _tables(view, check, _taken(check, answers)))
    helps = any(all(t[k] == YES for t in some) for k in some[0])
    return helps and verdict(view, alone, {})[0] != YES


def _settled(
    view: Look, check: Check, asked: Mapping[str, Question], taken: Mapping[str, str], held: Iterable[str]
) -> list[Step]:
    """The steps under the rule and the readings a person decided on."""
    name = (check.name,)
    said, open_ = verdict(view, check, taken)
    if open_:
        return [_ask(q, check, asked) for q in open_]
    if said == UNK:
        return _unclear(view, check)
    if said == NO:
        # v9.0 has already weighed what may be lost, with a measured error rate.
        find = _tied(view, check) or ([] if check.control else _looked_up(view, check, held))
        why = "Nhật ký không cho thấy bước luật đòi. Đối chiếu chứng từ trước khi kết luận."
        if check.rule.ban:
            why = "Nhật ký cho thấy việc luật cấm có thể đã xảy ra quá sớm. Đối chiếu chứng từ trước khi kết luận."
        return [*find, Step(actions.CONFIRM, name, (), name, why + _clash(view, check, taken) + _if(check))]
    return [*_guessed(view, check, taken), *_proof(view, check, taken, held)] if said == YES else []


def _guessed(view: Look, check: Check, taken: Mapping[str, str]) -> list[Step]:
    """Right only after a missing link or time was filled in: that is a guess to verify first, and
    seeing the document does not verify it."""
    taken_so = [v for n, v in check.readings.items() if taken.get(n) == "có"]
    raw = rules.verdict(_read(check.rule, taken_so), view.rows)
    return [] if raw == YES else _unclear(view, check) if raw == UNK else _flawed(view, check)


def _proof(view: Look, check: Check, taken: Mapping[str, str], held: Iterable[str]) -> list[Step]:
    seen = check.rule.id in held or (check.name in held and not check.shared)
    if seen or not check.document:
        return []
    used = _rests_on(view, check, taken)
    if used is None and not check.always:
        return []
    why = _wanted(check, used or [])
    # Two documents for one control are closed one by one.
    more = f" Xem xong thì ghi --have {check.rule.id}." if check.shared else ""
    return [Step(actions.PROOF, (check.document,), (), (check.name,), why + more)]


def _clash(view: Look, check: Check, taken: Mapping[str, str]) -> str:
    """The step rests on an answer of policy that goes against the form."""
    against = [n for n in check.refused if taken.get(n) == "có"]
    if not against or verdict(view, check, {**taken, **dict.fromkeys(against, "không")})[0] == NO:
        return ""
    asked = ", ".join(by_hand(check)[n] for n in sorted(against))
    return f" Câu trả lời {asked} trái với phiếu duyệt đã từ chối cách hiểu này, cần thống nhất lại."


def _ask(q: str, check: Check, asked: Mapping[str, Question]) -> Step:
    if same := by_hand(check).get(q):
        return Step(actions.ASK_POLICY, (same,), (), (check.name,), questions.load()[same].ask)
    return Step(actions.ASK_POLICY, (q,), (), (check.name,), asked[q].ask)


def _if(check: Check) -> str:
    return f' Khoản này chỉ áp dụng: "{check.rule.condition}".' if check.rule.condition else ""


def _wanted(check: Check, used: Sequence[str]) -> str:
    known = "Thứ tự đã đúng." if check.rule.needed else "Nhật ký không ghi bước này."
    partial = [
        f"{a} chỉ cho thấy một phần, chưa rõ còn thiếu điều nào trong: {', '.join(check.partial[a])}"
        for a in used
        if a in check.partial
    ]
    unseen = "; ".join([*(check.claims or (() if partial else check.rule.gaps)), *partial]) or "nội dung"
    doubted = ", ".join(a for a in used if a in check.unsure)
    same = f" Xác nhận luôn {doubted} đúng là bước luật nêu, vì chưa rõ." if doubted else ""
    return f"{known} Cần thấy trong tài liệu: {unseen}.{same}{_if(check)}"
