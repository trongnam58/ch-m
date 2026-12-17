from dataclasses import replace
from itertools import permutations

import pandas as pd
import pytest

from src.kg import loan_workflow as wf
from src.loan_v3 import d4
from v37 import policy, screen
from v37.evidence import requests

from .test_regressions import decision, event


def panel(events, k, **kw):
    return next(
        row for row in screen.rows(pd.DataFrame(events), **kw) if row["rule_id"] == k
    )


@pytest.mark.parametrize("code", list(policy.catalog()))
@pytest.mark.parametrize("channel", wf.CHANNELS)
def test_declared_contract_against_complete_oracle(code, channel):
    rule = policy.catalog()[code]
    a, b = event(rule.a, 0), event(rule.b or "other", 1)
    if rule.guard:
        field, op, value = rule.guard
        a[field] = 1 if op == ">" else value
    if rule.template == "Existence":
        passing, failing = [a], [dict(a, **{field: 0})]
    elif rule.template.startswith("Not "):
        passing, failing = [b] if rule.template == "Not Precedence" else [a], [a, b]
    else:
        passing, failing = [a, b], [b] if rule.template.endswith("Precedence") else [a]
    for events, label in [(passing, "ENTAILED"), (failing, "CONTRADICTED")]:
        assert policy.reference(rule, events, True, channel) == label
        observed = panel(events, code)[channel]
        assert observed["label"] == label and observed["active"]
        assert observed["triggers"] == len(observed["evidence"])
    if rule.template != "Existence":
        assert panel([event("none")], code)[channel]["open_world"] == "NOT_ACTIVATED"


@pytest.mark.parametrize("key", ["R03", "R04", "R15", "R16", "R22"])
def test_utc_and_deadline(key):
    rule = policy.catalog()[key]
    a, b = event(rule.a, 0), event(rule.b, 2)
    middle = event("unrelated")
    middle[wf.TIME] = "2025-01-01T01:01:00+01:00"
    if rule.days:
        b[wf.TIME] = f"2025-01-{1 + rule.days:02}T00:00:00Z"
        assert decision([a, b], key)["label"] == "ENTAILED"
        b[wf.TIME] = f"2025-01-{1 + rule.days:02}T00:00:01Z"
    for rows in permutations([a, b, middle]):
        assert (
            policy.reference(rule, rows, True)
            == decision(rows, key)["label"]
            == "CONTRADICTED"
        )


def test_refuses_incomplete_or_undeclared_oracle():
    rule = policy.catalog()["R12"]
    for r, events in [
        (replace(rule, a="bad"), [event("other")]),
        (rule, [event(rule.a, state=None)]),
        (rule, [event(rule.a), event(rule.b)]),
    ]:
        with pytest.raises(ValueError):
            policy.reference(r, events, True)


def test_conflict_duplicate_link_source_and_identity():
    x = event(d4.CREATE, EventID="x", NumberOfTerms=10)
    y = event(d4.CREATE, EventID="y", NumberOfTerms=0)
    b = event(wf.SENT, 1, EventID="send", OfferID="y")

    def check(*rows):
        return panel(rows, "R18")["same_offer"][wf.CHANNELS[0]]

    assert decision([x, y, b], "R18")["reason"] == "SATISFIED"
    assert check(x, y, b)["reason"] == "VIOLATION"
    assert check(x, b)["reason"] == "UNLINKED"
    assert check(x, y, dict(b, OfferID=None))["reason"] == "IDENTITY_UNKNOWN"
    assert (
        check(x, y, dict(b, **{d4.LIFE: "schedule"}))["reason"] == "LIFECYCLE_UNKNOWN"
    )
    assert check(x, y, dict(y, NumberOfTerms=1), b)["reason"] == "CONFLICT"
    result = check(x, y, y, b)
    assert result["reason"] == "VIOLATION"
    assert result["evidence"][0]["anchor"]["source_row"] == 3
    assert check(x, x, dict(b, OfferID="x"))["witnesses"][0]["duplicate_rows"] == [1]
    with pytest.raises(ValueError, match="Mixed source"):
        check(dict(x, version="1"), dict(b, version="2"))


def test_multiple_anchors_and_ambiguity():
    x = event(d4.CREATE, CreditScore=None)
    b = event("A_Pending", 1)
    rows = [x, b, event(d4.CREATE, 2, CreditScore=10), event("A_Pending", 3)]
    r = decision(rows, "R17")
    assert r["active"] and r["triggers"] == 2
    assert [o["observed"] for o in r["evidence"]] == ["VALUE_UNAVAILABLE", "SATISFIED"]
    assert (
        decision([dict(x, CreditScore=10), event("A_Pending")], "R17")["reason"]
        == "TIME_UNKNOWN"
    )
    assert decision([event("A_Create Application")], "R13")["activation"] == "UNKNOWN"
    assert (
        decision([event("O_Accepted"), event("A_Pending")], "R03")["label"]
        == "BASELESS"
    )
    assert (
        decision(
            [event("O_Accepted"), event("unrelated", 1), event("A_Pending", 1)], "R03"
        )["label"]
        == "BASELESS"
    )


def test_immutable_proof_and_ranked_minimal_requests():
    rows = [event("W_Call after offers", state="schedule"), event("A_Validating", 1)]
    x = panel(rows, "R12", affinity={"contact_transcript": 1})
    y = panel(rows, "R12", affinity={"contact_record": 1})
    first, second = [screen.referral(v)["anchors"][0] for v in [x, y]]
    assert first["requests"][0]["tasks"] == ["contact_transcript"]
    assert second["requests"][0]["tasks"] == ["contact_content", "contact_record"]
    assert (
        x[wf.CHANNELS[0]]["open_world"] == y[wf.CHANNELS[0]]["open_world"] == "BASELESS"
    )
    assert not any(q["within_budget"] for q in requests(["identity", "contact"]))
    assert len(requests(["contact", "contact_content"])) == 2
    with pytest.raises(ValueError):
        requests(["contact"], {"contact_content": float("nan")})


def test_missing_application_or_channel():
    rows = list(screen.rows(pd.DataFrame([event("A_Concept")])))
    with pytest.raises(ValueError):
        screen.summary(rows, {"case-a": 1, "missing": 1})
    del rows[3]["either"]
    with pytest.raises(ValueError):
        screen.summary(rows)
