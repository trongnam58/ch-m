"""Counterexamples for changes of scope, missing events, ambiguous IDs and receipts."""

import sqlite3
from contextlib import closing
from dataclasses import replace

import pytest

from v5.graph import ACT, LIFE, ONLINE, TIME
from v55 import policy
from v80.core import Case
from v82.samples import fixture, row
from v87 import control, evidence, workflow
from v87.synthetic import example


def sample():
    rows = fixture()[:-2]
    rows[4][LIFE] = "start"
    return rows


def requests(rows, code):
    return [q for q in evidence.requests(Case(rows))[0] if q.rule == code]


def receipt(q):
    return evidence.Receipt(q, "register", "doc", 1, 2)


def apply(rows, docs):
    return workflow.inspect(
        rows, now=1, receipts=docs, trusted=tuple(docs).__contains__
    )


@pytest.mark.parametrize(
    "phase", ["schedule", "start", "resume", "suspend", "ate_abort"]
)
def test_negative_needs_complete_custodian_interval(phase):
    rows = sample()
    rows[4][LIFE] = phase
    (q,) = requests(rows, "R12")
    assert [k for k, _ in q.points] == ["app", "confirm"]
    before = apply(rows, [])
    assert before["decisions"]["R12"] == policy.UNK
    assert "R12" in before["exceptions"]
    after = apply(rows, [receipt(q)])
    assert after["decisions"]["R12"] == policy.NO
    assert "R12" not in after["exceptions"]
    assert set(after["decisions"].items()) - set(before["decisions"].items()) == {
        ("R12", policy.NO)
    }
    assert not after["verified_export"] and after["legal_verdict"] is None


@pytest.mark.parametrize(
    "defect",
    ["bad_lifecycle", "timestamp", "duplicate", "earlier", "boundary", "missing_offer"],
)
def test_missing_context_or_earlier_completion_blocks_absence(defect):
    rows = sample()
    if defect == "bad_lifecycle":
        rows[4][LIFE] = "partial"
    elif defect == "timestamp":
        rows[4][TIME] = "invalid"
    elif defect == "duplicate":
        rows[4]["EventID"] = "app"
    elif defect == "missing_offer":
        rows.pop(1)
    else:
        # A call before the first visible send could follow an earlier, hidden send.
        rows.append(
            row("prior", "W_Call after offers", 2 if defect == "earlier" else 5)
        )
    assert not requests(rows, "R12")


@pytest.mark.parametrize(
    "defect",
    [
        "scope",
        "purpose",
        "revision",
        "range",
        "late",
        "expired",
        "repeated",
        "untrusted",
        "partial",
    ],
)
def test_no_trust_escalation(defect):
    rows = sample()
    (q,) = requests(rows, "R12")
    doc = receipt(q)
    changed = {
        "scope": replace(q, rule="R03"),
        "purpose": replace(q, purpose="marketing"),
        "revision": replace(q, revision="other"),
        "range": replace(q, points=q.points[1:]),
        "partial": replace(
            q, points=(("s", Case(rows).graph.one("s").time), q.points[1])
        ),
    }
    if defect in changed:
        doc = receipt(changed[defect])
    if defect == "late":
        doc = replace(doc, valid_from=2)
    if defect == "expired":
        doc = replace(doc, valid_until=1)
    docs = [doc] * (2 if defect == "repeated" else 1)
    with pytest.raises(ValueError):
        workflow.inspect(
            rows, now=1, receipts=docs, trusted=lambda d: defect != "untrusted"
        )


def test_wholly_hidden_call_reverses_conclusion_and_invalidates_receipt():
    rows = sample()
    proof = receipt(requests(rows, "R12")[0])
    augmented = rows + [row("complete", "W_Call after offers", 4)]
    assert apply(augmented, [])["decisions"]["R12"] == policy.YES
    with pytest.raises(ValueError):
        apply(augmented, [proof])


def test_coverage_is_not_transferable_or_reusable():
    rows = fixture()[:-2]
    q = next(q for q in requests(rows, "R04") if q.kind == "ordered_intervals")
    assert tuple(k for k, _ in q.points) == ("o", "c")
    before = apply(rows, [])
    after = apply(rows, [receipt(q)])
    assert before["decisions"]["R04"] == policy.UNK
    assert after["decisions"]["R04"] == policy.YES
    assert after["decisions"]["R03"] == before["decisions"]["R03"]
    rows[2][TIME] = rows[1][TIME]
    with pytest.raises(ValueError):
        apply(rows, [receipt(q)])


def test_invariant_sign_is_not_a_verified_owner():
    rows = example()
    q = next(
        q for q in requests(rows, "R14") if q.kind == "positive_candidate_inventory"
    )
    result = apply(rows, [receipt(q)])
    assert result["checked"]["property_only"] == {"R14": policy.YES}
    assert result["decisions"]["R14"] == policy.UNK
    assert "R14" in result["source_queue"]
    rows[-1]["OfferedAmount"] = -1
    assert not any(
        q.kind == "positive_candidate_inventory" for q in requests(rows, "R14")
    )


def test_sql_and_graph_consider_only_permitted_channel():
    rows = fixture()[:-2]
    with closing(sqlite3.connect(":memory:")) as db:
        db.execute("CREATE TABLE points(uid TEXT,act TEXT,t INTEGER)")
        assert not control.sql_impossible(db, Case(rows).graph, "R05")
        rows[3][ACT] = ONLINE
        assert control.sql_impossible(db, Case(rows).graph, "R05")
    q = next(
        q for q in requests(rows, "R05") if q.kind == "complete_dispatch_inventory"
    )
    assert apply(rows, [])["decisions"]["R05"] == policy.UNK
    after = apply(rows, [receipt(q)])
    assert after["decisions"]["R05"] == policy.NO
    assert after["decisions"]["R09"] == policy.UNK
    rows[3][ACT] = "O_Sent (mail and online)"
    with pytest.raises(ValueError):
        apply(rows, [receipt(q)])
