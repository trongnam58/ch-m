"""Post-lock QA of v3.4. All workflows below use only synthetic applications."""

import runpy
from argparse import Namespace

import pytest

from src.loan_v3 import common, d4
from src.loan_v34 import benchmark, dataset, evidence, workflow

helpers = runpy.run_path(str(common.ROOT / "tests/test_v33_integration.py"))
A, frame, record = (helpers[k] for k in ("A", "frame", "record"))
RANKS = {"create": {d4.CREATE: 1.0}, "support": {d4.RETURN: 1.0}}


@pytest.mark.parametrize(
    "reused", [False, True], ids=["distinct", "same_id_different_source"]
)
def test_recheck_respects_namespaces_in_queue(tmp_path, reused):
    """A sealed queue proposes x. Attest x with a valid synthetic receipt."""
    events = [
        dict(record(d4.CREATE, 1, "b", "x", "700"), source="A", version="1"),
        dict(
            record(d4.CREATE, 2, "b" if reused else "c", "y", "0"),
            source="B",
            version="1",
        ),
        dict(A, source="A", version="1", offer_id=None),
    ]
    source = tmp_path / "log.parquet"
    tab = frame("app", events)
    tab["source"] = [e["source"] for e in events]
    tab["version"] = "1"
    tab.to_parquet(source, index=False)
    run = tmp_path / "run"
    workflow.workflow(Namespace(events=source, out=run))
    q = run / "review/queue.jsonl"
    (case,) = common.lines(q)
    (proof,) = case["assistance"]
    assert "identity" in proof["gaps"] and "x" in proof["candidates"]
    anchor = next(e for e in case["events"] if e["event_node"] == proof["trigger"])
    amended = [dict(e, offer_id="x") if e is anchor else e for e in case["events"]]
    assert evidence.assess(amended)[0]["status"] == "POSITIVE"
    receipt = tmp_path / "receipt.txt"
    receipt.write_text("app a x tx", encoding="utf8")
    scope = {"case_id": "app", "offer_id": "x", "transaction_id": "tx"}
    link = {
        **scope,
        "queue_sha256": common.digest(q),
        "event_id": anchor["event_id"],
        "time": anchor["time"],
        "event_node": anchor["event_node"],
        "reviewer": "tester",
        "basis": "signed receipt",
        "reviewed_at": "2016-01-02T00:00:00Z",
        "documents": [
            {
                **scope,
                "file": receipt.name,
                "sha256": common.digest(receipt),
                "role": "acceptance_record",
            }
        ],
    }
    links = tmp_path / "links.jsonl"
    common.write_rows(links, [link])
    out = tmp_path / "recheck"
    workflow.recheck(Namespace(queue=q, links=links, out=out))
    (change,) = common.lines(out / "technical_rechecks.jsonl")
    assert (
        change["after"]["status"] == "POSITIVE" and change["after"]["confirmed"] == "x"
    )


def rank_trial(second_created, returns):
    rows = [
        record(d4.CREATE, 1, "x", None, "700"),
        record(d4.CREATE, second_created, "y", None, "0"),
        *(
            record(d4.RETURN, minute, str(i), owner)
            for i, (minute, owner) in enumerate(returns)
        ),
        A,
    ]
    [item], _ = dataset.build(frame("app", rows))
    prediction = next(benchmark.predictions([item], RANKS))
    return item, prediction


@pytest.mark.parametrize("at_cutoff", [False, True])
def test_same_cutoff_for_last_return_ranking_and_opening(at_cutoff):
    # All other events, scores, costs and available receipts stay fixed.
    events = [(2, "x")]
    if at_cutoff:
        events.append((3, "y"))
    item, prediction = rank_trial(2, events)
    assert prediction["masked"]["last_return"]["candidates"] == [item["owner"]]
    actual = prediction["policies"]["fixed_return"]
    assert actual["stop"] == "resolved", actual["history"]


@pytest.mark.parametrize("second_created", [2, 3])
def test_multi_offer_denominator_counts_prior_candidates(second_created):
    """Proposed scientific check. Distinguish competing offers from simultaneous rows."""
    item, prediction = rank_trial(second_created, [])
    result = benchmark.neural_study([item], [prediction], RANKS)
    ranking = benchmark.predict_one(dataset.blind(item["events"]), RANKS)
    eligible = int(ranking["B5"]["pool_size"] > 1)
    assert eligible == int(second_created < 3)
    assert result["paired_panels"]["natural"]["n"] == eligible
