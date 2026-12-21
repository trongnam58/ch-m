import json
from dataclasses import replace
from pathlib import Path

import pytest

from research.bpic841.utility import audience
from v5.graph import catalog
from v55 import policy
from v80.core import Case
from v86.workflow import Access
from v87 import __main__ as cli
from v87 import integrity, synthetic, workflow
from v87.stress import predict


def access(rows):
    view = audience(
        "SYNTHETIC", frozenset(catalog()), frozenset(r["EventID"] for r in rows)
    )
    return Access(
        replace(view, fields=frozenset({"activity", "predicate", "lifecycle"})), True
    )


def seal(rows):
    fields = tuple(integrity.projections(Case(rows)).items())
    return integrity.Snapshot("SYNTHETIC", "test", 0, 10, "authority", fields)


def checked(rows, seal):
    return workflow.inspect(
        rows, now=1, batch_id="test", snapshot=seal, trusted=seal.__eq__
    )


def test_no_snapshot_no_export_and_matching_snapshot_not_a_ledger():
    rows = synthetic.example()
    assert not workflow.inspect(rows, now=1)["verified_export"]
    s = seal(rows)
    result = checked(rows, s)
    assert "R12" in result["verified_export"]
    assert "R21" not in result["verified_export"]
    assert result["source_queue"]["R21"]
    records, links = synthetic.documents(rows)
    r = workflow.inspect(
        rows,
        now=1,
        batch_id="test",
        snapshot=s,
        records=records,
        receipts=links,
        registry=synthetic.REGISTRY,
        trusted=tuple(records + links + [s]).__contains__,
    )
    assert set(r["verified_export"]) >= {"R14", "R20", "R21"}


def test_financial_change_blocks_only_affected_projection():
    rows = synthetic.example()
    s = seal(rows)
    rows[1]["MonthlyCost"] = -1
    result = checked(rows, s)
    assert result["decisions"]["R21"] == policy.UNK
    assert "export_mismatch" in result["exceptions"]["R21"]
    assert "R12" in result["verified_export"]
    _, _, equal, all_equal = predict(rows, dict(s.fields))
    assert not all_equal and equal == {k for k, v in result["integrity"].items() if v}


@pytest.mark.parametrize(
    "which",
    ["batch", "issuer", "other_case", "invalid", "duplicate", "expired", "trust"],
)
def test_snapshot_cannot_be_reused_across_scope(which):
    rows = synthetic.example()
    s = seal(rows)
    invalid = {
        "batch": replace(s, batch="stale"),
        "issuer": replace(s, issuer=""),
        "other_case": replace(s, case="OTHER"),
        "invalid": replace(s, fields=(("R99", "x"),)),
        "duplicate": replace(s, fields=s.fields + s.fields),
        "expired": replace(s, valid_until=1),
        "trust": s,
    }[which]
    with pytest.raises(ValueError):
        workflow.inspect(
            rows,
            now=1,
            snapshot=invalid,
            batch_id="test",
            trusted=lambda _: which != "trust",
        )


def test_fold_keeps_case_amount_replicas_in_scope():
    rows = synthetic.example()
    s = seal(rows)
    rows[1]["case:RequestedAmount"] = 301
    r = checked(rows, s)
    assert not r["integrity"]["R20"]
    assert "export_mismatch" in r["exceptions"]["R20"]


def test_receipt_not_visible_in_recipient_projection():
    rows = synthetic.example()
    logs = {"SYNTHETIC": rows}
    a = access(rows)
    records, links = synthetic.documents(rows)
    result = workflow.batch(
        logs,
        [a],
        now=1,
        budget=100,
        records=records,
        receipts=links,
        registry=synthetic.REGISTRY,
        trusted=tuple(records + links).__contains__,
    )
    assert result["kind"] == "batch"
    view = result["worklists"][0]
    assert view["decisions"]["R14"] == policy.YES
    assert not view["finance_pending"]
    assert len(view["cards"]) == result["manual_schedule"]["lookups"]
    text = json.dumps(result)
    for secret in (
        "SYNTHETIC",
        "acceptance",
        "export-manifest",
        "independent",
        "EUR",
        "MonthlyCost",
        links[0].request.revision,
    ):
        assert secret not in text
    hidden = replace(a, derived=False)
    restricted = workflow.batch(logs, [hidden], now=1, budget=100, records=records)
    assert restricted["kind"] == "checklist" and "worklists" not in restricted
    assert workflow.batch(logs, [a, a], now=1, budget=100) == {"kind": "withheld"}


def test_revocation_and_actor_conflicts_block_before_lookup():
    rows = synthetic.example()
    a = access(rows)
    rows[0]["org:resource"] = a.audience.subject

    def forbidden(*args, **kwargs):
        raise AssertionError("No archive access expected")

    result = workflow.assist(
        rows,
        a,
        {},
        now=1,
        budget=1,
        attempted=(),
        fetch=forbidden,
        trusted=forbidden,
        prices={},
    )
    assert result == {"spent": 0, "public": {"kind": "withheld"}}
    rows[0].pop("org:resource")
    expired = replace(a, audience=replace(a.audience, valid_until=1))
    assert workflow.batch({"SYNTHETIC": rows}, [expired], now=1, budget=1) == {
        "kind": "withheld"
    }


@pytest.mark.parametrize(
    "args",
    [
        ["heldout"],
        ["dev", "--split", "d4"],
        ["dev", "--budget", "1"],
        ["review"],
        ["verify", "--grant", "dummy"],
    ],
)
def test_cli_has_no_reserved_cohort_or_new_evidence_argument(args, monkeypatch):
    monkeypatch.setattr(
        cli.baseline, "inputs", lambda: pytest.fail("Unexpected input access")
    )
    with pytest.raises(SystemExit):
        cli.run(args)


def test_synthetic_does_not_need_bpic(monkeypatch):
    monkeypatch.setattr(
        cli.baseline, "inputs", lambda: pytest.fail("Unexpected input access")
    )
    assert cli.run(["synthetic"])["status"] == "PASS"


def test_run_rejects_extra_files_or_different_digest(tmp_path):
    path = Path(tmp_path).resolve()
    for f in cli.FILES:
        (path / f).write_bytes(b"{}")
    (path / "manifest.json").write_bytes(b"{}")
    with pytest.raises(ValueError, match="Invalid dev receipt"):
        cli.verify(path, {})
    (path / "unexpected").touch()
    with pytest.raises(ValueError, match="Unexpected run files"):
        cli.verify(path, {})
