import pytest

from v5.graph import ACCEPT, ACT, CREATE, PENDING, SENT, TIME
from v5.tests.test_loop import event
from v52.controls import ARMS, github, infer, sql
from v401 import CODES


@pytest.fixture(scope="module")
def upstream():
    return github()


def trace():
    return [
        event(
            "A_Create Application",
            "start",
            1,
            **{"case:RequestedAmount": 100, "case:ApplicationType": "New credit"},
        ),
        event(
            CREATE,
            "o1",
            2,
            CreditScore=480,
            NumberOfTerms=12,
            MonthlyCost=5,
            Selected=True,
        ),
        event(
            CREATE,
            "o2",
            3,
            CreditScore=0,
            NumberOfTerms=0,
            MonthlyCost=0,
            Selected=False,
        ),
        event(SENT, "s", 4, "o1"),
        event(ACCEPT, "a", 5, "o2"),
        event(PENDING, "p", 6),
    ]


def test_full_scope_and_independent_controls(upstream):
    data = trace()
    before = [dict(x) for x in data]
    result = infer(data, upstream)
    assert data == before
    assert set(result["predictions"]) == set(ARMS)
    for row in result["predictions"].values():
        assert tuple(row) == CODES
    assert result["predictions"]["github"] == upstream(data)
    assert (
        result["predictions"]["kg_symbolic"]
        == result["predictions"]["kg_neuro_symbolic"]
    )
    assert result["cost"]["joint_cost"] <= result["cost"]["independent_cost"]


def test_owner_joins_and_typed_guards():
    scoped = sql(trace(), True)
    flat = sql(trace(), False)
    for code in ("R07", "R17", "R19"):
        assert scoped[code] == "VIOLATION" and flat[code] == "SATISFIED"
    assert scoped["R21"] == "VIOLATION"
    assert scoped["R20"] == "SATISFIED"
    assert scoped["R13"] == "INACTIVE"
    assert scoped["R03"] == "SATISFIED"
    assert (
        sql([event("A_Cancelled", "z", 3), event(CREATE, "o1", 1)], True)["R11"]
        == "VIOLATION"
    )


def test_no_time_and_unseen(upstream):
    data = trace()
    data[3][TIME] = None
    assert sql(data, True)["R18"] == "UNKNOWN"
    assert set(upstream(data)) == set(CODES)
    assert sql([event("A_Create Application", "x", 1)], True)["R20"] == "UNKNOWN"
    assert set(upstream([]).values()) == {"UNKNOWN"}
    assert set(sql([], True).values()) == {"INACTIVE"}
    assert infer([], upstream)["predictions"]["github"] == upstream([])


def test_git_input_is_blind(upstream):
    data = trace()
    data[1]["_position"] = 50
    out = infer(data, upstream)
    assert out["predictions"]["github"]["R20"] == "SATISFIED"
    assert data[1][ACT] == CREATE
