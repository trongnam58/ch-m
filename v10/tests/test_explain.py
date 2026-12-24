"""Four answers kept apart: does the duty apply, is the order right, is the evidence enough, how sure."""

import pytest

from openlaw import layer
from v10 import assume, desk, explain, fields, scope, study
from v10.tests.test_actions import BOOK, MODEL, ONLINE, ONLINE_ONLY, SENT, changed, loan
from v10.tests.test_fields import LIMIT, d, table, without  # noqa: F401 - shared fixture
from v10.tests.test_flow import SEES_ALL, bench, studied  # noqa: F401 - shared fixtures
from v10.tests.test_objects_and_time import CHECK, RULE, accepted, made, sent
from v90.base import rights
from v90.base.explain import SHORT
from v90.base.gate import CONCLUDED
from v90.core.graph import ACT, CODES, CREATE, TIME
from v90.logic.assumptions import NO, OFF, UNK, YES

ALL = rights.Access("x", rights.AUDITOR, rights.AUDIT, None)


def one(d, rows, code="R07", access=ALL, **more):  # noqa: F811
    (found,) = explain.trace(
        d, rows, access, [code], more.get("answers", {}), more.get("held", ()), more.get("scope", {})
    )
    return found


def test_right_order_without_the_paper_is_no_conclusion(d):  # noqa: F811
    x = one(d, loan())
    assert (x.applies, x.order, x.blocked, x.concluded) == (explain.YES, YES, (explain.CONTENT,), False)
    assert one(d, loan(), held=["R07"]).concluded


def test_every_result_leads_back_to_its_rule_and_records(d):  # noqa: F811
    x = one(d, loan())
    assert x.clause == CHECK.clause and x.rule == RULE.id and x.version
    assert [(g.offer, g.verdict) for g in x.grounds] == [("E4", YES)]
    ids = {r["EventID"]: r["concept:name"] for r in loan()}
    assert {ids[e] for e in x.grounds[0].events} == {"O_Accepted", SENT, CREATE}


def test_the_same_verdict_from_the_wrong_offer_is_not_the_same_ground(d):  # noqa: F811
    rows = [made("a"), made("b"), sent("a"), accepted("a"), sent("b", 8), accepted("b", 10)]
    x = one(d, rows)
    by = {g.offer: set(g.events) for g in x.grounds}
    assert set(by) == {"a", "b"} and not (by["a"] - {"a"}) & (by["b"] - {"b"})
    lost = one(d, [r for r in rows if r is not rows[4]])
    assert {g.offer: g.verdict for g in lost.grounds}["b"] == NO  # a's own message never serves b


@pytest.mark.parametrize(("change", "why"), [
    ({SENT: {TIME: None}}, explain.TIMES),
    ({SENT: {"OfferID": None}}, explain.LINK),
    ({SENT: None}, explain.MISSING),
])  # fmt: skip
def test_what_stands_in_the_way_is_named(d, change, why):  # noqa: F811
    x = one(d, changed(**change))
    assert why in x.blocked and not x.concluded


def test_a_high_score_does_not_make_up_for_what_is_missing(d):  # noqa: F811
    x = one(d, changed(**{SENT: {TIME: None}}))
    assert not x.concluded
    sure = {**desk._look(d, loan(), ALL).levels}
    assert sure["R07"][2] is not None  # there is a number, and the record says it decides nothing
    assert explain.SCORE in x.line()


def test_absence_is_a_breach_only_with_a_reason_to_trust_the_log(d):  # noqa: F811
    alone = d._replace(checks=[CHECK._replace(control=None)])
    x = one(alone, changed(**{SENT: None}), RULE.id)
    assert x.order == NO and not x.concluded and x.basis == explain.NO_BASIS
    assert one(d, changed(**{SENT: None})).basis == explain.MEASURED


def test_a_period_that_still_runs_is_not_a_breach(d):  # noqa: F811
    due = CHECK._replace(
        control=None,
        rule=RULE._replace(
            op="after", trigger=("O_Accepted",), needed=(("Never",),), within=(14, "day"), open_end=True
        ),
    )
    x = one(d._replace(checks=[due]), loan(), RULE.id)
    assert x.order == UNK and explain.RUNNING in x.blocked and not x.concluded


def test_the_scope_is_an_answer_of_its_own(d):  # noqa: F811
    big = changed(**{CREATE: {"OfferedAmount": 90000}})
    x = one(d, big)
    assert (x.applies, x.blocked, x.concluded) == (explain.OPEN, (explain.EXCEPTION,), False)
    out = one(d, big, scope={"Art2(2)(c)": scope.APPLIES})
    assert out.applies == explain.NO and not out.concluded and out.order == YES
    absent = one(d, [r for r in loan() if r["concept:name"] != "O_Accepted"])
    assert absent.applies == explain.NOTHING and absent.order == OFF


def test_two_readings_leave_it_open(d):  # noqa: F811
    x = one(d._replace(checks=[]), changed(**ONLINE_ONLY))
    assert ONLINE in {r["concept:name"] for r in changed(**ONLINE_ONLY)} and explain.READING in x.blocked


def test_the_verdict_follows_the_answer_of_policy_and_not_the_one_v9_assumes(d):  # noqa: F811
    bare = d._replace(checks=[])
    online = changed(**ONLINE_ONLY)
    assert one(bare, online).order == NO and explain.READING in one(bare, online).blocked
    same, other = (one(bare, online, answers={"Q1": a}) for a in ("không", "có"))
    assert (same.order, same.basis) == (NO, explain.MEASURED) and same.score is not None
    # The other reading was never measured by v9.0, so neither its number nor its basis may stand there.
    assert (other.order, other.basis, other.score) == (YES, explain.ANSWERED, None)
    assert not any(g.verdict == NO for g in other.grounds)


def test_an_aborted_call_counts_only_when_policy_says_so(d):  # noqa: F811
    rows = changed(**{"W_Call after offers": {"lifecycle:transition": "ate_abort"}})
    # The small model takes the state for a slip of the log. On the real log v9.0 calls it a breach.
    look = desk._look(d, rows, ALL)
    level = {**look.levels, "R12": (CONCLUDED, NO, 0.9)}
    look = look._replace(levels=level, notes={**look.notes, "R12": layer.Note(layer.DEPENDS, ("Q2",))})
    said = {a: explain._order(d, look, "R12", None, {"Q2": a} if a else {}, ()) for a in ("", "không", "có")}
    assert said == {"": NO, "không": NO, "có": YES}


def test_what_a_person_may_not_know_is_not_in_the_record_either(d):  # noqa: F811
    seller = rights.Access("User_2", "VT1", rights.HANDLE, None)
    shut = d._replace(grants=without("CreditScore"))
    a, b = (one(shut, changed(**{CREATE: {"CreditScore": v}}), "R17", seller) for v in (None, 700))
    assert a == b and a.blocked == (explain.RIGHTS,) and a.grounds == ()
    names = one(d._replace(grants=table(("EventID", "value"), (TIME, "value"))), loan(), access=seller).line()
    assert "E4" not in names and "bản ghi" in names


def test_every_step_kind_has_a_name(d):  # noqa: F811
    from v10 import actions

    assert explain.WHY.keys() == set(actions.KINDS)
    assert isinstance(d, desk.Desk) and MODEL and BOOK and LIMIT and fields.KNOWN


def test_the_screen_shows_it_to_whoever_gets_an_answer_and_to_nobody_else(studied):  # noqa: F811
    lines = studied.next("--rule", "R07", "--explain")
    assert any(x.startswith("R07 · Art5(1)") and "E4" not in x for x in lines)
    assert len(studied.next("--rule", "R07", "--explain", who=("User_77", "handle"))) == 1


# --- D2 for every check, not only those the rule engine of v10 covers ---------------------------


ONLY = study.Choice("Art9.N1", "Art9", (RULE,), (), "Nối cách nào?")


def every(d, rows, access=ALL, codes=(*CODES, ONLY.id), **more):  # noqa: F811
    return explain.trace(d._replace(choices=[ONLY]), rows, access, list(codes), more.get("answers", {}))


def test_every_check_leads_to_a_rule_its_version_its_object_and_its_reason(d):  # noqa: F811
    found = every(d, loan())
    assert [x.code for x in found] == [*CODES, ONLY.id]
    for x in found:
        assert x.rule and len(x.version) == 12 and x.clause
        line = x.line()
        assert f"quy tắc {x.rule} bản {x.version}" in line
        if x.applies != explain.NOTHING:
            assert x.grounds or explain.NO_RECORD in line or explain.NOT_LISTED in line
    by = {x.code: x for x in found}
    assert by["R07"].rule == RULE.id and by["R12"].rule == "R12" and SHORT["R12"] in by["R12"].line()
    assert len({x.version for x in found}) == len(found)
    assert [x.version for x in every(d, changed(**{SENT: None}))][11] == by["R12"].version


def test_a_check_without_its_own_reader_lists_what_it_read_and_says_that_is_not_all(d):  # noqa: F811
    x = one(d, loan(), "R14")
    ids = {r["EventID"]: r["concept:name"] for r in loan()}
    assert {ids[e] for g in x.grounds for e in g.events} <= {CREATE, "O_Accepted", "A_Pending"}
    assert x.grounds and all(g.verdict is None for g in x.grounds)
    assert explain.READ_ONLY in x.line()
    assert explain.NOT_CHECKED in one(d, loan(), "R06").blocked


def test_the_grounds_follow_the_reading_that_was_taken(d):  # noqa: F811
    without_online = RULE._replace(needed=(("O_Sent (mail and online)",),))
    readings = {"q": assume.Variant(assume.CHANNEL, ONLINE, without_online, [])}
    read = CHECK._replace(control=None, readings=readings)  # no handwritten question on the same point
    rows = [made("a"), sent("a"), sent("a", 8, EventID="web", **{ACT: ONLINE}), accepted("a")]
    open_, taken = (one(d._replace(checks=[read]), rows, RULE.id, answers=said) for said in ({}, {"q": "có"}))
    assert "web" in open_.grounds[0].events and "web" not in taken.grounds[0].events
    assert open_.version != taken.version


def test_every_rule_of_a_control_is_named(d):  # noqa: F811
    other = CHECK._replace(rule=RULE._replace(id="M"))
    line = one(d._replace(checks=[CHECK, other]), loan()).line()
    assert "quy tắc L bản" in line and "quy tắc M bản" in line


def masked_table():
    return without("CreditScore")


@pytest.mark.parametrize("grants", [None, masked_table()])
def test_no_explanation_changes_with_what_the_viewer_may_not_see(d, policy, grants):  # noqa: F811
    shut = d._replace(policy=policy, grants=grants)
    rows = loan()
    access = rights.decide(policy, "User_2", rights.HANDLE, rows)
    unseen = [r for r in rows if not access.sees(r)]
    assert unseen
    text = [x.line() for x in every(shut, rows, access)]
    assert any(explain.PARTLY in x for x in text)
    others = [
        [r for r in rows if access.sees(r)],
        [r if access.sees(r) else r | {TIME: None, "OfferID": "Z"} for r in rows],
        [*rows, *(r | {"EventID": f"more{i}"} for i, r in enumerate(unseen))],
    ]
    if grants is not None:
        others.append([r | {"CreditScore": 0} if "CreditScore" in r else r for r in rows])
    for changed_rows in others:
        assert [x.line() for x in every(shut, changed_rows, access)] == text
