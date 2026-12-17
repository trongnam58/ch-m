"""Post-lock probes for v3.4. Synthetic only, intentionally red on discrepancy."""

from argparse import Namespace

import pytest

from scripts.run_loan_v34 import step
from src.loan_v3 import common
from src.loan_v32 import limits
from src.loan_v34 import acquisition

R, B, S, X, Y = limits.ACTIONS
CREATE, _, ACCEPT = limits.VIEW
KNOWN = dict(ACCEPT, offer_id="x")
SCORED = dict(CREATE, score="700")
AFTER = "2016-01-03T00:00:00Z"


@pytest.fixture
def docs():
    world = limits.World("x", "700", "0", frozenset(limits.ACTIONS))
    return {key: world.reply(key) for key in limits.ACTIONS}


def history(docs, *requests):
    return [{"request": k, "document": docs[k]} for k in requests]


@pytest.mark.parametrize(
    "anchor,budget,cost,opened",
    [
        pytest.param(KNOWN, 3, 1, (R, B), id="control-sufficient-budget"),
        pytest.param(KNOWN, 2, 1, (R, B), id="bridge-alone-after-miss"),
        pytest.param(ACCEPT, 3, 1, (R, B), id="unknown-owner-after-miss"),
        pytest.param(KNOWN, 1, 2, (B,), id="only-bridge-affordable"),
    ],
)
def test_bridge_can_disprove_time_without_signature(docs, anchor, budget, cost, opened):
    rows = [SCORED, anchor]
    docs[R] = None
    docs[B]["time"] = AFTER
    options = {"costs": {R: cost}, "require_crosscheck": True}
    auto = acquisition.session(rows, docs, budget, **options)
    manual = acquisition.session(
        rows, history(docs, *opened), budget, "manual", **options
    )
    assert manual["stop"] == "conflict"
    assert auto["stop"] == "conflict", (auto["history"], auto["minimum_planned_cost"])


def review(tmp_path, rows, answers):
    uid = common.key("query", rows)
    query = tmp_path / f"query_{len(answers)}.json"
    response = tmp_path / f"answers_{len(answers)}.json"
    common.dump(query, {"uid": uid, "events": rows})
    common.dump(response, {"uid": uid, "answers": answers})
    return step(
        Namespace(
            query=query,
            answers=response,
            require_crosscheck=False,
            alternatives=True,
            budget=1,
            model=None,
            allocation_seed=None,
            costs=None,
            out=None,
        )
    )


@pytest.mark.parametrize(
    "missing,request_key",
    [("event_id", R), ("event_id", B), ("lifecycle", R)],
)
def test_manual_document_is_not_counterevidence_to_unknown_field(
    tmp_path, docs, missing, request_key
):
    rows = [SCORED, dict(KNOWN, **{missing: ""})]
    base = review(tmp_path, rows, [])
    assert base["proof"]["status"] == "INSUFFICIENT"
    # The only changed information is a document with no known incompatible field.
    assert request_key in base["available"]
    result = review(tmp_path, rows, history(docs, request_key))
    assert result["proof"]["status"] == "INSUFFICIENT", result["history"]


@pytest.mark.parametrize("dated", [True, False])
def test_scoped_charge_cannot_silently_fall_back_to_unit_cost(docs, dated):
    create = dict(CREATE, source="A", version="1")
    rows = [create, KNOWN if dated else dict(KNOWN, time=None)]
    (key,) = (k for k in acquisition.menu([create, KNOWN]) if k.startswith("record/"))
    docs[key] = docs[X]
    # The old, bare key is invalid for this scoped record. A missing initial
    # cutoff cannot turn the same price map into a valid, cheaper one.
    with pytest.raises(ValueError, match="Unknown cost action"):
        acquisition.session(rows, docs, 2, costs={X: 5})


def test_scoped_charge_when_key_matches(docs):
    create = dict(CREATE, source="A", version="1")
    (key,) = (k for k in acquisition.menu([create, KNOWN]) if k.startswith("record/"))
    docs[key] = docs[X]
    result = acquisition.session(
        [create, dict(KNOWN, time=None)], docs, 2, costs={key: 5}
    )
    assert result["stop"] == "budget"
    assert result["cost"] == 1 and result["minimum_planned_cost"] == 5


def test_minimax_rejects_two_copies_of_one_known_offer(docs):
    copies = [dict(CREATE, offer_id="x", source=s, version="1") for s in ("A", "B")]
    rows = [*copies, ACCEPT]
    for k in acquisition.menu(rows):
        if k.startswith("record/"):
            docs[k] = docs[X]
    with pytest.raises(ValueError, match="two-offer"):
        acquisition.session(
            rows, docs, 3, alternatives=True, model="independent", seed="0"
        )
