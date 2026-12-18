from argparse import Namespace
from io import StringIO

import pytest

from src.loan_v3 import common as c
from src.loan_v3 import d4
from v38 import model as m
from v40 import provenance as pv
from v40.tests.test_rules import event, sample
from v401 import CODES, CONFIRM, PLAN, cohort
from v401 import benchmark as b
from v401 import learning as l
from v401 import metrics as met
from v401 import release as r
from v401 import workflow as w
from v401.__main__ import execute, parser


def test_no_self_issued_attestation():
    rows = sample()
    forged = pv.receipt({"app": rows}, "self", "a" * 64, "assert complete")
    body = w.run({"app": rows}, "x", forged)
    panel = body["records.jsonl"][0]["rules"]
    assert body["summary.json"]["integrity"] == {"matched": 1}
    assert (
        panel["R08"]["observed"] == "SATISFIED"
        and panel["R08"]["supported"] == "UNKNOWN"
    )
    assert panel["R03"]["supported"] == "UNKNOWN"
    assert panel["R08"]["needs_activation_coverage"]
    assert "R08" in body["records.jsonl"][0]["coverage_requests"]
    with pytest.raises(ValueError):
        w.combine(rows, "x", m.MAIN, "attested")
    with pytest.raises(SystemExit):
        parser().parse_args(
            [
                "--lock-sha256",
                "x",
                "receipt",
                "--export-id",
                "s",
                "--log",
                "x",
                "--input-sha256",
                "x",
                "--output",
                "x",
                "--coverage-ref",
                "self",
            ]
        )


@pytest.mark.parametrize("state", ["mismatch", "unlisted"])
def test_bad_source_suppresses_inactive(state):
    record = w.combine(sample(), "test", m.MAIN, state)
    assert record["rules"]["R02"]["status"] == "INACTIVE"
    assert all(
        r["supported"] == r["observed"] == "UNKNOWN" for r in record["rules"].values()
    )


def test_traps_and_confirmation():
    rows = sample()
    record = w.combine(rows, "test", m.MAIN)
    assert set(record["rules"]) == set(CODES)
    assert set(record["probes"]) == set(PLAN["traps"])
    assert record["probes"]["R25"]["decision"] == "UNKNOWN"
    assert all(x["rule"] in CODES for x in record["review"]["demands"])
    raw = [event(1, "A_Create Application")]
    pred, _, _, traps = b.predict(raw)
    assert pred["strict"]["R20"] == "SATISFIED"
    assert all(x["refused"] == 1 for x in b.probes(raw, traps).values())
    assert all(record["rules"][k]["capability"] == "confirm_or_review" for k in CONFIRM)


@pytest.mark.parametrize("act", ["A_Concept", "A_Denied", "A_Create Application"])
def test_trigger_exposure(act):
    rows = [event(8, act)]
    for fault in ("F1", "F7"):
        assert list(b.candidates(rows, fault)) == [(8, ())]
        assert b.mutate(rows, fault, {8: None}, 401) == []


def test_mutations_no_single_target_marker():
    rows = sample() + [
        event(23, m.CREATE, "Z", when=-1),
        event(24, "O_Returned", "A", when=4),
    ]
    changed = b.mutate(rows, "F9", {6: "Z"}, 401)
    assert changed[6]["OfferID"] == "Z" and changed[-1]["MonthlyCost"] == 10
    assert not any(t[d4.ACT] == "O_Returned" for t in changed)
    assert (
        len({pv.trace(b.mutate(rows, "F7", {6: None}, s)) for s in (401, 402, 403)}) > 1
    )


def test_denominators():
    truth = dict.fromkeys(CODES, "SATISFIED")
    truth["R05"] = "VIOLATION"
    truth["R09"] = "VIOLATION"
    clean = {k: dict(truth) for k in met.ARMS}
    current = {
        "observed": truth | {"R05": "SATISFIED", "R09": "INACTIVE", "R03": "VIOLATION"},
        "trace": truth,
    }
    values = met.counts(truth, current, clean, "observed")
    assert values["silent_misses"] == values["inactive_misses"] == 1
    assert values["positive_reference"] == 16 and values["false_alarms"] == 0
    assert met.summary(values)["risk_changed"] == 1
    assert met.summary({})["risk_changed"] is None
    assert met.summary(values)["risk_trace_changed"] is None
    groups = {k: dict.fromkeys(met.ARMS, values) for k in ("a", "b")}
    assert met.clustered(groups)["arms"]["observed"]["intervals"]["risk_changed"][
        "percentile_95"
    ] == [1, 1]


def test_smoke():
    logs = {"app": sample()}
    report = b.evaluate(logs, StringIO())
    assert len(report["scenarios"]) == 136
    assert len(report["clean_by_rule"]) == 22
    assert len(report["pooled_selected"]) == 46
    assert "implementation_consistency" in report["scenarios"]["clean"]["all"]["trace"]
    assert set(report["scenarios"]["clean"]["traps_selected"]) == set(PLAN["traps"])
    typed = {"app": w.prior.observations(sample())}
    assert not l.rank(typed["app"], l.models_for(typed, typed, True)["app"])
    assert len(l.evaluate(typed, typed, True)["trials"]) == 10


def test_seeds_and_threshold():
    import numpy as np

    examples = [([[float(i)] * 14 for i in range(2)], 0)]
    assert not np.array_equal(
        l._train_mlp(examples, 1)[1], l._train_mlp(examples, 2)[1]
    )
    assert not np.array_equal(l._initialize(1)[0], l._initialize(2)[0])
    assert (
        l._calibrate([(i, np.array([0.0, 0.0]), 0) for i in range(10)])["threshold"]
        is None
    )


def test_id_only_and_pinning(monkeypatch, tmp_path):
    paths = [tmp_path / "a", tmp_path / "b"]
    for p in paths:
        p.write_bytes(b"fake")
    monkeypatch.setattr(cohort.d4, "source_exclusions", lambda paths: {"excluded"})
    monkeypatch.setattr(c, "check_sha", lambda path, sha: path)

    def fake(path, columns):
        import pandas as pd

        assert columns == [d4.CASE]
        return pd.DataFrame(
            {
                d4.CASE: ["dev"]
                if path == d4.DEV_LOG
                else ["dev", "excluded", *map(str, range(512))]
            }
        )

    monkeypatch.setattr(cohort.pd, "read_parquet", fake)
    stamp = cohort.commitment(paths)
    assert stamp["size"] == 512 and "ids" not in stamp
    monkeypatch.setattr(cohort, "FILE", tmp_path / "sample.json")
    c.dump(cohort.FILE, stamp)
    assert cohort.verify(paths, "fake") == stamp


def test_no_entry_without_pin(monkeypatch):
    monkeypatch.setattr(r.old.old, "dataset", lambda *args: pytest.fail("Opened data"))
    with pytest.raises(ValueError):
        r.run(Namespace(), "wrong", True, False)
    with pytest.raises(SystemExit):
        parser().parse_args(
            ["--lock-sha256", "x", "heldout-test", "--review-protocols", "a", "b"]
        )
    for root in (r.HOME, r.old.BASE):
        with pytest.raises(ValueError):
            r.separate(root)
    with pytest.raises(ValueError):
        execute(Namespace(lock_sha256="", cmd="dev"))


def test_legacy_replay_if_available():
    path = r.old.BASE / "dev/ledger.jsonl"
    if not path.is_file() or not r.LOCK.exists():
        pytest.skip("Frozen development replay runs after lock")
    logs = r.old.old.dataset(None, False)[0]
    assert b.regressions(logs, path) == {"R05": 9, "R09": 10, "R16": 2, "R25": 17}
