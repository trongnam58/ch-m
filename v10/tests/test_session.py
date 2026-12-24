"""A session on simulated loans with simulated replies: each reply is checked again, and it always ends."""

import dataclasses
import json

import pytest

from v10 import actions, choose, desk, fields, lawcheck, session
from v10.session import Reply, Setting
from v10.store import Answers
from v10.tests.test_actions import BOOK, MODEL, ONLINE, SENT
from v10.tests.test_objects_and_time import CHECK, NO_TIME, accepted, made, sent
from v90.base import rights
from v90.base.gate import SCORED
from v90.core.graph import ACT, CASE
from v90.core.sql import sql
from v90.logic.assumptions import NO, UNK, YES
from v90.tests.conftest import flat_gate

AUDITOR = "User_9", "audit"
QUESTIONED = lawcheck.with_questions(CHECK, ())


@pytest.fixture
def d(policy, known):
    return desk.Desk(policy, MODEL, known, flat_gate(0.3), BOOK, [CHECK], {})


@pytest.fixture
def start(d, tmp_path):
    def go(ask, cases, budget=1000, who=AUDITOR, desks=None, checks=None, **more):
        mine = d._replace(checks=checks or d.checks)
        book = {**BOOK, **lawcheck.book(mine.checks)}
        answers = Answers(tmp_path / "answers.json", book, "law")
        asked = []

        def noted(a):
            asked.append(a)
            return ask(a)

        s = Setting(desks or (lambda: mine), answers, *who, noted, budget, **{"codes": ["R07"], **more})
        cases = {c: [_own(r, c, len(cases)) for r in rows] for c, rows in cases.items()}
        return s, session.run(s, cases, list(cases)), asked

    return go


def _own(row, case, n):
    """No two loans share an offer."""
    names = {k: f"{case}-{row[k]}" for k in ("EventID", "OfferID") if n > 1 and row.get(k)}
    return row | {CASE: case} | names


GOOD = [made("A"), sent("A"), accepted("A")]
DOUBT = [made("A"), sent("A", 7, **NO_TIME), accepted("A")]


def everything(a):
    return Reply(proven=dict.fromkeys(a.contents, YES))


def test_a_paper_that_shows_three_of_five_settles_three(start):
    checks = [
        CHECK._replace(control=None, rule=CHECK.rule._replace(id=f"L{i}"), claims=(f"mục {i}",))
        for i in range(5)
    ]
    some = {"mục 0", "mục 2", "mục 4"}

    def ask(a):
        return Reply(proven={c: YES for c in a.contents if any(m in c.claim for m in some)})

    s, r, asked = start(ask, {"1": GOOD}, checks=checks, codes=[f"L{i}" for i in range(5)])
    assert len(asked) == 1 and len(asked[0].closes) == 5  # the estimate
    assert {k[1] for k, v in session.verdicts(s, r).items() if v == YES} == {"L0", "L2", "L4"}
    assert {u.unit.code for u in r.open} == {"L1", "L3"} and r.stop == session.NO_PROGRESS
    assert r.turns[0].result == "thấy 3/5 nội dung"


def test_a_paper_settles_nothing_it_was_not_asked_for(start):
    other = choose.Content("1", "", actions.PROOF, "another paper")
    _, r, asked = start(lambda a: Reply(proven={other: YES}), {"1": GOOD})
    assert len(asked) == 1 and r.open and r.stop == session.NO_PROGRESS


ONLINE_SENT = sent("A") | {ACT: ONLINE}


def loans_that_wait(n):
    """All sent online only. The last one was accepted before it was sent."""
    good, bad = (
        [made("A"), ONLINE_SENT, accepted("A")],
        [made("A"), accepted("A"), ONLINE_SENT | sent("A", 11, **{ACT: ONLINE})],
    )
    return {str(i): good if i < n - 1 else bad for i in range(n)}


def test_119_loans_ask_once_and_each_is_checked_again(start):
    def ask(a):
        if a.step.kind == actions.ASK_POLICY:
            return Reply(answer="có", by="người phụ trách giả lập")
        return Reply(proven={c: NO if c.kind == actions.CONFIRM else YES for c in a.contents})

    s, r, asked = start(ask, loans_that_wait(119), checks=[QUESTIONED])
    policy = [a for a in asked if a.step.kind == actions.ASK_POLICY]
    assert len(policy) == 1 and len(policy[0].serves) == 118
    said = session.verdicts(s, r)
    assert said["118", "R07"] == NO and sum(v == YES for v in said.values()) == 118
    assert r.stop == session.DONE
    assert len(asked) == 1 + 119  # nobody's paper serves another loan


def test_without_an_answer_all_of_them_wait_for_the_one_request(start):
    s, r, asked = start(lambda a: Reply(session.SILENT), loans_that_wait(5), checks=[QUESTIONED])
    assert [a.step.kind for a in asked].count(actions.ASK_POLICY) == 1
    assert r.stop == session.WAITS and s.answers.waiting() == ["Q1"]
    assert all(v == UNK for v in session.verdicts(s, r).values())


def test_an_answer_without_a_name_settles_nothing(start):
    s, r, _ = start(lambda a: Reply(answer="có", by=" "), loans_that_wait(3), checks=[QUESTIONED])
    assert not s.answers.current() and r.open


def test_an_answer_taken_back_reopens_what_leaned_on_it(start):
    def ask(a):
        return Reply(answer="có", by="x") if a.step.kind == actions.ASK_POLICY else everything(a)

    s, r, _ = start(ask, loans_that_wait(2), checks=[QUESTIONED])
    assert session.verdicts(s, r)["0", "R07"] == YES
    s.answers.path.unlink()
    assert session.verdicts(s, r)["0", "R07"] != YES


def test_a_record_that_comes_back_is_judged_and_not_believed(start):
    def ask(a):
        if a.step.kind == actions.PROOF:
            return everything(a)
        return Reply(rows=[sent("A", 11, **{CASE: "1"})] if a.step.what == (SENT,) else [])

    s, r, asked = start(ask, {"1": DOUBT})
    # The record says that it was sent after it was accepted. That is a breach to compare with the paper.
    assert [a.step.kind for a in asked] == [actions.CHECK_TIME, actions.CONFIRM]
    assert session.verdicts(s, r)["1", "R07"] == UNK and r.stop == session.NO_PROGRESS


def test_a_record_that_settles_the_doubt_leads_to_the_paper(start):
    def ask(a):
        return everything(a) if a.step.kind == actions.PROOF else Reply(rows=[sent("A", 7, **{CASE: "1"})])

    s, r, asked = start(ask, {"1": DOUBT})
    assert [a.step.kind for a in asked] == [actions.CHECK_TIME, actions.PROOF]
    assert session.verdicts(s, r) == {("1", "R07"): YES} and r.stop == session.DONE


@pytest.mark.parametrize(("reply", "result"), [
    (Reply(session.REFUSED), session.REFUSED),
    (Reply(session.SILENT), session.SILENT),
    (Reply(rows=[sent("B", 7, **{CASE: "1"})]), session.WRONG),
    (Reply(rows=[sent("A", 7, **{CASE: "2"})]), session.WRONG),
    (Reply(rows=[accepted("A", 7, **{CASE: "1"})]), session.WRONG),
    (Reply(rows=[sent("A", 7, **{CASE: "1"}, **NO_TIME)]), session.WRONG),
    (Reply(rows=[sent(None, 7, **{CASE: "1"})]), session.WRONG),
], ids=["refused", "silent", "other offer", "other loan", "other record", "no time", "no offer"])  # fmt: skip
def test_a_reply_that_is_no_evidence_changes_nothing_and_is_not_asked_for_again(start, reply, result):
    s, r, asked = start(lambda a: reply, {"1": DOUBT})
    assert len(asked) == 1 and r.turns[0].result == result
    assert r.stop == session.NO_PROGRESS and session.verdicts(s, r)["1", "R07"] == UNK
    assert list(r.loans["1"].rows) == list(r.loans["1"].first)


def test_the_same_record_again_is_no_progress(start):
    _, r, asked = start(lambda a: Reply(rows=[sent("A", 9, **{CASE: "1"})]), {"1": DOUBT})
    # Now at the very instant of the acceptance: another doubt, asked once, and then it stops.
    assert len(asked) == 2 and r.stop == session.NO_PROGRESS


def test_rights_taken_back_before_the_reply_make_it_worthless(start, d):
    gone = [False]

    def desks():
        left = d.policy.auditors - ({"User_9"} if gone[0] else set())
        return d._replace(policy=rights.approve(dataclasses.replace(d.policy, auditors=left)))

    def ask(a):
        gone[0] = True
        return everything(a)

    s, r, asked = start(ask, {"1": GOOD}, desks=desks)
    assert len(asked) == 1 and r.turns[0].result == session.LATE and r.stop == session.REVOKED
    assert r.lost == ("1",) and not r.open and not r.loans["1"].known.proven
    assert session.verdicts(s, r) == {}


def test_a_field_right_taken_back_before_the_reply_makes_it_worthless(start, d, policy):
    full = fields.approve(fields.propose(policy))
    less = fields.approve(full._replace(rows=frozenset(r for r in full.rows if r[2] != "CreditScore")))
    now = [full]

    def ask(a):
        now[0] = less
        return Reply(rows=[sent("A", 7, **{CASE: "1"})])

    _, r, _ = start(ask, {"1": DOUBT}, desks=lambda: d._replace(grants=now[0]), limit=1)
    assert r.turns[0].result == session.LATE and list(r.loans["1"].rows) == list(r.loans["1"].first)


def test_nobody_is_asked_about_a_loan_that_is_not_theirs(start):
    _, r, asked = start(everything, {"1": GOOD}, who=("User_77", "handle"))
    assert not asked and r.stop == session.REVOKED


def test_a_reply_cannot_make_its_reader_part_of_the_loan(start):
    row = sent("A", 7, **{CASE: "1", "org:resource": "User_77"})
    _, r, _ = start(lambda a: Reply(rows=[row]), {"1": DOUBT})
    assert all(x["org:resource"] != "User_77" for x in r.loans["1"].first)


def test_the_budget_is_never_passed_and_what_is_left_stays_open(start):
    cases = {str(i): GOOD for i in range(5)}
    s, r, asked = start(everything, cases, budget=5)
    assert len(asked) == 2 and r.spent == 4 and r.stop == session.BUDGET and len(r.open) == 3
    assert sum(v == YES for v in session.verdicts(s, r).values()) == 2


def test_a_reply_brings_no_column_of_its_own(start):
    row = sent("A", 7, **{CASE: "1", "note": "đạt"})
    _, r, _ = start(
        lambda a: Reply(rows=[row]) if a.step.kind != actions.PROOF else everything(a), {"1": DOUBT}
    )
    assert all("note" not in x for x in r.loans["1"].rows)


def test_the_record_of_a_session_says_why_each_request_was_made(start):
    _, r, _ = start(everything, {"1": GOOD, "2": DOUBT})
    t = r.turns[0]
    assert t.cost > 0 and t.open == 2 and t.considered and t.inputs and "Xem tài liệu" in t.asked


def test_a_search_at_the_source_that_finds_nothing_ends_the_doubt_of_a_loss(start, d):
    """Every check of v9.0 that waits for a record nobody has: only the source can say it was not lost."""
    found, codes, wary = ({}, sorted(SCORED), d._replace(gate=flat_gate(0.999), checks=[]))
    for kind in (session.ANSWERED, session.REFUSED):
        s, r, _ = start(lambda a, kind=kind: Reply(kind), {"1": GOOD}, codes=codes, desks=lambda: wary)
        found[kind] = {c: v for (_, c), v in session.verdicts(s, r).items()}
        waits = {
            u.unit.code for u in r.open if any(c.kind == actions.FIND_RECORD for n in u.needs for c in n)
        }
        assert bool(waits) == (kind == session.REFUSED)
    opened = [c for c in codes if found[session.REFUSED][c] == UNK != found[session.ANSWERED][c]]
    assert opened and all(found[session.ANSWERED][c] == sql(GOOD, True)[c] for c in opened)


def test_a_breach_after_a_search_is_still_compared_with_the_paper(start):
    own, rows = (CHECK._replace(control=None, rule=CHECK.rule._replace(id="L")), [made("A"), accepted("A")])
    asked_for = []

    def ask(a):
        asked_for.append(a.step.kind)
        return Reply(proven=dict.fromkeys(a.contents, NO)) if a.step.kind == actions.CONFIRM else Reply()

    s, r, _ = start(ask, {"1": rows}, checks=[own], codes=["L"])
    assert asked_for[-1] == actions.CONFIRM and actions.FIND_RECORD in asked_for
    assert session.verdicts(s, r)["1", "L"] == NO


def test_a_loan_listed_under_another_name_than_its_records_carry_takes_its_own_records(start):
    s, _, _ = start(everything, {"1": DOUBT})
    rows = [r | {CASE: "Application_1"} for r in DOUBT]
    reply = Reply(rows=[sent("A", 7, **{CASE: "Application_1"})])
    r = session.run(
        s._replace(ask=lambda a: reply if a.step.kind != actions.PROOF else everything(a)), {"x": rows}, ["x"]
    )
    assert r.stop == session.DONE and r.turns[0].result == "nhận 1 bản ghi"


def test_a_record_of_an_offer_the_log_lost_whole_is_taken_when_no_offer_was_named(start):
    rows = [accepted("A") | {"OfferID": None}]

    def ask(a):
        if a.step.what == ("O_Accepted",):
            return Reply(rows=[accepted("A", **{CASE: "1"})])
        return Reply(session.SILENT)

    _, r, _ = start(ask, {"1": rows})
    assert r.turns[0].result == "nhận 1 bản ghi"


def test_a_comparison_can_find_that_the_step_was_taken(start):
    rows = [made("A"), made("B"), sent("B"), accepted("A")]
    for says in (YES, NO):
        s, r, _ = start(lambda a, says=says: Reply(proven=dict.fromkeys(a.contents, says)), {"1": rows})
        assert session.verdicts(s, r)["1", "R07"] == says and r.stop == session.DONE


def _papers_say(a):
    """Nothing more in the records; every paper is as asked, and every breach is one."""
    if a.step.kind in actions.RECORDS:
        return Reply()
    return Reply(proven={c: NO if c.kind == actions.CONFIRM else YES for c in a.contents})


@pytest.mark.parametrize("order", [1, -1])
def test_a_control_with_two_rules_is_as_good_as_the_worse_one(start, order):
    met = CHECK._replace(rule=CHECK.rule._replace(id="L1"))
    broken = met._replace(rule=met.rule._replace(id="L2", needed=((ONLINE,),)))
    s, r, _ = start(_papers_say, {"1": GOOD}, checks=[met, broken][::order])
    assert session.verdicts(s, r) == {("1", "R07"): NO}


@pytest.mark.parametrize("other", [{}, {"source": "bank", "version": "v2"}, {"source": "x", "version": "v1"}])
def test_a_record_of_another_source_is_refused_and_the_loan_stays(start, other):
    stamp = {"source": "bank", "version": "v1"}
    rows = [r | stamp for r in DOUBT]
    _, r, _ = start(lambda a: Reply(rows=[sent("A", 7, **{CASE: "1"}, **other)]), {"1": rows}, limit=1)
    assert r.turns[0].result == session.WRONG and not r.lost
    assert list(r.loans["1"].rows) == list(r.loans["1"].first)


def test_a_search_for_one_offer_says_nothing_of_another(start):
    def ask(a):
        return Reply() if a.step.kind in actions.RECORDS else Reply(session.REFUSED)

    check = CHECK._replace(control=None)
    one = [made("A"), accepted("A")]
    _, r, _ = start(ask, {"1": one}, checks=[check], codes=["L"], limit=2)
    held = r.loans["1"].known.held
    assert held and SENT not in held
    assert not actions.looked(held, SENT, "B") and actions.looked(held, SENT, "A")
    assert actions.looked({SENT}, SENT, "B")  # said for the whole loan, as on the command line


def test_one_offers_paper_does_not_stand_for_the_other(policy, known):
    check = CHECK._replace(control=None, document="hợp đồng", always=True)
    d = desk.Desk(policy, MODEL, known, flat_gate(0.3), BOOK, [check], {})
    rows = [_own(x, "1", 1) for x in (*GOOD, made("B"), sent("B", 7, **NO_TIME), accepted("B"))]
    access = rights.Access("", rights.AUDITOR, rights.AUDIT, None)

    def due(*offers):
        seen = {choose.Content("1", "", actions.PROOF, "hợp đồng", o): YES for o in offers}
        found = choose.duties(d, "1", rows, access, choose.Known(proven=seen), ["L"])
        return any(c.kind == actions.PROOF for u in found for n in u.needs for c in n)

    assert due() and due("A") and not due("A", "B")


def test_after_a_right_is_taken_back_nothing_worked_out_before_is_used_again(start, d, policy):
    """The session keeps the view of each loan between turns. A change of rights has to drop it."""
    full = fields.approve(fields.propose(policy))
    less = fields.approve(full._replace(rows=frozenset(r for r in full.rows if r[2] != "EventID")))
    now = [full]

    def ask(a):
        now[0] = less
        return Reply(rows=[sent("A", 7, **{CASE: "1"})])

    _, r, asked = start(ask, {"1": DOUBT}, desks=lambda: d._replace(grants=now[0]))
    assert asked[0].step.kind == actions.CHECK_TIME and r.turns[0].result == session.LATE
    assert [a.step.kind for a in asked[1:]] == [actions.ROUTE]
    assert {c.kind for u in r.open for n in u.needs for c in n} == {actions.ROUTE}


def test_a_paper_of_another_offer_settles_nothing(start):
    def ask(a):
        return Reply(proven={c._replace(offer="B"): YES for c in a.contents})

    _, r, asked = start(ask, {"1": GOOD})
    assert len(asked) == 1 and {c.offer for c in asked[0].contents} == {"A"}
    assert not r.loans["1"].known.proven and r.open and r.stop == session.NO_PROGRESS


def test_with_nothing_that_may_be_asked_yet_it_stops_and_says_so(start):
    rule = CHECK.rule._replace(
        id="L", op="after", trigger=("O_Accepted",), needed=(("Never",),), within=(14, "day"), open_end=True
    )
    checks = [CHECK._replace(control=None, rule=rule)]
    _, r, asked = start(everything, {"1": [made("A"), accepted("A")]}, checks=checks, codes=["L"])
    assert r.stop == session.NO_VALID and r.open
    assert actions.CONFIRM not in {a.step.kind for a in asked}


def test_a_session_can_be_kept_with_its_costs_its_choices_and_why_it_stopped(start, tmp_path):
    s, r, asked = start(everything, {"1": GOOD}, costs=choose.costs({"content": 2}))
    path = tmp_path / "phien.json"
    session.save(path, s, r)
    kept = json.loads(path.read_text(encoding="utf-8"))
    assert kept["costs"]["content"] == 2 and kept["stop"] == r.stop
    assert len(kept["turns"]) == len(asked) == len(r.turns)
    first = kept["turns"][0]
    assert first["asked"] == r.turns[0].asked and first["score"] == r.turns[0].score
    assert {"considered", "inputs", "result"} <= first.keys()
    assert kept["person"] == s.person and ["1", "R07"] in first["inputs"]
    with pytest.raises(FileExistsError):
        session.save(path, s, r)


def test_what_is_kept_says_why_it_stopped_and_what_is_open(start, tmp_path):
    s, r, _ = start(session.nobody, {"1": GOOD})
    session.save(tmp_path / "a", s, r)
    kept = json.loads((tmp_path / "a").read_text(encoding="utf-8"))
    assert kept["stop"] == r.stop != session.DONE
    assert [x[:2] for x in kept["open"]] == [["1", "R07"]] and choose.TRIED in kept["open"][0]


def test_two_masked_values_leave_the_same_kept_session(start, d, policy, tmp_path):
    """The offer's own number is masked, so a file about the loan may not follow it."""
    full = fields.approve(fields.propose(policy))
    hidden = {"EventID", "OfferID"}
    less = fields.approve(full._replace(rows=frozenset(r for r in full.rows if r[2] not in hidden)))
    texts = []
    for name in ("A", "B"):
        loan = [made(name), sent(name, 7, **NO_TIME), accepted(name)]
        s, r, _ = start(session.nobody, {"1": loan}, desks=lambda: d._replace(grants=less))
        session.save(tmp_path / name, s, r)
        texts.append((tmp_path / name).read_text(encoding="utf-8"))
    assert texts[0] == texts[1] and r.open
