"""The six open questions: well formed, and each changes a log only where its words say."""

import copy

import pytest

from openlaw import questions
from v90.core import sql
from v90.core.graph import ACT, LIFE, catalog
from v90.logic.assumptions import NO, OFF, UNK, YES

MAIL, ONLINE = "O_Sent (mail and online)", "O_Sent (online only)"
BOOK = questions.load()


def verdict(rows, code, *asked):
    return sql.sql(questions.read_as(BOOK, rows, asked), True)[code]


def without(rows, *acts):
    return [r for r in rows if r[ACT] not in acts]


def added(rows, act, day, **fields):
    return [
        *rows,
        {
            **rows[-1],
            ACT: act,
            "EventID": f"X{act}{day}",
            "time:timestamp": f"2016-01-{day:02}T09:00:00+00:00",
            **fields,
        },
    ]


def test_the_file_names_real_rules_activities_and_evidence():
    assert list(BOOK) == ["Q1", "Q2", "Q3", "Q4", "Q5", "Q6"]
    for q in BOOK.values():
        assert set(q.rules) <= catalog().keys() and q.ask.endswith("?") and q.evidence


@pytest.mark.parametrize(
    "spoil",
    [
        {"rules": ["R99"]},
        {"rules": []},
        {"change": {"kind": "delete_everything"}},
        {"change": {"kind": "treat_as", "activity": "O_Sent", "as": MAIL}},
        {"change": {"kind": "treat_as", "activity": ONLINE}},
        {"reads": []},
        {"ask": " "},
        {"now": "yes"},
    ],
)
def test_a_malformed_question_is_refused(spoil):
    raw = questions.raw()
    raw["Q1"] = {**raw["Q1"], **spoil}
    with pytest.raises(ValueError, match="Q1"):
        questions.parse(raw)


def test_the_current_answer_is_the_one_v90_assumes():
    """Q3 and Q4 ask whether a limit applies, and v9.0 applies it."""
    assert {k for k, q in BOOK.items() if q.now == "có"} == {"Q3", "Q4"}


def test_q1_an_online_offer_counts_as_sent(rows):
    online = [{**r, ACT: ONLINE} if r[ACT] == MAIL else r for r in rows]
    assert verdict(online, "R07") == NO
    assert verdict(online, "R07", "Q1") == YES


def test_q2_an_aborted_call_counts_as_a_call(rows):
    aborted = [{**r, LIFE: "ate_abort"} if r[ACT].startswith("W_Call") else r for r in rows]
    assert verdict(aborted, "R12") == NO
    assert verdict(aborted, "R12", "Q2") == YES


def test_q3_the_14_days_apply_only_after_signing(rows):
    late = added(rows, "A_Cancelled", 30, OfferID=None)
    assert verdict(late, "R15") == verdict(late, "R15", "Q3") == NO  # this one was signed
    unsigned = without(late, "O_Accepted")
    assert verdict(unsigned, "R15") == NO
    assert verdict(unsigned, "R15", "Q3") == OFF


def test_q4_signing_must_be_of_the_same_offer(rows):
    far = [
        {**r, "time:timestamp": "2015-11-01T09:00:00+00:00"} if r[ACT] == "O_Create Offer" else r
        for r in rows
    ]
    far = [{**r, "time:timestamp": "2015-11-02T09:00:00+00:00"} if r[ACT] == MAIL else r for r in far]
    far = sql.visible(added(far, "O_Cancelled", 28, OfferID="E4"))
    assert verdict(far, "R16") == verdict(far, "R16", "Q4") == NO
    other = [{**r, "OfferID": "E99"} if r[ACT] == "O_Accepted" else r for r in far]
    assert verdict(other, "R16", "Q4") == OFF


def test_the_order_of_the_rows_never_decides(rows):
    """Repair appends restored events at the end, whatever their time."""
    late = added(rows, "A_Cancelled", 30, OfferID=None)
    for asked in (("Q3",), ("Q4",)):
        for log in (late, late[::-1], late[5:] + late[:5]):
            acts = sorted(r[ACT] for r in questions.read_as(BOOK, log, asked))
            assert acts == sorted(r[ACT] for r in late)
    early = [
        {**r, "time:timestamp": "2016-01-29T09:00:00+00:00"} if r[ACT] == "O_Accepted" else r for r in late
    ]
    early = [
        {**r, "time:timestamp": "2016-01-20T09:00:00+00:00"} if r[ACT] == "A_Cancelled" else r for r in early
    ]
    for log in (early, early[::-1]):
        assert not [r for r in questions.read_as(BOOK, log, ("Q3",)) if r[ACT] == "A_Cancelled"]
    timeless = [{**r, "time:timestamp": None} if r[ACT] == "O_Accepted" else r for r in late]
    assert questions.read_as(BOOK, timeless, ("Q3",)) is timeless


def test_q5_only_a_zero_score_of_a_limit_raise(rows):
    later = [
        {**r, "time:timestamp": "2016-01-13T09:00:00+00:00"} if r[ACT] == "A_Pending" else r for r in rows
    ]
    assert verdict(later, "R17") == YES
    zero = [{**r, "CreditScore": 0.0} if r[ACT] == "O_Create Offer" else r for r in later]
    assert verdict(zero, "R17") == verdict(zero, "R17", "Q5") == NO
    raised = [{**r, "case:ApplicationType": "Limit raise"} for r in zero]
    assert verdict(raised, "R17") == NO
    assert verdict(raised, "R17", "Q5") == UNK


def test_q6_only_a_zero_amount_nobody_submitted(rows):
    zero = [{**r, "case:RequestedAmount": 0.0} for r in rows]
    assert verdict(zero, "R20") == NO
    assert verdict(zero, "R20", "Q6") == UNK
    assert verdict(sql.visible(added(zero, "A_Submitted", 1)), "R20", "Q6") == NO


def test_reading_a_log_never_edits_it_and_is_free_when_nothing_applies(rows):
    before = copy.deepcopy(rows)
    for q in BOOK:
        questions.read_as(BOOK, rows, (q,))
    assert rows == before
    assert questions.read_as(BOOK, rows, ("Q1",)) is rows


def test_every_combination_of_a_rules_questions_is_a_reading():
    assert questions.readings(BOOK, "R15") == [(), ("Q3",), ("Q1",), ("Q1", "Q3")]
    assert questions.readings(BOOK, "R01") == [()]
