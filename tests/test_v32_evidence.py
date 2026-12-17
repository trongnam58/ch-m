"""Small independent counterexamples. No actual applications or held-out data."""

from copy import deepcopy
from itertools import permutations

import pytest

from src.loan_v3 import d4
from src.loan_v32 import acquisition as acq
from src.loan_v32 import evidence

R = acq.RECEIPT
B, S = acq.ALTERNATIVES
X = "creation/x"


def day(n):
    return f"2016-01-{n:02d}T00:00:00Z"


def records():
    return [
        d4.record(d4.CREATE, day(1), "x", None, "700"),
        d4.record(d4.CREATE, day(2), "y", None, "0"),
        d4.record(d4.ACCEPT, day(4), "a", "x"),
    ]


def scenario():
    rows = records()
    docs = acq.vault(rows)
    docs[B] = {"event_id": "a", "transaction_id": "t"}
    docs[S] = {"offer_id": "x", "transaction_id": "t"}
    rows[0]["score"] = rows[1]["score"] = rows[2]["offer_id"] = None
    return rows, docs


def answers(names, docs):
    return [{"request": k, "document": docs[k]} for k in names]


@pytest.mark.parametrize(
    "raw, expected",
    [
        ("+7e+2", "700"),
        ("700.00", "700"),
        ("-.0", "0"),
        ("1e-500", "0." + "0" * 499 + "1"),
        (
            "123456789012345678901234567890.123400",
            "123456789012345678901234567890.1234",
        ),
        (True, None),
        ("NaN", None),
        ("-10", None),
        ("1_2", None),
        ("2e-10000", None),
    ],
)
def test_decimal_canonicalization(raw, expected):
    assert evidence.score_text(raw) == expected


@pytest.mark.parametrize("index", [0, 2])
def test_lifecycle_start_does_not_modify_receipt_or_proof(index):
    source = records()
    rows, docs = scenario()
    start = dict(source[index], time=day(1), lifecycle="start", offer_id="other")
    assert acq.menu([*rows, start]) == acq.menu(rows)
    assert acq.vault([*source, start]) == acq.vault(source)
    assert acq.session([*rows, start], docs, 2) == acq.session(rows, docs, 2)
    assert evidence.assess([*source, start]) == evidence.assess(source)


def test_raw_offer_is_not_a_document_key():
    rows = records()
    rows[0].update(event_id="e", offer_id="x")
    start = d4.record("O_Created", day(2), "other", "e", lifecycle="start")
    assert evidence.assess([*rows, start])[0]["status"] == "POSITIVE"
    start["lifecycle"] = "complete"
    p = evidence.assess([*rows, start])[0]
    assert p["status"] == "CONFLICT"
    assert set(p["witnesses"]) == {"row:0", "row:2", "row:3"}
    docs = acq.vault(rows)
    rows[0]["score"] = None
    for strategy in ("adaptive", "checklist"):
        out = acq.session(rows, docs, 1, strategy)
        assert out["stop"] == "resolved"
        assert out["history"][0]["request"] == "creation/e"
    assert acq.minimum_reads(rows, docs, 1) == 1


def test_ambiguous_event_id_cannot_confirm_an_offer():
    rows = records()
    rows[-1]["event_id"] = "x"
    p = evidence.assess(rows)[0]
    assert p["status"] == "INSUFFICIENT" and not p["owner_verified"]
    assert acq.minimum_reads(rows, acq.vault(rows), 4) is None


def test_source_local_ids_but_offer_wide_counterevidence():
    rows = records()
    rows[0].update(source="one", event_id="local", offer_id="x")
    rows[1].update(source="two", event_id="local", offer_id="y")
    assert evidence.assess(rows)[0]["status"] == "POSITIVE"
    assert acq.minimum_reads(rows, {}, 0) == 0
    rows[1]["offer_id"] = "x"
    assert evidence.assess(rows)[0]["status"] == "CONFLICT"
    assert acq.minimum_reads(rows, {}, 0) is None


def test_unverified_milestone_and_tied_creation():
    rows = records()
    rows[-1]["time"] = None
    assert evidence.assess(rows)[0]["requests"] == [["dated_acceptance"]]
    rows[-1]["time"] = rows[0]["time"]
    assert evidence.assess(rows)[0]["status"] == "INSUFFICIENT"
    rows[-1].update(time=day(4), lifecycle="")
    assert not evidence.assess(rows)[0]["owner_verified"]


def test_partial_copy_and_time_conflicts_keep_every_witness():
    rows = records()
    rows[0].update(event_id="e", offer_id="x")
    for changes in ({"score": "701"}, {"time": day(3)}):
        other = dict(rows[0], offer_id=None, **changes)
        for order in permutations([rows[0], rows[-1], other]):
            p = evidence.assess(order)[0]
            assert p["status"] == "CONFLICT" and not p["signal"]
            assert len(p["witnesses"]) == 3
            assert p["minimal_requests"]
    assert evidence.assess(
        [*rows, dict(rows[0], time=day(5), score="0")]
    ) == evidence.assess(rows)


@pytest.mark.parametrize("bad", [[], {}, True, 1, None, " ", "unknown", "t ", "t\n"])
def test_bad_document_identifier_never_verifies_owner(bad):
    rows, docs = scenario()
    docs[R] = None
    docs[B]["transaction_id"] = bad
    docs[S]["transaction_id"] = 1 if bad is True else bad
    with pytest.raises(ValueError, match="identifier"):
        acq.session(rows, docs, 4, alternatives=True)


def test_missing_receipt_uses_both_matching_documents_only_if_affordable():
    rows, docs = scenario()
    docs[R] = None
    before = deepcopy((rows, docs))
    out = acq.session(rows, docs, 3, alternatives=True)
    assert out["cost"] == 1 and out["stop"] == "budget"
    assert out["stop_reason"] == "insufficient_budget_to_finish"
    assert out["remaining_budget"] == 2 and out["minimum_planned_cost"] == 3
    assert acq.minimum_reads(rows, docs, 3, alternatives=True) == 3
    out = acq.session(rows, docs, 4, alternatives=True)
    assert out["cost"] == 4 and out["stop"] == "resolved"
    assert [r["request"] for r in out["history"]] == [R, B, S, X]
    assert before == (rows, docs)
    docs[S]["transaction_id"] = "other"
    out = acq.session(rows, docs, 4, alternatives=True)
    assert out["stop"] == "conflict" and not out["proof"]["owner_verified"]


def test_unopened_disagreement_and_explicit_scope():
    rows, docs = scenario()
    alternate = deepcopy(docs)
    alternate[S]["offer_id"] = "y"
    out = acq.session(rows, docs, 4, alternatives=True)
    assert out == acq.session(rows, alternate, 4, alternatives=True)
    assert out["proof"]["scope"] == "observed"
    assert {B, S}.issubset(out["proof"]["unchecked_sources"])
    assert acq.session(rows, alternate, 3, require_crosscheck=True)["cost"] == 0
    good = acq.session(rows, docs, 4, require_crosscheck=True)
    assert good["stop"] == "resolved" and good["proof"]["scope_complete"]
    pending = acq.session(
        rows, answers([R, X], docs), 4, "manual", require_crosscheck=True
    )
    assert pending["next"] == B and pending["proof"]["signal"] is None
    assert pending["proof"]["observed_signal"] == "POSITIVE"
    assert not pending["proof"]["scope_complete"]
    for order in ([R, X, B, S], [B, S, R], [R, S, B]):
        bad = acq.session(
            rows, answers(order, alternate), 4, "manual", require_crosscheck=True
        )
        assert bad["stop"] == "conflict"
        assert not bad["proof"]["owner_verified"]
        assert {d["request"] for d in bad["proof"]["document_witnesses"]} >= {R, B, S}
    assert acq.minimum_reads(rows, alternate, 4, require_crosscheck=True) is None
    docs[R] = None
    assert acq.session(rows, docs, 4, require_crosscheck=True)["stop"] == "refer"


def test_oracle_inclusion_minimal_sets_and_weighted_budget():
    rows, docs = scenario()
    minimal = acq.minimum_read_sets(rows, docs, 4, alternatives=True)
    assert {frozenset(s) for s in minimal} == {frozenset([R, X]), frozenset([B, S, X])}
    costs = {R: 3, "creation": 2}
    assert acq.minimum_reads(rows, docs, 6, alternatives=True, costs=costs) == 4
    assert (
        acq.minimum_reads(rows, docs, 6, require_crosscheck=True, costs=costs) is None
    )
    cheap = acq.session(rows, docs, 5, alternatives=True, costs=costs)
    assert cheap["cost"] == 4 and cheap["history"][0]["request"] == B
    assert cheap["minimum_planned_cost"] == 0 and cheap["remaining_budget"] == 1
    other = acq.session(rows, docs, 5, "checklist", alternatives=True, costs=costs)
    assert other["cost"] == 5 and other["stop"] == "resolved"
    with pytest.raises(ValueError):
        acq.session(rows, docs, 5, costs={R: False})
    with pytest.raises(ValueError):
        acq.session(rows, answers([R], docs), 2, "manual", costs=costs)


def test_do_not_access_unopened_documents():
    rows, docs = scenario()

    class Receipts:
        def get(self, name):
            assert name in (R, X)
            return docs[name]

    out = acq.session(rows, Receipts(), 4, alternatives=True)
    assert out["stop"] == "resolved" and out["cost"] == 2
