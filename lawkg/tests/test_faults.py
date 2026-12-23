"""Faults that a review by argument found in version 0.1. Each test fails on that version."""

import json

import pytest

from lawkg import extract, join, review, source, verify
from lawkg import readings as r
from v90.core.graph import LIFE

from .replies import NORMS
from .test_join import NORM as INFORM
from .test_join import ONLINE, SENT, YES, drafted
from .test_pipeline import LINK8, Model, event, option

CHECK = "W_Validate application"


def order(*earlier, later=(YES,)):
    return r.Reading("x", r.ORDER, earlier, later, None, ())


@pytest.mark.parametrize(
    "state, want",
    [
        ("start", r.BEGUN),
        ("suspend", r.BEGUN),
        ("ate_abort", r.BEGUN),
        ("schedule", r.BROKEN),
        ("complete", r.MET),
    ],
)
def test_work_that_began_is_not_reported_as_never_seen(state, want):
    rows = r._trace([(CHECK, 0, None), (YES, 1, "a")])
    assert r.verdict(order((CHECK,)), [rows[0] | {LIFE: state}, rows[1]]) == want


def test_begun_work_does_not_excuse_another_missing_step():
    rows = r._trace([(CHECK, 0, None, "start"), (YES, 1, "a")])
    assert r.verdict(order((CHECK,), (SENT,)), rows) == r.BROKEN


def test_begun_work_keeps_the_readings_from_agreeing_on_a_missing_step():
    open_, missing = (r.Observation(x, (), ()) for x in (r.BEGUN, r.BROKEN))
    assert r.combine([open_, missing, missing]).result == r.DEPENDS
    assert r.combine([open_, open_]).result == r.BEGUN


@pytest.mark.parametrize("wrong", ["met", "broken"])
def test_the_examples_notice_a_compiler_that_misreads_begun_work(monkeypatch, wrong):
    rule = order((CHECK,))
    assert r.failures(rule) == []
    right = r.verdict
    swap = {r.BEGUN: r.MET if wrong == "met" else r.BROKEN}
    monkeypatch.setattr(r, "verdict", lambda *a: swap.get(right(*a), right(*a)))
    assert r.failures(rule)


def test_nothing_is_said_about_all_readings_before_a_person_approved_them():
    state = {
        "model": "tay",
        "clauses": {"Art8(1)": extract.draft(Model({"norms": [NORMS["Art8(1)"]]}, LINK8), "Art8(1)")},
    }
    text = review.markdown(state, [r._trace([(CHECK, 0, None), (YES, 1, "a")])])
    assert "Art8(1).N1.C2" in text and "Tổng hợp" not in text


def split(earlier, later):
    events = [event("Art5(1).N1.E1", *earlier, missing="m"), event("Art5(1).N1.E2", *later)]
    return {"Art5(1)": extract.draft(Model({"norms": [INFORM]}, {"events": events}), "Art5(1)")}


@pytest.mark.parametrize(
    "earlier, later",
    [
        ([option(SENT, ONLINE)], [option(YES)]),
        ([option(SENT), option(ONLINE)], [option(YES)]),
        ([option(SENT), option(ONLINE)], [option("A_Pending", YES)]),
        ([option(SENT, ONLINE)], [option(YES), option("A_Pending")]),
    ],
)
def test_the_same_links_ask_the_same_question_however_they_are_grouped(earlier, later):
    assert [(q.rule, q.activity) for q in join.questions_for(split(earlier, later))] == [("R07", ONLINE)]


def test_an_activity_that_no_reading_counts_is_not_asked_about():
    """The option with both is dropped: one event cannot stand for the step before and the step after."""
    assert join.questions_for(split([option(SENT), option(ONLINE, YES)], [option(YES)])) == []


def test_an_activity_of_the_later_event_is_never_asked_as_the_earlier_one():
    found = join.questions_for(split([option(SENT), option("A_Pending")], [option(YES), option("A_Pending")]))
    assert found == []


@pytest.mark.parametrize(
    "who, quote",
    [
        ("consumer", "Before the consumer signs, the creditor shall give an explanation"),
        ("consumer", "The creditor shall inform the consumer of the rate set by the consumer"),
        ("consumer", "The consumer shall be offered, free of charge, a copy by post"),
        ("consumer", "The consumer shall, on request, be supplied with a copy"),
        ("creditor", "At the request of the creditor the consumer shall repay"),
    ],
)
def test_a_party_that_is_only_mentioned_is_not_the_bearer(who, quote):
    assert verify.wrong_bearer(who, quote, verify.BEARERS)


@pytest.mark.parametrize(
    "who, quote",
    [
        ("creditor", "Before the consumer signs, the creditor shall give an explanation"),
        ("creditor", "The information shall be given to the consumer by the creditor"),
        ("creditor", "The consumer shall, free of charge, be given a copy by the creditor"),
        (
            "credit intermediary",
            "The creditor and, where applicable, the credit intermediary shall provide a copy",
        ),
        ("consumer", "Where the creditor agrees, the consumer may repay early"),
    ],
)
def test_the_party_that_acts_is_kept(who, quote):
    assert verify.wrong_bearer(who, quote, verify.BEARERS) is None


def test_every_fault_is_told_at_once():
    n = NORMS["Art8(1)"]
    bad = n | {"earlier": [n["later"]], "later": n["earlier"][0], "bearer": "consumer", "limit": "14 days"}
    told = " | ".join(verify.problems(bad, source.clause("Art8(1)").text))
    assert all(word in told for word in ("bearer", "limit", "direction"))


@pytest.mark.parametrize("kind", ["order", "window"])
def test_missing_events_are_a_fault_and_not_a_crash(kind):
    bad = NORMS["Art14(1)"] | {"kind": kind, "earlier": [], "later": ""}
    assert any(p.startswith("events") for p in verify.problems(bad, source.clause("Art14(1)").text))


def test_a_duty_about_order_drafted_as_content_is_pointed_out_to_the_reviewer():
    drafted8 = NORMS["Art8(1)"] | {"kind": "content", "earlier": [], "later": ""}
    out = extract.draft(Model({"norms": [drafted8]}), "Art8(1)")
    assert out["norms"]["Art8(1).N1"]["problems"] == []
    text = review.markdown({"model": "tay", "clauses": {"Art8(1)": out}}, [])
    assert "có chữ về thứ tự" in text


def test_a_repair_repeats_the_reply_in_the_order_of_the_form():
    """The cache stores replies with sorted keys. A replayed run must send the same repair request."""
    bad = {"norms": [NORMS["Art8(1)"] | {"quote": "invented"}]}
    stored = json.loads(json.dumps(bad, sort_keys=True))
    sent = []
    for first in (bad, stored):
        m = Model(first, {"norms": [NORMS["Art8(1)"]]})
        extract.norms(m, source.clause("Art8(1)"))
        sent.append(m.bodies[1])
    assert json.dumps(sent[0]) == json.dumps(sent[1])


def test_a_norm_that_was_refused_when_drafted_must_be_drafted_again():
    clauses = drafted()
    old = {"Art5(1)": clauses["Art5(1)"] | {"links": {}}}
    now = extract.rechecked(old)
    assert any("draft again" in p for p in now["Art5(1)"]["norms"]["Art5(1).N1"]["problems"])
    assert join.questions_for(now) == [] and review.markdown({"model": "tay", "clauses": now}, [])
