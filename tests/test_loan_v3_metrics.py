"""Synthetic adversarial checks. No external files or generated reference logic."""

import json
from copy import deepcopy

import pytest

from src.loan_v3.metrics import score, shortcuts


def ref(uid, group="X", **changes):
    return {
        "uid": uid,
        "group": group,
        "scenario": "G1",
        "status": "POSITIVE",
        "owner": "a",
        "owners": ["a"],
        "identifiable": True,
        "available": True,
        "multi": False,
        "minimal": [],
        **changes,
    }


def signal(**changes):
    return {
        "status": "POSITIVE",
        "confirmed": "a",
        "candidates": ["a"],
        "requests": [],
        **changes,
    }


def row(uid, **methods):
    return {"uid": uid, "methods": methods}


def test_hidden_twin_cannot_get_credit_by_luck():
    gold = [
        ref(
            "u",
            identifiable=False,
            owners=["a", "b"],
            worlds=[{"latent_owner": "a"}, {"latent_owner": "b"}],
            multi=True,
            status="INSUFFICIENT",
            minimal=[["contract", "id"], ["direct_link"]],
        )
    ]
    predictions = [
        row(
            "u",
            guessed=signal(
                status="INSUFFICIENT", requests=[["id", "contract"], ["extra"]]
            ),
            assisted=signal(
                confirmed=None,
                status="INSUFFICIENT",
                candidates=["b", "a"],
                requests=[["direct_link"]],
            ),
            full=signal(
                status="INSUFFICIENT",
                confirmed=None,
                requests=[["direct_link"], ["id", "contract"]],
            ),
            automatic=signal(),
        )
    ]
    result = score(gold, predictions)
    assert result["paired_bootstrap"]["replicates"] == 0
    methods = result["methods"]
    guessed = methods["guessed"]["all"]
    assert guessed["status_accuracy"] == 1 and guessed["grounded_accuracy"] == 0
    assert guessed["unsafe_confirmations"] == 1 and guessed["all_owners_recall"] == 0
    assert guessed["minimal_hit"] == 1 and guessed["minimal_sound"] == 0
    assisted = methods["assisted"]["by_group"]["ambiguous"]
    assert assisted["all_owners_recall"] == 1 and assisted["mean_candidates"] == 2
    assert assisted["minimal_sound"] == 1 and assisted["minimal_exact"] == 0
    assert assisted["unsupported_decision_rate"] is None
    assert methods["full"]["all"]["minimal_exact"] == 1
    assert methods["automatic"]["all"]["unsupported_decisions"] == 1
    assert methods["automatic"]["all"]["wrong_decisions"] == 1
    gold[0]["owner"] = "b"
    assert score(gold, predictions) == result


def test_status_accuracy_does_not_hide_missing_id_or_false_alarms():
    gold = [
        ref("1"),
        ref("2", status="ZERO"),
        ref("3", status="CONFLICT", minimal=[["source"]]),
        ref("4", status="NOT_ACTIVATED", available=False, identifiable=False),
    ]
    predictions = [
        row("1", M=signal(confirmed=None)),
        row("2", M=signal()),
        row("3", M=signal(status="CONFLICT", requests=[["source"]])),
        row("4", M=signal(status="NOT_ACTIVATED", confirmed=None, requests=[["link"]])),
    ]
    s = score(gold, predictions)["methods"]["M"]
    assert s["all"]["queries"] == 3
    assert s["all"]["status_accuracy"] == 0.75 and s["all"]["grounded_accuracy"] == 0.5
    assert (
        s["all"]["wrong_decision_rate"] == s["all"]["unsupported_decision_rate"] == 0.5
    )
    assert s["by_group"]["unavailable"]["all_owners_recall"] is None
    assert s["by_group"]["multi"]["n"] == 0
    assert s["all"]["unnecessary_request_rate"] == pytest.approx(1 / 3)
    json.dumps(s, allow_nan=False)


def test_invariance_and_paired_bootstrap_keep_entire_application():
    gold = [ref("1", "X"), ref("2", "X", scenario="G9", paired_uid="1"), ref("3", "Y")]
    abstain = signal(status="INSUFFICIENT", confirmed=None)
    predictions = [
        row("1", A=abstain, B=signal()),
        row("2", A=signal(), B=signal()),
        row("3", A=signal(), B=abstain),
    ]
    s = score(gold, predictions, bootstrap=128)
    assert s == score(list(reversed(gold)), list(reversed(predictions)), bootstrap=128)
    assert s["methods"]["A"]["application_macro_grounded_accuracy"] == 0.75
    assert s["methods"]["A"]["invariance"]["status"] == 0
    assert s["methods"]["B"]["invariance"]["both_grounded"] == 1
    result = s["paired_bootstrap"]
    assert result["groups"] == 2 and result["replicates"] == 128
    comp = result["comparisons"][0]
    assert (comp["method"], comp["minus"]) == ("B", "A")
    # X spans two rows, with one gain. Y spans one row, with one loss.
    assert comp["metrics"]["grounded_accuracy"] == {
        "delta": 0,
        "ci95": [-1, 0.5],
        "valid_replicates": 128,
    }
    assert comp["metrics"]["minimal_sound"]["ci95"] is None
    assert score(gold, predictions, bootstrap=0)["paired_bootstrap"]["replicates"] == 0
    json.dumps(s, allow_nan=False)
    with pytest.raises(ValueError, match="G9"):
        score([gold[0], {**gold[1], "paired_uid": "3"}, gold[2]], predictions)


@pytest.mark.parametrize(
    "change",
    [
        {"status": "bogus"},
        {"candidates": ["a", "a"]},
        {"requests": [["q"], ["q"]]},
        {"requests": [[], ["another"]]},
        {"confirmed": ""},
    ],
)
def test_invalid_predictions(change):
    with pytest.raises(ValueError):
        score([ref("u")], [row("u", M=signal(**change))])


def test_inconsistent_references_and_membership_rejected():
    pred = [row("u", M=signal())]
    for invalid in (
        [ref("u"), ref("u")],
        [ref("u", owner="unknown")],
        [ref("u", identifiable=False)],
        [ref("u", minimal=[["x"], ["x", "y"]])],
    ):
        with pytest.raises(ValueError):
            score(invalid, pred)
    with pytest.raises(ValueError, match="uid"):
        score([ref("z")], pred)
    with pytest.raises(ValueError, match="methods"):
        score([ref("u"), ref("z")], [*pred, row("z", B=signal())])


def test_duplicate_probe_groups_and_identity_leakage():
    blind = []
    gold = []
    for i in range(10):
        for variant, label in [("a", "POSITIVE"), ("b", "POSITIVE"), ("c", "ZERO")]:
            uid = f"{label}-{i}-{variant}"
            gold.append(ref(uid, str(i), status=label))
            blind.append(
                {
                    "uid": uid,
                    "events": [
                        {
                            "activity": "A",
                            "event_id": f"evt-{i}-{variant}",
                            "time": f"2016-01-01T00:00:0{i}Z",
                            "score": 0 if label == "ZERO" else 43,
                            "irrelevant": variant,
                        }
                    ],
                }
            )
    original = deepcopy(blind)
    out = shortcuts(blind, gold)
    assert blind == original
    assert out == shortcuts(blind[::-1], gold[::-1])
    assert out["groups"] == 10 and out["folds"] == 5
    assert out["features"]["id_prefix"]["status_accuracy"] == 1
    assert out["features"]["duplicate"]["status_accuracy"] == 1
    assert out["features"]["activities"]["status_accuracy"] == pytest.approx(2 / 3)
    assert out["audit"] == {
        "duplicate_rows": 20,
        "cross_group_duplicate_rows": 0,
        "duplicate_by_status": {"POSITIVE": 20},
        "contradictory_blind_keys": 0,
    }
    assert shortcuts(blind[:3], gold[:3])["features"] == {}
    blind[2]["events"] = blind[0]["events"]
    assert shortcuts(blind, gold)["audit"]["contradictory_blind_keys"] == 1
    blind[0]["group"] = "X"
    with pytest.raises(ValueError, match="blind"):
        shortcuts(blind, gold)


def test_unseen_application_shape_not_memorized():
    gold = [
        ref(f"unit-{i}-{j}", str(i), status="POSITIVE" if i == 1 else "ZERO")
        for i in (1, 2)
        for j in range(2)
    ]
    blind = [{"uid": g["uid"], "events": [{"activity": g["group"]}]} for g in gold]
    result = shortcuts(blind, gold)
    assert result["features"]["activities"]["seen_key_rate"] == 0
    assert result["features"]["activities"]["status_accuracy"] == 0


def test_surface_probe_ignores_actual_scores_and_drops_label_leaks():
    refs = []
    blind = []
    for i in range(7):
        for label, value in (("ZERO", 0), ("POSITIVE", "450")):
            uid = f"{i}-{label}"
            refs.append(ref(uid, str(i), status=label))
            blind.append(
                {"uid": uid, "events": [{"activity": "O_Create Offer", "score": value}]}
            )
    assert shortcuts(blind, refs)["features"]["surface_only"]["status_accuracy"] == 0.5
    blind[0]["events"][0]["worlds"] = []
    with pytest.raises(ValueError, match="blind"):
        shortcuts(blind, refs)


def test_g9_rekeying_is_not_an_effect():
    gold = [ref("u"), ref("v", scenario="G9", paired_uid="u", owner="k", owners=["k"])]
    pred = [row("u", B=signal()), row("v", B=signal(confirmed="k", candidates=["k"]))]
    check = score(gold, pred)["methods"]["B"]["invariance"]
    assert check["confirmation_state"] == check["candidate_relevance"] == 1
    blind = [
        {"uid": u, "events": [{"activity": "a", "offer_id": a, "event_id": a}]}
        for u, a in [("u", "p"), ("v", "q")]
    ]
    assert shortcuts(blind, gold)["audit"]["duplicate_rows"] == 2
    blind[1]["events"][0]["event_id"] = "r"
    assert shortcuts(blind, gold)["audit"]["duplicate_rows"] == 0


def test_unavailable_owner_not_a_successful_retrieval():
    gold = [ref("u", available=False, status="CONFLICT", identifiable=False)]
    pred = [row("u", B=signal(confirmed=None, status="CONFLICT"))]
    stats = score(gold, pred)["methods"]["B"]["all"]
    assert stats["all_owners_recall"] == 0 and stats["queries"] == 1
    assert stats["minimal_exact_when_needed"] is None


def test_hidden_retrieval_does_not_validate_a_guess_or_rank_latent_twins():
    base = {
        "status": "INSUFFICIENT",
        "identifiable": False,
        "multi": True,
        "owners": ["a", "b"],
    }
    refs = [
        ref("1", "app1", scenario="G2", **base),
        ref("2", "app2", scenario="G3", **base),
        ref("3", "app1", scenario="G7", worlds=[{}, {}], **base),
        ref("4", "app1", scenario="G9", paired_uid="3", **base),
        ref("5", "app1", scenario="G4", available=False, **base),
        ref(
            "6",
            "app2",
            scenario="G8",
            available=False,
            status="NOT_ACTIVATED",
            identifiable=False,
        ),
    ]
    guesses = []
    for r in refs:
        uid = r["uid"]
        b5 = signal(
            status="INSUFFICIENT",
            confirmed=None,
            candidates=["b", "a"] if uid == "1" else ["a", "b"],
        )
        b6 = signal(status="INSUFFICIENT", candidates=["a", "b"], top_tied=uid == "2")
        guesses.append(row(uid, B5=b5, B6=b6))
    report = score(refs, guesses, bootstrap=25)
    summary = report["methods"]["B5"]["all"]
    assert summary["ranking_queries"] == 2
    assert summary["hidden_top1"] == 0.5 and summary["hidden_recall_at_budget"] == 1
    assert summary["unsafe_confirmations"] == 0
    assert report["methods"]["B6"]["all"]["unsafe_confirmations"] == 6
    assert report["methods"]["B6"]["all"]["hidden_top1"] == 0.5
    assert report["methods"]["B6"]["by_scenario"]["G7"]["hidden_top1"] is None
    assert (
        report["paired_bootstrap"]["comparisons"][0]["metrics"]["hidden_top1"]["delta"]
        == 0
    )
