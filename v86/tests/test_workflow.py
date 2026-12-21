"""Synthetic checks for the offline operator, constraints and privacy projections."""

from dataclasses import replace
from itertools import combinations

import pytest

from v5.graph import LIFE
from v55 import policy
from v60.policy import Grant
from v80.core import Case
from v82.samples import fixture, row
from v84.service import Audience
from v85 import api
from v86 import acquisition, evidence, planning, workflow
from v86.__main__ import run


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def blocked(*args, **kwargs):
        pytest.fail("No model or credentials in v8.6")

    for name in ("api_key", "populate", "request"):
        monkeypatch.setattr(api, name, blocked)


def access(rows, *, full=True):
    g = Case(rows).graph
    codes = frozenset(g.rules)
    grant = Grant(g.case, "auditor", "audit", True, False, False, frozenset(g.ids))
    audience = Audience(
        "reviewer",
        grant,
        "permitted",
        codes,
        codes,
        frozenset({"activity", "lifecycle", "predicate"} if full else {"activity"}),
    )
    return workflow.Access(audience, full, frozenset({"work"}))


def model():
    return {"*": {k: 1 for s in acquisition.replay.SOURCES for k in (s, s + "_n")}}


def receipt(rows, register, *rules, **extra):
    g = Case(rows).graph
    return evidence.Receipt(
        g.case,
        g.revision,
        "registry",
        "doc",
        "audit",
        frozenset(rules),
        register,
        1,
        5,
        **extra,
    )


def test_private_link_cannot_resolve_other_rules():
    rows = [
        *fixture()[:-2],
        row(
            "o2", "O_Create Offer", 2, MonthlyCost=12, OfferedAmount=150, CreditScore=66
        ),
    ]
    rows[1]["Selected"] = True
    rows[-1]["Selected"] = False
    accepted = receipt(rows, "link_register", "R03", event="accept", owner="o")
    wider = replace(accepted, rules=frozenset({"R03", "R14", "R17", "R19"}))
    base = policy.assess(rows)["decisions"]
    narrow = workflow.inspect(
        rows, now=2, receipts=[accepted], trusted=lambda r: r == accepted
    )
    assert narrow["checked"]["decisions"] == base
    combined = workflow.inspect(
        rows, now=2, receipts=[wider], trusted=lambda r: r == wider
    )
    for k in ("R14", "R17", "R19"):
        assert base[k] == policy.UNK
        assert combined["checked"]["decisions"][k] == policy.YES
    assert any(
        t["source"] == "offer_register" and t["code"] == "R14"
        for t in combined["entries"]
    )
    assert combined["checked"]["legal_verdict"] is None
    with pytest.raises(ValueError):
        evidence.recheck(
            rows, [replace(accepted, owner="o2")], now=2, trusted=lambda _: True
        )


def test_scoped_coverage():
    rows = fixture()[:-2]
    rec = receipt(rows, "coverage", "R04")
    out = workflow.inspect(rows, receipts=[rec], trusted=lambda r: r == rec, now=1)
    assert out["checked"]["decisions"]["R04"] == policy.YES
    assert "R04" not in out["work"]["pairs"]
    assert policy.assess(rows)["decisions"]["R04"] == policy.UNK


@pytest.mark.parametrize(
    "change",
    [
        {"case": "other"},
        {"revision": "old"},
        {"document": ""},
        {"issuer": " "},
        {"purpose": "other"},
        {"rules": frozenset()},
        {"register": "model"},
        {"valid_from": 2},
        {"valid_until": 1},
        {"event": "invalid"},
    ],
)
def test_invalid_scope(change):
    rows = fixture()[:-2]
    doc = receipt(rows, "coverage", "R04")
    with pytest.raises(ValueError):
        evidence.recheck(rows, [replace(doc, **change)], now=1, trusted=lambda _: True)


def test_missing_call_needs_explicit_complete_negative_register():
    rows = [r for r in fixture()[:-2] if r["EventID"] != "call"]
    c = Case(rows)
    assert c.record["decisions"]["R12"] == policy.UNK
    t = c.record["pending"]["R12"]["tasks"][0]
    eid, when = evidence.call_window(c, t)
    rec = receipt(rows, "complete_call_absence", "R12", event=eid, interval_ns=when)
    assert (
        evidence.recheck(rows, [], now=1, trusted=lambda _: True)["decisions"]["R12"]
        == policy.UNK
    )
    for docs in (
        [replace(rec, event="app")],
        [replace(rec, interval_ns=(1, 2))],
        [rec, rec],
    ):
        with pytest.raises(ValueError):
            evidence.recheck(rows, docs, now=1, trusted=lambda _: True)
    with pytest.raises(ValueError):
        evidence.recheck(rows, [rec], now=1, trusted=lambda _: 1)
    result = workflow.inspect(rows, receipts=[rec], trusted=lambda r: r == rec, now=1)
    assert result["checked"]["decisions"]["R12"] == policy.NO
    assert result["checked"]["legal_verdict"] is None
    with pytest.raises(ValueError):
        evidence.recheck(fixture()[:-2], [rec], now=1, trusted=lambda _: True)


@pytest.mark.parametrize(
    "field,idx,v1,v2", [("CreditScore", 1, 0, None), (LIFE, 4, "start", "suspend")]
)
def test_restricted_view_preserves_contents_length_and_order(field, idx, v1, v2):
    rows = fixture()[:-2]
    grant = access(rows, full=False)
    rows[idx][field] = v1
    a = workflow.present(rows, grant, now=1, budget=100)
    rows[idx][field] = v2
    b = workflow.present(rows, grant, now=1, budget=0)
    assert a == b and a["kind"] == "checklist" and len(a["rules"]) == 22
    assert workflow.level(rows, replace(grant, derived=True), 1) is None


def test_internal_worklist_has_no_identifiers_and_checks_actor_and_expiry():
    rows = fixture()[:-2]
    a = access(rows)
    v = a.audience
    view = workflow.present(rows, a, now=1, budget=100)
    assert view["cards"] and view["remaining_tasks"] == 0
    assert "SYNTHETIC" not in str(view) and "revision" not in str(view)
    for g in (
        replace(v.grant, revoked=True),
        replace(v.grant, assigned=False),
        replace(v.grant, acted=True),
        replace(v.grant, events=frozenset()),
    ):
        assert workflow.level(rows, replace(a, audience=replace(v, grant=g)), 1) is None
    assert (
        workflow.level(rows, replace(a, audience=replace(v, valid_until=1)), 1) is None
    )
    rows[0]["org:resource"] = v.subject
    assert workflow.present(rows, a, now=1, budget=100) == {"kind": "withheld"}


def test_delivery_replays_verified_events_and_rechecks_access():
    original = fixture()[:-2]
    rows = [r for r in original if r["EventID"] != "call"]
    g = Case(rows).graph
    returned = acquisition.Delivery(
        g.case, g.revision, "work", "archive/1", "audit", 0, 10, (original[4],)
    )

    def request(a, payload, ok=True):
        return workflow.assist(
            rows,
            a,
            model(),
            now=1,
            budget=20,
            attempted=set(),
            fetch=lambda *_: payload,
            trusted=lambda r: ok,
            prices={"work": 1},
        )

    result = request(access(original), returned)
    assert result["status"] == "received" and result["spent"] == 1
    assert result["decisions"] == policy.assess(original)["decisions"]
    assert (
        result["decisions"]["R12"] == policy.YES and "R12" in result["review_changes"]
    )
    assert result["public"]["requires_reconciliation"] == result["review_changes"]
    assert request(access(rows), returned)["public"] == {"kind": "withheld"}
    assert request(access(rows, full=False), returned)["spent"] == 0
    for item in (
        None,
        replace(returned, revision="old"),
        replace(returned, valid_until=1),
        replace(returned, rows=(original[0],)),
        replace(returned, rows=(original[4],) * 2),
        replace(returned, rows=(dict(original[4], EventID="app"),)),
    ):
        invalid = request(access(rows), item)
        assert (
            invalid["spent"] == 1
            and invalid["rows"] == rows
            and invalid["status"] != "received"
        )
    assert request(access(rows), returned, False)["status"] == "rejected"
    assert (
        acquisition.recommend(
            rows, model(), prices={"work": 1}, remaining=1, attempted={"work"}
        )
        is None
    )
    assert acquisition.recommend(rows, model(), prices={"work": 2}, remaining=1) is None
    assert acquisition.recommend(rows, model(), prices={}, remaining=10) is None


def test_no_retry_after_timeout():
    def timeout(*_):
        raise TimeoutError

    rows = fixture()[:-2]
    result = acquisition.acquire(
        rows,
        model(),
        now=1,
        prices={"work": 2},
        remaining=2,
        attempted=set(),
        fetch=timeout,
        trusted=lambda _: False,
    )
    assert (
        result["status"] == "unavailable"
        and result["spent"] == 2
        and result["attempted"] == {"work"}
    )


@pytest.mark.parametrize("goal", ["flags", "cases"])
def test_shared_task_paid_once_and_exact_budget(goal):
    work = {
        "a": {
            "flags": {"R01", "R02"},
            "pairs": {"R01": {"x", "y"}, "R02": {"x"}},
            "sources": {"x": "link_register", "y": "coverage"},
        }
    }
    paid, stats = planning.plan(
        work, budget=6, opening=2, prices={"coverage": 3}, goal=goal
    )
    assert (
        paid == {("a", "x"), ("a", "y")}
        and stats["spent"] == 6
        and stats["all_review"] == 1
    )
    paid, s = planning.plan(
        work, budget=5, opening=2, prices={"coverage": 3}, goal=goal
    )
    assert s["spent"] <= 5 and s["all_review"] == 0 and ("a", "y") not in paid


def test_optimization_matches_small_exhaustive_ceiling():
    work = {
        c: {
            "flags": {"R01", "R02"},
            "pairs": {"R01": {"x", "y"}, "R02": {"x"}},
            "sources": {"x": "s", "y": "t"},
        }
        for c in "abc"
    }
    for b in range(10):
        best = 0
        options = [(c, q) for c in work for q in ("x", "y")]
        for n in range(len(options) + 1):
            for group in combinations(options, n):
                if len({c for c, _ in group}) + n <= b:
                    best = max(
                        best,
                        sum(
                            all((c, q) in group for q in queries)
                            for c in work
                            for queries in work[c]["pairs"].values()
                        ),
                    )
        _, s = planning.plan(work, budget=b, opening=1)
        assert s["flags"] == best and s["spent"] <= b


@pytest.mark.parametrize(
    "args",
    [
        ["heldout"],
        ["d4"],
        ["dev", "--confirm-api"],
        ["review"],
        ["verify", "--budget", "8"],
    ],
)
def test_cli_denies_other_inputs(args):
    with pytest.raises(SystemExit):
        run(args)
