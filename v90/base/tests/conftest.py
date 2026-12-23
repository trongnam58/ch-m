"""Small synthetic cases. No dev or reserved data."""

import numpy as np
import pytest

from v90.core import sql as controls
from v90.core.graph import ACT, CASE, CREATE, LIFE, TIME

from .. import evaluate, facts, gate, rights

RES = "org:resource"


def event(n, act, day, who, offer=None, life="complete", **fields):
    return {
        CASE: "Application_1",
        "EventID": f"E{n}",
        ACT: act,
        TIME: f"2016-01-{day:02}T09:00:00+00:00",
        LIFE: life,
        RES: who,
        "OfferID": offer,
        "case:ApplicationType": "New credit",
        "case:LoanGoal": "Car",
        "case:RequestedAmount": 9000.0,
        **fields,
    }


def raw(case="Application_1", **changed):
    """One ordinary case as the loader gives it: two people, one accepted offer."""
    values = {
        "OfferedAmount": 9000.0,
        "MonthlyCost": 210.0,
        "NumberOfTerms": 48.0,
        "CreditScore": 900.0,
        "Selected": True,
        "FirstWithdrawalAmount": 9000.0,
        **changed,
    }
    rows = [
        event(1, "A_Create Application", 1, "User_1"),
        event(2, "A_Concept", 2, "User_2"),
        event(3, "A_Accepted", 3, "User_2"),
        event(4, CREATE, 4, "User_2", **values),
        event(5, "O_Created", 5, "User_2", "E4"),
        event(6, "O_Sent (mail and online)", 6, "User_2", "E4"),
        event(7, "W_Call after offers", 7, "User_2"),
        event(8, "A_Validating", 9, "User_3"),
        event(9, "O_Returned", 9, "User_3", "E4"),
        event(10, "O_Accepted", 12, "User_3", "E4"),
        event(11, "A_Pending", 12, "User_3"),
    ]
    return [{**r, CASE: case, "_position": i} for i, r in enumerate(rows)]


def loan():
    return controls.visible(raw())


@pytest.fixture
def rows():
    return loan()


@pytest.fixture(scope="session")
def small():
    """A synthetic cohort of twelve cases; every third one breaks R21 with a monthly cost of zero."""
    names = [f"Application_{i}" for i in range(12)]
    logs = {c: raw(c, MonthlyCost=210.0 if i % 3 else 0.0) for i, c in enumerate(names)}
    clean = facts.visible(logs)
    policy = rights.approve(rights.propose(clean, roles=2))
    models = {c: [facts.mined(clean)] for c in clean}
    return facts.World(logs, clean, facts.reference(clean), models, policy, "smoke")


def flat_gate(cut):
    """Gives every statement one chance in three, so `cut` alone releases all or nothing."""
    cuts = {f"{v}|{s}": cut for v in ("whole", "limited") for s in ("decides", "inactive")}
    return gate.Gate({"one": 0}, np.zeros((1, 3)), dict.fromkeys(evaluate.BUDGETS, cuts), gate.BUDGET)
