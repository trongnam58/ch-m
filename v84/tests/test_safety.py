import json
from dataclasses import replace
from itertools import product

import pytest

from v80.core import Case
from v82.samples import row
from v84.benchmark import families, sequence
from v84.cqe import DENY, Choices, choose, encode, preserves
from v84.evidence import covers, paths
from v84.legal import Context, scope
from v84.service import Ledger, Scenario, Session

from .test_release import audience, fixture, pair


@pytest.mark.parametrize("secret", list(product("01", repeat=3)))
def test_optimization_matches_brute_force(secret):
    if len(set(secret)) < 2:
        return
    a, b, c = (
        encode({"kind": "exact", "evidence": list(x)}) for x in ("a", "b", "xyz")
    )
    x, y = (encode({"kind": "status", "status": k}) for k in "xy")
    for domains in (
        ((a, c), (b, c), (a, b)),
        ((a,), (b,), (b,)),
        ((a,), (), (a, b)),
        ((), (), ()),
    ):
        menus = tuple(
            Choices(label, domain)
            for label, domain in zip((x, y, x), domains, strict=True)
        )
        out = choose(menus, secret, "history")

        def utility(r):
            items = [json.loads(v) for v in r]
            return (
                sum(i["kind"] == "exact" for i in items),
                sum(i["kind"] != "withheld" for i in items),
                -sum(len(i.get("evidence", ())) for i in items),
            )

        allowed = [(*m.exact, m.status, DENY) for m in menus]
        good = [
            combo
            for combo in product(*allowed)
            if {val for val, s in zip(combo, secret, strict=True) if s == "0"}
            == {val for val, s in zip(combo, secret, strict=True) if s == "1"}
        ]
        assert out in good and utility(out) == max(map(utility, good))
        assert preserves(out, secret)
        assert choose(menus, secret, "history", budget=0) == (DENY,) * 3


def test_nonlocal_shared_cover():
    a, b, c = (
        encode({"kind": "exact", "evidence": list(x)}) for x in ("a", "b", "xyz")
    )
    assert choose(
        [Choices(DENY, (a, c)), Choices(DENY, (b, c))], ["0", "1"], "strict"
    ) == (c, c)
    assert choose([Choices(a)], ["protected"], "permitted") == (DENY,)
    with pytest.raises(ValueError):
        choose([], [], "strict")


@pytest.mark.parametrize("mode", ["history", "strict"])
def test_public_api_matches_benchmark_for_every_world(mode):
    for f in families():
        replies = sequence(f, mode)
        for index in range(len(f.worlds)):
            pool = f.worlds[index:] + f.worlds[:index]
            s = Session(pool, replace(f.viewer, mode=mode), Ledger())
            assert [s.ask(*q) for q in f.queries] == replies[index], f.name


def test_no_self_review_bad_time_or_unknown_fields():
    a = audience(fixture())
    inputs = list(pair())
    inputs[0].rows[0]["org:resource"] = "actor"
    for change in (
        {"actor_ids": frozenset({"actor"})},
        {"valid_until": 1},
        {"valid_from": 2**60},
        {"fields": frozenset({"EventID"})},
        {"mode": "permitted"},
        {"mode": "random"},
        {"allow_context": 1},
    ):
        assert Session(inputs, replace(a, **change), Ledger()).ask("R21") == {
            "kind": "withheld"
        }
    assert (
        Session(inputs, replace(a, fields=frozenset()), Ledger()).ask("R21")["kind"]
        == "status"
    )
    ledger = Ledger()
    s = Session(inputs, a, ledger)
    assert s.ask("R21", "raw") == s.ask(None) == {"kind": "withheld"}
    assert ledger.db.execute("SELECT count(*) FROM audit").fetchone()[0] == 2
    ledger.close()
    assert s.ask("R21") == {"kind": "withheld"}


def test_context_binding():
    a = replace(audience(fixture(), "permitted"), allow_context=True)
    c = Context("SYNTHETIC", "creditor", True, True, True, True, False)
    s = Session([Scenario(fixture(), context=c)], a, Ledger())
    assert s.ask("R12")["policy"]["follow_up"] == "REVIEW_MISSING_FORM"
    invalid = Scenario(fixture(), context=replace(c, case="other"))
    assert Session([invalid], a, Ledger()).ask("R12") == {"kind": "withheld"}
    assert scope("R21", replace(c, article5=False))["follow_up"] == "OUTSIDE_PILOT"
    with pytest.raises(ValueError):
        replace(c, immediate_form="true")


def test_same_offer_and_time():
    items = [
        row("o", "O_Create Offer", 0),
        row("s", "O_Sent (mail and online)", 4, "o"),
    ]
    case = Case(items)
    assert covers(paths(case, "R09"), {"o", "s"}) == (("o", "s"),)
    for change in (
        {"OfferID": "other"},
        {"time:timestamp": items[0]["time:timestamp"]},
        {"lifecycle:transition": "start"},
    ):
        assert not paths(Case([items[0], items[1] | change]), "R09")
    assert not paths(Case(items + [items[1] | {"OfferID": "other"}]), "R09")


def test_existence_vs_all():
    items = [
        row("a", "A_Accepted", 0),
        row("o1", "O_Create Offer", 1, MonthlyCost=9),
        row("o2", "O_Create Offer", 2, MonthlyCost=19),
    ]
    case = Case(items)
    assert covers(paths(case, "R08"), {"a", "o2"}) == (("a", "o2"),)
    assert covers(paths(case, "R21"), {"o2"}) == ()
    assert covers(paths(case, "R21"), {"o1", "o2"}) == (("o1", "o2"),)


def test_predicate_grant_without_numeric_value():
    a = replace(
        audience(fixture()), fields=frozenset({"activity", "lifecycle", "predicate"})
    )
    packet = Session(pair(), a, Ledger()).ask("R21")
    assert packet["evidence"] == [
        {
            "ref": packet["evidence"][0]["ref"],
            "activity": "O_Create Offer",
            "lifecycle": "complete",
            "predicate": {
                "field": "MonthlyCost",
                "operator": ">",
                "threshold": 0,
                "holds": True,
            },
        }
    ]


@pytest.mark.parametrize("mode", ["strict", "history"])
def test_private_law_fact_does_not_remove_public_status(mode):
    f = next(f for f in families() if f.name == "secret_exception")
    out = sequence(f, mode)
    assert out[0] == out[1]
    assert out[0][0]["kind"] == "status"
    assert out[0][0]["policy"]["follow_up"] == "UNASSESSED"
