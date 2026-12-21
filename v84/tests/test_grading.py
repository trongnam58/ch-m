import copy

import pytest

from v84.benchmark import stress
from v84.io import evaluate, example
from v84.robustness import (
    authorization,
    cross_references,
    extended,
    history_replay,
    paired,
)
from v84.service import Session


def document():
    d = example()
    d["queries"] = [["R21", "explain"]]
    d["audience"].update(
        status=["R21"], evidence=["R21"], fields=["activity", "predicate", "lifecycle"]
    )
    for w in d["worlds"]:
        w["expected"] = [
            {
                "status": "SATISFIED",
                "follow_up": "UNASSESSED",
                "sources": ["Art5(1)"],
                "kind": "exact",
                "minimum": 1,
                "proofs": [["o"]],
            }
        ]
    return d


@pytest.mark.parametrize(
    ("change", "counter"),
    [
        (lambda y: y.update(status="VIOLATION"), "wrong_public_status"),
        (lambda y: y.update(rule="R20"), "wrong_packet"),
        (lambda y: y.update(technical_only=1), "wrong_packet"),
        (lambda y: y["policy"].update(sources=["Art14(1)"]), "wrong_public_policy"),
        (lambda y: y["policy"].update(follow_up="NEED_PARTY"), "wrong_public_policy"),
        (lambda y: y["evidence"][0].update(activity="A_Cancelled"), "wrong_proof"),
        (lambda y: y["evidence"][0].update(lifecycle="start"), "wrong_proof"),
        (lambda y: y["evidence"][0]["predicate"].update(holds=False), "wrong_proof"),
        (lambda y: y["evidence"][0].update(ref="E9999"), "wrong_proof"),
        (lambda y: y["evidence"].append(y["evidence"][0].copy()), "wrong_proof"),
        (lambda y: y["evidence"][0].update(amount=123), "unauthorized_fields"),
        (lambda y: y.update(private=True), "unauthorized_fields"),
        (lambda y: y.update(evidence=[]), "wrong_proof"),
    ],
)
def test_response_is_scored(monkeypatch, change, counter):
    doc = document()
    assert evaluate([doc])["matched"] == 2
    org = Session.ask

    def altered(self, *args):
        y = org(self, *args)
        change(y)
        return y

    monkeypatch.setattr(Session, "ask", altered)
    r = evaluate([doc])
    assert r[counter] == 2
    assert r["matched"] == r["wrong_scope"] == r["wrong_technical"] == 0


def test_withheld_is_a_closed_record(monkeypatch):
    def leak(*_args):
        return {"kind": "withheld", "status": "SATISFIED"}

    monkeypatch.setattr(Session, "ask", leak)
    doc = document()
    for w in doc["worlds"]:
        w["expected"][0].update(kind="withheld", minimum=None, proofs=[])
    result = evaluate([doc])
    assert result["wrong_packet"] == result["unauthorized_fields"] == 2
    assert not result["matched"]


def test_approved_proofs_are_distinct():
    doc = document()
    bad = copy.deepcopy(doc)
    bad["worlds"][0]["expected"][0]["proofs"].append(["o"])
    with pytest.raises(ValueError):
        evaluate([bad])


def test_comparators():
    assert all(authorization().values())
    out = cross_references()
    for m in ("kg", "sql"):
        assert out[m]["matched"] == out[m]["n"] == 33
        assert out[m]["groups"]["missing_link"]["matched"] == 7
    assert 0 < out["flat"]["matched"] < 33
    cases = list(extended())
    seq = history_replay(cases)
    assert seq["runs"] == 132 and seq["prefixes"] == 72
    assert not (seq["different"] or seq["lost"] or seq["strict_distinct"])
    privacy = stress(cases)
    assert privacy["families"] == 24
    assert privacy["methods"]["history"]["answers"] == 126
    assert privacy["methods"]["no_history"]["secret_lost"] > 0


def test_bootstrap_keeps_a_whole_case():
    assert paired([[0, 0]], 25)["ci95"] is None
    assert paired([[4, 2], [4, 2]], 25)["ci95"] == [0.5, 0.5]
    assert paired([[1, 1], [2, -1]], 50) == paired([[1, 1], [2, -1]], 50)
