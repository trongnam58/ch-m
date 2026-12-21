import json
from dataclasses import replace
from itertools import product

import pytest

from v60.policy import Grant
from v82.samples import fixture as conflicting
from v84.evidence import Limit, covers
from v84.legal import Context, scope
from v84.service import Audience, Ledger, Scenario, Session


def fixture():
    return [e for e in conflicting() if e["EventID"] != "cancel"]


def audience(rows, mode="strict"):
    return Audience(
        "P001",
        Grant(
            "SYNTHETIC",
            "auditor",
            "audit",
            True,
            False,
            False,
            frozenset(e["EventID"] for e in rows if e["EventID"] != "call"),
        ),
        mode,
        frozenset({"R12", "R15", "R21", "R08"}),
        frozenset({"R12", "R15", "R21", "R08"}),
    )


def pair():
    rows = fixture()
    return (
        Scenario(rows, "yes"),
        Scenario([r for r in rows if r["EventID"] != "call"], "no"),
    )


def test_global_cover_and_limit():
    groups = ((("a",), ("b", "c")), (("b", "c"),))
    assert covers(groups, set("abc"))[0] == ("b", "c")
    assert not covers(groups, {"b"})
    with pytest.raises(Limit):
        covers(((("a",), ("b",)),), set("ab"), limit=1)


def test_strict_and_explicit_status():
    worlds = pair()
    a = audience(fixture())
    for order in (worlds, worlds[::-1]):
        s = Session(order, a, Ledger())
        assert s.ask("R12") == {"kind": "withheld"}
        assert s.ask("R21")["kind"] == "exact"
    s = Session([Scenario(fixture())], replace(a, mode="permitted"), Ledger())
    assert s.ask("R12")["kind"] == "status"
    assert s.ask("R12")["status"] == "SATISFIED"


def test_history_survives_reopening(tmp_path):
    worlds = []
    for call, cost in product((True, False), repeat=2):
        rows = [e for e in fixture() if call or e["EventID"] != "call"]
        rows[1]["MonthlyCost"] = 10 if cost else 0
        worlds.append(Scenario(rows, str(call == cost)))
    a = audience(fixture(), "history")
    ledger = Ledger(tmp_path / "private.db")
    s = Session(worlds, a, ledger)
    assert s.ask("R12", "status")["kind"] == "status"
    t = Session(worlds, a, Ledger(tmp_path / "private.db"))
    assert t.ask("R21") == {"kind": "withheld"}
    assert t.ask("R12", "status")["kind"] == "status"
    assert Session(worlds, a, Ledger()).ask("R21")["kind"] == "exact"
    assert Session(worlds, replace(a, mode="permitted"), ledger).ask("R21") == {
        "kind": "withheld"
    }


def test_binding_and_denial():
    a = audience(fixture())
    for changes in (
        {"case": "other"},
        {"acted": True},
        {"revoked": True},
        {"assigned": False},
        {"purpose": "status"},
        {"role": "operator"},
    ):
        assert Session(
            pair(), replace(a, grant=replace(a.grant, **changes)), Ledger()
        ).ask("R21") == {"kind": "withheld"}
    assert Session(pair()[:1], a, Ledger()).ask("R21") == {"kind": "withheld"}
    assert Session(pair(), a, Ledger()).ask("R19") == {"kind": "withheld"}


def test_non_public_fields():
    a = audience(fixture())
    ans = Session(pair(), a, Ledger()).ask("R21")
    assert ans["kind"] == "exact"
    assert all(
        x not in json.dumps(ans)
        for x in (
            "MonthlyCost",
            "SYNTHETIC",
            "EventID",
            "P001",
            "OfferID",
            "CreditScore",
        )
    )


def test_scope():
    c = Context("SYNTHETIC", "creditor", True, True, True, True, False)
    assert scope("R12", c)["follow_up"] == "REVIEW_MISSING_FORM"
    assert scope("R12", c, "sql") == scope("R12", c)
    assert "Art5(3)" in scope("R12", c)["sources"]
    assert (
        scope("R12", replace(c, party="ancillary_supplier"))["follow_up"]
        == "EXEMPT_SUPPLIER"
    )
    assert scope("R12", replace(c, immediate_form=None))["follow_up"] == "NEED_EVIDENCE"
    assert scope("R12", None)["follow_up"] == "UNASSESSED"
