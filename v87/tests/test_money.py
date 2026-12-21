from copy import deepcopy
from dataclasses import replace

import pytest

from v5.graph import CASE
from v55 import policy
from v87 import finance, synthetic, workflow


def run(rows, records, links):
    return workflow.inspect(
        rows,
        now=1,
        records=records,
        receipts=links,
        registry=synthetic.REGISTRY,
        trusted=tuple(records + links).__contains__,
    )


def test_repeatable_mock_register():
    results = synthetic.benchmark()
    assert len(results) == 14
    assert results["money_after_link"] == "corroborated"
    assert results["money_before_link"] == "unresolved_rule"
    assert results["same_family"] == "source_required"
    assert results["disagree_before_link"] == "conflict"


def test_financial_closure_requires_link_and_does_not_change_log():
    rows = synthetic.example()
    original = deepcopy(rows)
    records, links = synthetic.documents(rows)
    before = run(rows, records, [])
    after = run(rows, list(reversed(records)), links)
    assert rows == original
    assert before["source_queue"] == {"R14": ["offer_register"]}
    assert "R14" in before["exceptions"]
    assert not after["source_queue"] and "R14" not in after["exceptions"]
    assert after["decisions"]["R14"] == policy.YES
    assert after["decisions"]["R17"] == policy.UNK
    assert after["monetary"]["R21"]["fields"] == ["corroborated"] * 2
    assert not after["verified_export"]


@pytest.mark.parametrize(
    "bad",
    [
        {"value": float("inf")},
        {"value": True},
        {"value": float("nan")},
        {"revision": "other"},
        {"as_of_ns": 0},
        {"event": "alt"},
        {"case": "other"},
        {"purpose": "sale"},
        {"valid_until": 1},
        {"valid_from": 5},
        {"document": " "},
        {"source": "not-registered"},
        {"kind": "metadata"},
        {"currency": "XXX"},
    ],
)
def test_bad_record_rejected(bad):
    rows = synthetic.example()
    records, links = synthetic.documents(rows)
    i = next(
        i for i, r in enumerate(records) if r.rule == "R14" and r.kind == "external"
    )
    records[i] = replace(records[i], **bad)
    with pytest.raises(ValueError):
        run(rows, records, links)


def test_conflicting_record_wins_over_positive_even_if_first():
    rows = synthetic.example()
    records, links = synthetic.documents(rows)
    agree = next(r for r in records if r.rule == "R21" and r.kind == "external")
    bad = replace(agree, document="refutation", value=123)
    for ledger in ([*records, bad], [bad, *records]):
        r = run(rows, ledger, links)
        assert r["monetary"]["R21"]["state"] == "conflict"
        assert r["decisions"]["R21"] == policy.UNK
        assert "finance_conflict" in r["exceptions"]["R21"]
        assert "R21" in r["source_queue"]


def test_missing_second_offer_cannot_close_R21():
    rows = synthetic.example()
    records, links = synthetic.documents(rows)
    r = run(rows, [f for f in records if f.event != "alt"], links)
    assert r["monetary"]["R21"]["state"] == "source_required"
    assert set(r["source_queue"]) == {"R21"}


def test_metadata_disagreement():
    rows = synthetic.example()
    records, links = synthetic.documents(rows)
    other = replace(records[0], currency="GBP", document="another")
    r = run(rows, records + [other], links)
    assert r["monetary"]["R20"]["state"] == "conflict"
    assert r["decisions"]["R20"] == policy.UNK


def test_no_self_authorization_or_repeated_record():
    rows = synthetic.example()
    records, links = synthetic.documents(rows)
    with pytest.raises(ValueError):
        workflow.inspect(rows, now=1, records=records, registry=synthetic.REGISTRY)
    with pytest.raises(ValueError):
        run(rows, records + [records[0]], links)
    with pytest.raises(ValueError):
        run(
            rows,
            records,
            [replace(links[0], request=replace(links[0].request, owner="alt"))],
        )


def test_batch_rejects_unassigned_and_reused_cases():
    rows = synthetic.example()
    records, links = synthetic.documents(rows)
    other = [dict(row, **{CASE: "OTHER"}) for row in rows]
    args = {
        "now": 1,
        "records": records,
        "receipts": links,
        "registry": synthetic.REGISTRY,
        "trusted": tuple(records + links).__contains__,
    }
    r = workflow.audit_batch({"SYNTHETIC": rows, "OTHER": other}, **args)
    assert not r["SYNTHETIC"]["source_queue"]
    assert set(r["OTHER"]["source_queue"]) == set(finance.FIELDS)
    with pytest.raises(ValueError):
        workflow.audit_batch({"OTHER": other}, **args)
    with pytest.raises(ValueError):
        workflow.audit_batch({"SYNTHETIC": other}, now=1)


def test_optimize_whole_cases_and_finance_separately():
    def sample(keys, manual):
        return {
            "monetary": {k: {"state": "source_required"} for k in keys},
            "source_queue": dict.fromkeys(keys),
            "exceptions": manual,
        }

    items = [
        sample(["R20", "R21"], False),
        sample(["R14"], True),
        sample(["R14"], True),
    ]
    prices = dict.fromkeys(finance.FIELDS, 1)
    all_plans = finance.plans(items, prices=prices, budget=3)
    assert len(all_plans) == 8 and all_plans[0]["potential_finance_cases"] == 3
    best = finance.cheapest_clearance(all_plans)
    assert best["cost"] == 2 and best["rules"] == ["R20", "R21"]
    assert best["potential_cases_without_work"] == 1
    limited = finance.plans(items, prices=prices, budget=1)
    assert limited[0]["rules"] == ["R14"]
    assert finance.cheapest_clearance(limited)["cost"] == 0
    with pytest.raises(ValueError):
        finance.portfolio([], prices={"R12": 1}, budget=1)
    with pytest.raises(ValueError):
        finance.portfolio([], prices=prices, budget=True)
