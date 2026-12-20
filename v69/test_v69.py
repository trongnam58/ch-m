"""Properties checked on the existing dev observations only."""
from dataclasses import replace

import pytest

from v5.graph import CASE, CREATE, catalog
from v60.policy import Grant
from v66.bounds import POS, NEG, GAP, Projection, guard, YES, NO
from v66.run import read
from v68.policy import classify as prior
from .policy import classify, fallback
from .proofs import certificate, fixed_guard_false, sensitivity
from .service import summary


@pytest.fixture(scope="module")
def dev():
    return read(dev=True)


def args(q):
    return q["events"], q["rule_id"], q["retrieved_chunk"].get("text", "")


def test_unchanged_predictions_and_proofs_are_retained(dev):
    for q in dev:
        a, b = prior(*args(q)), classify(*args(q))
        if a.prediction != GAP:
            assert a.prediction == b.prediction
        if a.proof.label != GAP:
            assert a.proof == b.strict
        if b.strict.label != GAP:
            assert b.fixed == b.strict
        if b.prediction != a.prediction:
            assert b.basis.paths and b.strict.label == GAP


def test_insertion_analysis_partitions_catalog(dev):
    for q in dev:
        t = Projection(q["events"])
        r = catalog().get(q["rule_id"])
        proof = certificate(t, r)
        plan = sensitivity(t, r, proof)
        if not r:
            assert plan.mechanism == "outside_catalog" and proof.label == GAP
        elif proof.label != GAP:
            assert plan.observed == proof.label and plan.upper_bound == 0
        else:
            assert {plan.observed, plan.alternative} == {POS, NEG}
            assert plan.upper_bound >= 1


def test_case_fields_need_explicit_assumption(dev):
    seen = set()
    for q in dev:
        a = classify(*args(q))
        if a.fixed != a.strict:
            r = catalog()[q["rule_id"]]
            assert a.strict.label == GAP and fixed_guard_false(q["events"], r.guard)
            assert a.fixed.label == (NEG if r.template == "Existence" else POS)
            seen.add(r.guard[0])
    assert seen == {"case:ApplicationType", "case:RequestedAmount"}


def test_fixed_contract_rejects_mixed_or_unrelated_values(dev):
    rule = catalog()["R13"]
    rows = [q["events"][0] for q in dev]
    assert not fixed_guard_false(rows, rule.guard)
    assert not fixed_guard_false([], rule.guard)
    assert not fixed_guard_false([rows[0]], ("MonthlyCost", ">", 0))


def test_different_cost_quantifiers_are_never_combined(dev):
    # Reuse observed creation rows from dev as logic checks, not labeled samples.
    rule = catalog()["R21"]
    checks = set()
    for q in dev:
        t = Projection(q["events"])
        values = {guard(t.rows[i], rule.guard) for i in t.by[CREATE]}
        universal = certificate(t, rule)
        existential = certificate(t, rule, catalog_cost=True)
        assert (universal.label == NEG) == (NO in values)
        assert (existential.label == POS) == (YES in values)
        checks |= values
    assert YES in checks


def test_proof_does_not_depend_on_rule_id_or_row_order(dev):
    for q in dev:
        rows, code, text = args(q)
        a, b = classify(rows, code, text), classify(rows[::-1], code, text)
        for key in ("strict", "fixed", "existential", "basis"):
            assert getattr(a, key).label == getattr(b, key).label
        r = catalog().get(code)
        if r:
            t = Projection(rows)
            assert certificate(t, replace(r, key="anonymous")) == a.strict
            assert fallback(t, r).label == fallback(t, replace(r, key="anonymous")).label


def test_time_support_is_local_and_never_a_certificate(dev):
    r = catalog()["R16"]
    applicable = 0
    for q in dev:
        t = Projection(q["events"])
        result = fallback(t, r)
        if result.label == POS:
            applicable += 1
            assert len(result.paths) == len(t.by[r.b])
            assert all(t.before(a, mid) == t.before(mid, b) == t.before(a, b, r.days) == YES
                       for a, mid, b in result.paths)
            assert certificate(t, r).label == GAP
    assert applicable


def test_no_private_witness_leaves_the_gate(dev):
    for q in dev:
        rows, code, text = args(q)
        grant = Grant(rows[0][CASE], "auditor", "audit", True, False, False,
                      frozenset(map(str, range(len(rows)))))
        assert summary(rows, grant, code, text) == {"kind": "withheld"}
