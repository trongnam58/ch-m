"""Small technical counterexamples. Expectations are authored fixtures, never empirical gold."""

from v5.graph import ACT, CASE, CREATE, CREATED, LIFE, SENT, TIME
from v52.controls import NO, UNK, YES

from .policy import AMOUNT, APP, CONFLICT, assess


def event(eid, act, day, owner=None, **attrs):
    fields = {
        CASE: "fixture",
        "EventID": eid,
        ACT: act,
        TIME: f"2020-01-{day:02}T00:00:00Z",
        LIFE: "complete",
    }
    if owner:
        fields["OfferID"] = owner
    return fields | attrs


def cases():
    app = event("app", APP, 1, **{AMOUNT: 100})
    create = event(
        "offer", CREATE, 2, MonthlyCost=1, OfferedAmount=100, NumberOfTerms=12
    )
    created = event("issued", CREATED, 3, "offer")
    sent = event("sent", SENT, 4, "offer")
    call = event("call", "W_Call after offers", 5)
    validate = event("val", "A_Validating", 6)
    base = [app, create, created]
    yield (
        "R02",
        "denied_then_pending",
        [event("d", "A_Denied", 1), event("p", "A_Pending", 2)],
        NO,
    )
    yield (
        "R10",
        "cancelled_and_pending",
        [event("c", "A_Cancelled", 1), event("p", "A_Pending", 2)],
        NO,
    )
    yield "R12", "bounded_contact", [*base, sent, call, validate], YES
    yield (
        "R12",
        "pre_application",
        [*base, sent, call | {TIME: "2010-01-01T00:00:00Z"}, validate],
        CONFLICT,
    )
    yield (
        "R12",
        "dispatch_later",
        [*base, call, validate, sent | {TIME: "2020-01-07T00:00:00Z"}],
        UNK,
    )
    yield "R12", "aborted", [*base, sent, call | {LIFE: "ate_abort"}, validate], UNK
    yield "R15", "orphan_dispatch", [sent, event("c", "A_Cancelled", 6)], UNK
    yield "R15", "exact_boundary", [*base, sent, event("c", "A_Cancelled", 18)], YES
    yield "R15", "late", [*base, sent, event("c", "A_Cancelled", 19)], UNK
    yield (
        "R20",
        "inconsistent_total",
        [app, event("c", "A_Concept", 2, **{AMOUNT: 0})],
        CONFLICT,
    )
    yield "R20", "no_confirmed_amount", [app | {AMOUNT: 0}], UNK
    yield (
        "R21",
        "mixed_monthly_costs",
        [create, event("other", CREATE, 3, MonthlyCost=0, OfferedAmount=50)],
        NO,
    )
    yield (
        "R21",
        "joint_anomaly",
        [create | {"MonthlyCost": 0, "OfferedAmount": 0}],
        CONFLICT,
    )
    yield "R18", "failed_terms", [app, create | {"NumberOfTerms": 0}, created, sent], NO


def run():
    result = []
    for code, name, rows, expected in cases():
        actual = assess(rows)["decisions"][code]
        if expected != actual:
            raise ValueError(f"Counterexample failed {name}: {actual}")
        result.append(
            {"case": name, "rule": code, "expected": expected, "actual": actual}
        )
    return result
