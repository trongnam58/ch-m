from v5.graph import CREATE
from v52.controls import NO, OFF, UNK, YES
from v55.controls import cases, event

from .evaluation import audit_archive, compare, evaluate_case, rate
from .links import experiment


def test_archive():
    d = audit_archive()
    assert d["all"]["grounded"] == 243
    assert d["real"]["proof_violation"] == 0
    assert d["all"]["baseless_outside"] == 100
    assert d["all"]["decisive"] == 148


def test_metrics():
    assert rate(0, 0) is None
    x = compare(
        {"R01": YES, "R02": NO, "R03": UNK, "R04": OFF},
        {"R01": UNK, "R02": YES, "R03": YES, "R04": OFF},
    )
    assert x["determinate"] == 2 and x["wrong"] == 1 and x["unscored_claims"] == 1


def test_evaluation_case():
    rows = next(rows for _, n, rows, _ in cases() if n == "bounded_contact")
    packet = evaluate_case(rows)
    assert len(packet["findings"]) == 22
    assert packet["findings"]["R12"]["proof_status"] == "recorded_only"
    assert "legal_verdict" in packet
    assert packet["case_key"] != "fixture"


def test_missing_target():
    rows = [
        event("a", CREATE, 1),
        event("b", CREATE, 2),
        event("issued", "O_Created", 3, "a"),
    ]
    result = experiment({"fixture": rows})
    assert result["queries"] == 1
    assert result["arms"]["recent"]["hit"] == 0
    assert result["arms"]["gated_mlp"]["attempts"] == 1
    assert not experiment({"fixture": rows[:2]})["queries"]
