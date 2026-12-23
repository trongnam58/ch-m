import hashlib
from collections import Counter
from pathlib import Path

import pandas as pd
import pytest

pytest.importorskip("pm4py")

from research.second_check import compare, second
from research.second_check.second import CREATE, NA, NO, SENT, YES, A, C, L, T

FIRST_RUN = "72945cbd6f0778cc1d277ee871d30b8676840bdc6b13a8a7a3141c979028e9c0"
ONE, TWO = {"OfferID": "O1"}, {"OfferID": "O2"}


def made(name, **change):
    good = {
        "CreditScore": 500.0,
        "OfferedAmount": 1.0,
        "MonthlyCost": 1.0,
        "NumberOfTerms": 1.0,
        "Selected": True,
    }
    return {"EventID": name} | good | change


def log(*events):
    empty = dict.fromkeys(
        ["OfferID", "OfferedAmount", "CreditScore", "Selected", "NumberOfTerms", "MonthlyCost"]
    )
    start = pd.Timestamp("2016-01-01 12:00", tz="UTC")
    return [
        {C: "c", A: act, T: (start + pd.Timedelta(days=day)).isoformat(), L: "complete", "EventID": f"e{i}"}
        | empty
        | {"case:ApplicationType": "New credit", "case:RequestedAmount": 100.0}
        | (more[0] if more else {})
        for i, (act, day, *more) in enumerate(events)
    ]


def test_the_checker_is_the_one_of_the_first_run():
    text = Path(second.__file__).read_bytes().replace(b"\r\n", b"\n")
    assert hashlib.sha256(text).hexdigest() == FIRST_RUN


ZERO = {"CreditScore": 0.0}
CASES = [
    ("R15", [(CREATE, 0, made("O1")), (SENT, 1, ONE), ("A_Cancelled", 14.9)], YES),
    ("R15", [(SENT, 1, ONE), ("A_Cancelled", 20)], NO),
    ("R16", [(SENT, 0, ONE), (SENT, 25, TWO), ("O_Cancelled", 31, ONE)], NO),
    ("R16", [(SENT, 0, ONE), ("O_Cancelled", 29, ONE)], YES),
    ("R07", [(SENT, 0, TWO), ("O_Accepted", 1, ONE)], NO),
    ("R07", [(SENT, 0, ONE), ("O_Accepted", 1, ONE)], YES),
    ("R07", [(SENT, 0, ONE)], NA),
    ("R05", [("O_Created", 0, ONE), ("O_Created", 0.1, TWO), (SENT, 1, ONE)], NO),
    ("R17", [(CREATE, 0, made("O1", **ZERO)), ("A_Pending", 1)], NO),
    ("R17", [(CREATE, 0, made("O1", **ZERO)), (CREATE, 0.5, made("O2")), ("A_Pending", 1)], YES),
    ("R11", [(CREATE, 0, made("O1")), ("O_Cancelled", 1, ONE), ("A_Cancelled", 2)], NA),
    ("R11", [(CREATE, 0, made("O1")), ("A_Cancelled", 2), ("O_Cancelled", 3, ONE)], YES),
    ("R22", [(CREATE, 0, made("O1")), ("A_Cancelled", 2), ("O_Cancelled", 40, ONE)], NO),
    ("R12", [("A_Validating", 0), ("W_Call after offers", 1)], NO),
    ("R02", [("A_Pending", 0), ("A_Denied", 1)], YES),
    ("R06", [("A_Pending", 0), ("O_Refused", 1, ONE)], YES),
    ("R20", [("A_Create Application", 0, {"case:RequestedAmount": 0.0})], NO),
]


@pytest.mark.parametrize("rule, events, want", CASES)
def test_boundary_cases_written_before_the_first_run(rule, events, want):
    assert second.judge(compare.frame(log(*events)))[rule] == want


def test_agreement_leaves_out_what_the_sql_does_not_decide():
    found = {"R01": Counter({(YES, NA): 2, (NO, NO): 3, (NO, YES): 1, (NA, NO): 1, ("UNKNOWN", NO): 5})}
    got = compare.summary(found)
    assert got == {"pairs": 7, "same": 5, "violations": 4, "both": 3, "extra": 1, "no SQL verdict": 5}


def test_altered_copies_are_repeatable_and_leave_the_log_alone():
    rows = log(
        ("A_Create Application", 0),
        (CREATE, 1, made("O1")),
        *((a, 2 + i, ONE) for i, a in enumerate(sorted(compare.ACTS))),
    )
    before = [dict(r) for r in rows]
    first, again = (list(compare.copies({"c": rows}, 20)) for _ in range(2))
    assert first == again and rows == before and any(r != rows for r in first)
    assert compare.pairs(first[:2]).keys() == second.judge(compare.frame(rows)).keys()
