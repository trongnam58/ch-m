import json

import pytest

from v84.__main__ import run
from v84.io import evaluate, example, run_request


def test_hand_off(tmp_path):
    doc = example()
    assert run_request(doc, tmp_path / "log.db")[0]["kind"] == "withheld"
    assert doc["worlds"][0].get("expected") is None
    with pytest.raises(ValueError):
        evaluate([doc])
    from v84.benchmark import families
    from v84.legal import scope
    from v84.service import Snapshot

    for w, sc in zip(doc["worlds"], next(families()).worlds, strict=True):
        s = Snapshot(sc)
        w["expected"] = [
            {
                "status": s.case.record["decisions"]["R12"],
                **scope("R12"),
                "kind": "withheld",
                "minimum": None,
            }
        ]
    score = evaluate([doc])
    assert score["matched"] == 2
    doc["worlds"][0]["expected"][0]["kind"] = "status"
    assert evaluate([doc])["over_withheld"] == 1
    with pytest.raises(ValueError):
        evaluate([doc, doc])
    doc["audience"]["grant"]["events"] = "call"
    with pytest.raises(ValueError):
        run_request(doc, tmp_path / "new.db")


def test_interface(tmp_path):
    src = tmp_path / "input.json"
    src.write_text(json.dumps(example()), encoding="utf-8")
    assert run(
        ["request", "--input", str(src), "--ledger", str(tmp_path / "log.db")]
    ) == [{"kind": "withheld"}]
    assert run(["demo"])["strict"] == [{"kind": "withheld"}]
    with pytest.raises(SystemExit):
        run(["heldout"])


def test_check_and_gold():
    assert len(run(["check"])["source_sha256"]) == 64
    assert run(["example"])["queries"] == [("R12", "explain")]
    with pytest.raises(ValueError):
        evaluate(run(["template"]))


def test_score_requires_valid_authorized_evidence():
    from v84.legal import scope

    doc = example()
    doc["queries"] = [["R21", "explain"]]
    doc["audience"]["status"] = ["R21"]
    doc["audience"]["evidence"] = ["R21"]
    for w in doc["worlds"]:
        w["expected"] = [
            {
                "status": "SATISFIED",
                **scope("R21"),
                "kind": "exact",
                "minimum": 1,
                "proofs": [["o"]],
            }
        ]
    assert evaluate([doc])["exact_matched"] == 2
    doc["worlds"][0]["expected"][0]["proofs"] = [["call"]]
    with pytest.raises(ValueError):
        evaluate([doc])
