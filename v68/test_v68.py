"""Development cases only. No added, perturbed or relabeled event sequences."""
from dataclasses import replace
from itertools import product
from unittest.mock import patch

import pytest

from v5.graph import CASE, CREATE, PENDING, catalog
from v60.policy import Grant
from v66.bounds import GAP, POS, NEG, Projection
from .evidence import Budget, cover, certificate, support
from .policy import classify
from .service import summary


@pytest.fixture(scope="module")
def dev():
    from v66.run import read
    return read(dev=True)


def infer(q, rows=None):
    return classify(q["events"] if rows is None else rows, q["rule_id"],
                    q["retrieved_chunk"].get("text", ""))


def test_distinct_paths_agree_with_product():
    # Abstract index domains only, including a non-greedy solution.
    choices = [[(0, 3), (1, 3)], [(0, 4), (0, 5)], [(1, 6), (2, 6)]]
    for n in range(1, 4):
        for parts in product(choices, repeat=n):
            valid = [x for x in product(*parts)
                     if len({i for path in x for i in path}) == 2 * n]
            result = cover(parts, Budget())
            assert (result is not None) == bool(valid)
            if result:
                assert result in valid
    assert cover([], Budget()) is None
    assert cover([[]], Budget()) is None


def test_zero_search_has_no_authority(dev):
    for q in dev:
        a = infer(q)
        if a.basis.reason == "disjoint_case_paths":
            result = support(Projection(q["events"]), catalog()[q["rule_id"]], limit=0)
            assert result.label == GAP and result.reason == "search_limit"


def test_no_closed_inventory_dependency(dev):
    with patch("v67.matching.Inventory.worlds", side_effect=AssertionError("closed inventory")), \
         patch("v67.policy.classify", side_effect=AssertionError("comparator")):
        for q in dev:
            a = infer(q)
            if a.upgraded:
                assert a.previous == GAP and a.basis.paths and a.proof.label == GAP


def test_order_invariant_and_distinct(dev):
    for q in dev:
        a = infer(q)
        b = infer(q, q["events"][::-1])
        assert (a.prediction, a.basis.reason, a.proof.label) == (b.prediction, b.basis.reason, b.proof.label)
        for finding in (a.basis, a.proof):
            used = [i for p in finding.paths for i in p]
            assert len(set(used)) == len(used)
            assert all(0 <= i < len(q["events"]) for i in used)


def test_no_rule_key_or_case_id_as_feature(dev):
    for q in dev:
        rule = catalog().get(q["rule_id"])
        if rule:
            t = Projection(q["events"])
            anon = replace(rule, key="ignored")
            assert support(t, rule) == support(t, anon)
            assert certificate(t, rule) == certificate(t, anon)


def test_absent_creation_cannot_prove_failure(dev):
    count = 0
    for q in dev:
        r = catalog().get(q["rule_id"])
        t = Projection(q["events"])
        if r and r.a == CREATE and r.b == PENDING and t.by[PENDING] and not t.by[CREATE]:
            count += 1
            assert support(t, r).label == GAP
            assert infer(q).prediction == infer(q).proof.label == GAP
    assert count


def test_positive_proof_requires_monotone_witness(dev):
    for q in dev:
        a = infer(q)
        r = catalog().get(q["rule_id"])
        if a.proof.label == POS:
            assert r.template == "Existence" and r.a != CREATE
        if a.proof.label == NEG:
            assert r.template.startswith("Not ")
        if not r or r.template in {"Precedence", "Response", "Chain Precedence", "Chain Response"}:
            assert a.proof.label == GAP
        if a.proof.label != GAP:
            assert a.proof.paths and a.prediction == a.proof.label


def test_projection_offsets_remain_private(dev):
    for q in dev:
        rows = q["events"]
        grant = Grant(rows[0][CASE], "auditor", "audit", True, False, False,
                      frozenset(map(str, range(len(rows)))))
        assert summary(rows, grant, q["rule_id"]) == {"kind": "withheld"}
