import random

import pytest

from v10 import rules as r
from v90 import loss
from v90.base import facts, noise
from v90.core.sql import NO, OFF, UNK, YES, sql, timestamp

SENT, ONLINE, DONE = "O_Sent (mail and online)", "O_Sent (online only)", "O_Accepted"
DUTY = r.Rule("t", r.BEFORE, (DONE,), ((SENT,),), same_offer=True)


def log(*steps):
    return r.trace([("O_Create Offer", -1, "a"), ("O_Create Offer", -1, "b"), *steps])


def test_an_offer_answers_only_for_itself():
    assert r.verdict(DUTY, log((SENT, 0, "a"), (DONE, 1, "a"))) == YES
    assert r.verdict(DUTY, log((SENT, 0, "b"), (DONE, 1, "a"))) == NO
    assert r.verdict(DUTY._replace(same_offer=False), log((SENT, 0, "b"), (DONE, 1, "a"))) == YES
    assert r.verdict(DUTY, log((SENT, 0, "a"))) == OFF


@pytest.mark.parametrize("lost", [None, "", "null"])
def test_a_missing_offer_is_unknown(lost):
    assert r.verdict(DUTY, log((SENT, 0, lost), (DONE, 1, lost))) == UNK


def test_a_duty_with_a_deadline():
    pay = r.Rule("t", r.AFTER, ("A_Cancelled",), (("O_Cancelled",),), within=(30, "day"), calendar=True)
    assert r.verdict(pay, log(("A_Cancelled", 0, None), ("O_Cancelled", 30, "a"))) == YES
    assert r.verdict(pay, log(("A_Cancelled", 0, None), ("O_Cancelled", 31, "a"))) == NO
    month = pay._replace(within=(1, "month"))  # from 1 March
    assert r.verdict(month, log(("A_Cancelled", 0, None), ("O_Cancelled", 31, "a"))) == YES
    assert r.verdict(month, log(("A_Cancelled", 0, None), ("O_Cancelled", 32, "a"))) == NO


def test_a_ban_within_a_period():
    ban = r.Rule("t", r.NOT_WITHIN, (DONE,), ((SENT,),), within=(14, "day"), same_offer=True, calendar=True)
    assert r.verdict(ban, log((SENT, 0, "a"), (DONE, 14, "a"))) == NO
    assert r.verdict(ban, log((SENT, 0, "a"), (DONE, 15, "a"))) == YES
    assert r.verdict(ban, log((DONE, 1, "a"))) == YES


@pytest.fixture(scope="module")
def world():
    return facts.dev()


def test_the_second_engine_agrees_with_the_sql_of_v90(world):
    """Same controls, other code: whole logs, random damage and lost events."""
    book = r.catalogue()
    assert set(book) == {"R01", "R05", "R07", "R08", "R09", "R15", "R16"}
    seen, unsure = 0, 0
    for cid, rows in world.clean.items():
        for i in range(4):
            rng = random.Random(f"v10/{cid}/{i}")
            log_ = [rows, noise.corrupt(rows, rng), noise.corrupt(rows, rng), loss.outage(rows, rng)][i]
            if not log_:
                continue
            want, clear = sql(log_, True), _sound(log_)
            same = sql(clear, True)
            for code, rule in book.items():
                seen += 1
                got = r.verdict(rule, log_)
                # The SQL passes over a record without its offer and trusts one dated before its offer
                # was made. This engine then says it does not know. Without such records they agree.
                assert got in (want[code], UNK), (cid, code, i)
                assert r.verdict(rule, clear) == same[code], (cid, code, i)
                unsure += got != want[code]
                assert i or got == want[code]
    assert seen > 3000 and 0 < unsure < seen / 50


def _sound(rows):
    """Without the records that have no offer or come before it."""
    made = {
        row["EventID"]: t
        for row in rows
        if row["concept:name"] == "O_Create Offer" and (t := timestamp(row["time:timestamp"]))
    }

    def fits(row):
        o, t = row["OfferID"], timestamp(row["time:timestamp"])
        return o and (t is None or t >= made.get(o, t))

    return [
        x for x in rows if x["concept:name"][:2] != "O_" or x["concept:name"] == "O_Create Offer" or fits(x)
    ]


def test_a_record_that_may_be_the_missing_one_is_not_a_violation():
    assert r.verdict(DUTY, log((SENT, 0, None), (DONE, 1, "a"))) == UNK
    assert r.verdict(DUTY, log((SENT, 0, None), (SENT, 0, "a"), (DONE, 1, "a"))) == YES
    assert r.verdict(DUTY, log((SENT, -2, "a"), (DONE, 1, "a"))) == UNK  # sent before it was made
    assert r.verdict(DUTY, log((SENT, 2, None), (DONE, 1, "a"))) == NO  # too late to be the missing one


NORM = {
    "quote": "q", "meaning": "m", "bearer": "creditor", "modality": "obligation", "kind": "order",
    "earlier": ["inform"], "later": "bound", "limit": "", "condition": "", "problems": [],
}  # fmt: skip


def links(first, last):
    return {"N.E1": {"options": first, "missing": ""}, "N.E2": {"options": last, "missing": ""}}


def option(*activities, gap=""):
    return {"activities": list(activities), "gap": gap}


@pytest.mark.parametrize(
    ("change", "op", "within"),
    [
        ({}, r.BEFORE, None),
        ({"limit": "at least 14 days"}, None, None),
        ({"modality": "prohibition"}, r.BEFORE, None),
        ({"kind": "window", "limit": "30 calendar days"}, r.AFTER, (30, "day")),
        ({"kind": "window", "limit": "one month"}, r.AFTER, (1, "month")),
        ({"kind": "window", "limit": "14 days", "modality": "prohibition"}, r.NOT_WITHIN, (14, "day")),
        ({"kind": "window", "limit": "14 days", "modality": "right"}, None, None),
        ({"kind": "content"}, None, None),
        ({"modality": "deeming"}, None, None),
        ({"problems": ["x"]}, None, None),
        ({"kind": "window", "limit": "24 hours"}, None, None),
    ],
)
def test_what_a_drafted_norm_compiles_to(change, op, within):
    made = r.compile_norm("N", NORM | change, links([option(SENT)], [option(DONE)]))
    assert [(x.op, x.within) for x in made] == ([] if op is None else [(op, within)])
    assert bool(r.refusal(NORM | change)) == (op is None)
    assert all(r.failures(x) == [] for x in made)


def test_each_way_to_link_an_event_is_a_rule_and_keeps_its_gap():
    made = r.compile_norm("N", NORM, links([option(SENT, gap="nội dung"), option(ONLINE)], [option(DONE)]))
    assert [x.needed for x in made] == [((SENT,),), ((ONLINE,),)]
    assert [x.gaps for x in made] == [("nội dung",), ()]


def test_a_broken_engine_would_fail_the_examples(monkeypatch):
    rule = r.compile_norm("N", NORM, links([option(SENT)], [option(DONE)]))[0]
    assert r.failures(rule) == []
    monkeypatch.setattr(r, "verdict", lambda rule, rows: YES)
    assert r.failures(rule)
