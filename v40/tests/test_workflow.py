import json
from io import StringIO

import pandas as pd
import pytest

from src.loan_v3 import common as c
from v38 import model as m
from v40 import CODES, reference
from v40 import benchmark as b
from v40 import provenance as pv
from v40 import workflow as w

from .test_rules import CASE, LIFE, TIME, event, sample


def test_export_replay_and_missing_case(tmp_path):
    rows = sample()
    logs = {"app": rows}
    rec = pv.receipt(
        logs | {"other": [event(30, "A_Concept") | {CASE: "other"}]}, "export", "a" * 64
    )
    p = tmp_path / "export.json"
    c.dump(p, rec)
    assert pv.load_receipt(p, c.digest(p)) == rec
    assert pv.match("app", rows[::-1], rec) == "matched"
    assert pv.match("new", rows, rec) == "unlisted"
    assert pv.match("app", rows[:-1], rec) == "mismatch"
    assert pv.match("app", rows + rows[:1], rec) == "mismatch"
    assert (
        pv.match("app", [r | {"_position": 10 + i} for i, r in enumerate(rows)], rec)
        == "matched"
    )
    body = w.run(logs, "x", rec)
    assert body["summary.json"]["missing_case_hashes"] == [c.key("other")]
    assert body["records.jsonl"][0]["rules"]["R03"]["supported"] == "UNKNOWN"
    attested = rec | {"coverage_ref": "external"}
    assert (
        w.run(logs, "x", attested)["records.jsonl"][0]["rules"]["R03"]["supported"]
        == "SATISFIED"
    )
    for data in [
        attested | {"coverage_ref": ""},
        rec | {"source": "bad"},
        rec | {"cases": {}},
    ]:
        p.write_text(json.dumps(data))
        with pytest.raises(ValueError):
            pv.load_receipt(p, c.digest(p))
    with pytest.raises(ValueError):
        pv.load_receipt(p, None)
    with pytest.raises(ValueError):
        pv.load_receipt(p, "bad")
    with pytest.raises(ValueError):
        pv.receipt(logs, " ", "x")
    with pytest.raises(ValueError):
        pv.receipt(logs, "source", "x", " ")
    assert pv.load_receipt(None, None) is None


def test_deletion_or_unlisted_never_supported():
    rows = sample()
    rec = pv.receipt({"app": rows}, "export", "a" * 64, "covered")
    for state in ("unlisted", "mismatch"):
        rules = w.combine(rows, "x", m.MAIN, state)["rules"]
        assert not any(x["supported"] in b.CLAIMS for x in rules.values())
    assert (
        w.run({"app": rows[:-1]}, "x", rec)["review.jsonl"][0]["integrity"]
        == "mismatch"
    )


def test_receipt_cannot_validate_joint_swaps():
    rows = sample()
    rows.insert(1, event(21, m.CREATE, "Z", when=-1))
    rows.insert(6, event(22, "O_Returned", "A", when=4))
    rows[2].update(Selected=True, OfferedAmount=30, CreditScore=100)
    for view in (rows, b.mutate(rows, "F8", {6: "Z"}), b.mutate(rows, "F9", {6: "Z"})):
        result = w.combine(view, "x", m.MAIN, "attested")["rules"]
        assert all(
            result[k]["supported"] not in b.CLAIMS
            for k in ("R03", "R06", "R14", "R17", "R19")
        )
    assert (
        w.supported(
            "R21", {"status": "VIOLATION", "reason": "nonpositive_monthly_cost"}
        )
        == "VIOLATION"
    )
    assert (
        w.supported("R03", {"status": "SATISFIED", "structural_warning": True}, True)
        == "UNKNOWN"
    )


def test_proof_hashes_are_resolvable_and_ranking_cannot_decide():
    rows = sample()
    refs = pv.index("app", rows, "trace")
    a = w.combine(rows, "x", m.MAIN, refs=refs)
    z = w.combine(rows, "x", m.MAIN, ranking={6: ["invented", "b", "c"]}, refs=refs)
    assert len(a["rules"]) == 25 and a["legal_verdict"] is None
    for code in CODES:
        for first, second in zip(
            a["rules"][code]["anchors"], z["rules"][code]["anchors"], strict=True
        ):
            assert first["proof_sha256"] == second["proof_sha256"]
            assert set(first["citations"]) <= {r["uid"] for r in refs.values()}
    assert z["rules"]["R03"]["anchors"][0]["unverified_candidates"] == ["invented", "b"]
    assert z["review"]["joint_cost"] <= z["review"]["independent_cost"]
    with pytest.raises(ValueError):
        pv.cite("R01", {"anchor": 99}, refs)
    with pytest.raises(ValueError):
        pv.index("other", rows, "x")
    with pytest.raises(ValueError):
        pv.index("app", rows + rows[:1], "x")
    with pytest.raises(ValueError):
        pv.value([])
    with pytest.raises(ValueError):
        pv.value(float("inf"))
    assert pv.value(pd.NaT) is None


def test_all_faults_scenarios_and_denominators():
    logs = {"app": sample()}
    body = w.run(logs, "x")
    ledger = StringIO()
    report = b.evaluate(logs, ledger, body["records.jsonl"])
    assert len(report["scenarios"]) == 136
    assert len(ledger.getvalue().splitlines()) == 136 + report["views"]
    assert report["scenarios"]["clean"]["all"]["trace"]["wrong"] == 0
    for row in report["scenarios"].values():
        for arm in row["all"].values():
            assert arm["decisions"] == arm["correct"] + arm["wrong"]
            assert arm["decisions"] + arm["withheld"] == arm["active"]
            assert arm["active"] + arm["unresolved"] + arm["inactive"] == 25
    assert b.report({})["coverage"] is None
    assert set(b.predict([])["trace"].values()) == {"INACTIVE"}
    assert b.score({"a": "VIOLATION"}, {"a": "SATISFIED"})["false_support"] == 1


def test_nested_faults_and_no_leakage():
    rows = sample() + [
        event(20, m.CREATE, "Z", when=-1),
        event(21, "O_Returned", "A", when=4),
    ]
    pristine = pv.trace(rows)
    sizes = {}
    for name, chosen, total in list(b.grid({"app": rows}))[1:]:
        fault, rate, seed = name.split("/")
        mask = chosen.get("app", {})
        assert set(mask) >= sizes.get((fault, seed), set())
        sizes[fault, seed] = set(mask)
        assert len(mask) == (total * int(rate) + 50) // 100
        view = b.mutate(rows, fault, mask)
        assert len(view) == len({r["_position"] for r in view})
        assert not mask or pv.trace(view) != pristine
    assert pv.trace(rows) == pristine
    assert b.mutate(rows, "F3", {3: None})[3][LIFE] == "schedule"
    assert b.mutate(rows, "F4", {2: None})[2][TIME] is None
    assert b.mutate(rows, "F8", {6: "Z"})[-1]["OfferID"] == "Z"
    assert len(b.mutate(rows, "F9", {6: "Z"})) == len(rows) - 1
    with pytest.raises(ValueError):
        b.mutate(rows, "bad", {3: None})


def test_evidence_audit_distinguishes_right_label_wrong_link():
    rows = sample()
    gold = reference.labels(rows)
    _, panel, pos = b.predict(rows, audit=True)
    probe = panel["R03"]["anchors"][0]
    probe["owner"] = "fake"
    stats = b.witness_counts(gold, panel, pos)["R03"]
    assert stats["same_status_bad_evidence"] == 1 and stats["valid_witness"] == 0
    dup = b.mutate(rows, "F6", {8: None})
    _, altered, idx = b.predict(dup, audit=True)
    assert b.witness_counts(gold, altered, idx)["R11"]["predicted"] >= 2
