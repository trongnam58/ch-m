"""Integration and counterfactual limits without accessing the real evaluation split."""

from argparse import Namespace

import pandas as pd
import pytest

from scripts.run_loan_v32 import main, read_answers
from src.loan_v3 import common, d4
from src.loan_v32 import dataset, limits, release, workflow


def test_information_regret_decomposition():
    report = limits.report()
    for section in ("uniform", "one_missing"):
        for row in report[section]:
            for p in row["methods"].values():
                assert (
                    p["solved"]
                    + p["policy_gap"]
                    + row["hidden_information_gap"]
                    + row["insufficient_budget_even_with_hindsight"]
                    + row["missing_from_all_sources"]
                ) == row["n"]
                assert p["reads"] <= row["budget"] * row["n"]
    _, three, four = report["uniform"]
    assert three["online_optimum"] == {"solved": 64, "reads": 384}
    assert three["methods"]["v32"]["excess_reads_at_optimal_yield"] == 0
    assert three["methods"]["v31"]["excess_reads_at_optimal_yield"] == 192
    assert three["hidden_information_gap"] == 16 and four["hidden_information_gap"] == 0
    control = report["one_missing"][1]
    assert (
        control["online_optimum"]["solved"] == 4
        and control["hindsight_max_solved"] == 6
    )
    profiles = report["public_source_profiles"]
    assert (
        profiles["public_profile_optimum"]
        == profiles["profile_checklist"]
        == {"solved": 8, "reads": 24}
    )
    assert profiles["same_first_optimum"]["solved"] == 6


@pytest.mark.parametrize("invalid", [True, -1, 6, 1.5])
def test_bound_requires_finite_budget(invalid):
    with pytest.raises(ValueError):
        limits.limits(limits.special_cases((limits.R,)), invalid)


def fixture_table():
    rows = []
    for i, (activity, eid, offer, life, score) in enumerate(
        [
            (d4.CREATE, "x", "x", "start", "0"),
            (d4.CREATE, "x", "x", "complete", "0"),
            (d4.ACCEPT, "a", "x", "start", None),
            (d4.ACCEPT, "a", "x", "complete", None),
            ("O_Cancelled", "c", "x", "complete", None),
        ]
    ):
        rows.append(
            {
                d4.CASE: "one",
                d4.ACT: activity,
                d4.TIME: pd.Timestamp(f"2016-01-01T00:0{i}:00Z"),
                d4.LIFE: life,
                "EventID": eid,
                "OfferID": offer,
                "CreditScore": score,
            }
        )
    return pd.DataFrame(rows)


def test_blind_removes_side_channels_and_tails():
    df = fixture_table()
    events, owner, score = dataset.extract(df)
    assert (owner, score) == ("x", "0")
    assert [e["lifecycle"] for e in events] == ["complete", "complete"]
    events.append(
        dict(events[1], lifecycle="start", raw_offer_id="x", assistance=["sensitive"])
    )
    masked = dataset.blind(events)
    assert all(
        r["score"] is None and "raw_offer_id" not in r and "assistance" not in r
        for r in masked
    )
    assert all(r["offer_id"] is None for r in masked if r["activity"] == d4.ACCEPT)
    df.loc[3, "EventID"] = "x"
    assert dataset.extract(df) == "ambiguous_creation"


def test_lock_dev_inputs_check_tampering(tmp_path):
    items, design = dataset.build(fixture_table())
    path = tmp_path / "inputs"
    lock = release.check()
    release.prepare_inputs(path, items, design, lock)
    release.validate_inputs(path, items, design, lock)
    (query,) = (path / "queries").glob("*.json")
    query.write_text("{}", encoding="utf8")
    with pytest.raises(ValueError, match="Masked query"):
        release.validate_inputs(path, items, design, lock)
    with pytest.raises(ValueError, match="external lock"):
        release.check("0" * 64)


def test_preflight_never_accepts_a_reserved_selection():
    with pytest.raises(SystemExit):
        main(["preflight", "--split", "heldout_test"])
    # No cohort read is permitted before the explicit pins are validated.
    with pytest.raises(ValueError, match="Reserved split"):
        release.execute(
            Namespace(
                command="run",
                split="heldout_test",
                lock_sha256=None,
                exclude_protocol=[],
            )
        )


def test_costed_response_and_cross_check_cli(tmp_path):
    query = tmp_path / "q.json"
    uid = common.key("query", limits.VIEW)
    common.dump(query, {"uid": uid, "events": limits.VIEW})
    w = limits.World("x", "700", "0", frozenset(limits.ACTIONS))
    answers = [
        {"request": a, "document": w.reply(a)}
        for a in (limits.R, limits.X, limits.B, limits.S)
    ]
    costs = tmp_path / "prices.json"
    common.dump(costs, {"creation": 2})
    for label, alt in (("same", "x"), ("different", "y")):
        answers[-1]["document"]["offer_id"] = alt
        p = tmp_path / f"{label}.json"
        out = tmp_path / f"result-{label}.json"
        common.dump(p, {"uid": uid, "answers": answers})
        assert (
            main(
                [
                    "review-step",
                    "--require-crosscheck",
                    "--query",
                    str(query),
                    "--budget",
                    "5",
                    "--costs",
                    str(costs),
                    "--answers",
                    str(p),
                    "--out",
                    str(out),
                ]
            )
            == 0
        )
        outcome = common.read(out)
        assert outcome["cost"] == 5 and outcome["legal_decisions_added"] == 0
        assert outcome["stop"] == ("resolved" if alt == "x" else "conflict")
        assert len(outcome["proof"]["document_witnesses"]) == 4


def test_decimal_responses_and_invalid_fields(tmp_path):
    p = tmp_path / "response.json"
    p.write_text('{"score":1e-500}', encoding="utf8")
    assert read_answers(p)["score"].lower() == "1e-500"
    for s in ('{"score":0,"score":1}', '{"transaction_id":1.0}', '{"score":NaN}'):
        p.write_text(s, encoding="utf8")
        with pytest.raises(ValueError):
            read_answers(p)


def test_full_queue_is_identified():
    viewer = workflow.review_page()
    assert "EventID gốc" in viewer and "owner_verified" in viewer
    assert "observed_score_signs" in viewer and "KHÔNG DÙNG LÀM PHIẾU MÙ" in viewer


def test_windows_sharing_lock_is_retried_without_overwriting(tmp_path, monkeypatch):
    from src.loan_v32 import storage

    calls = []
    rename = storage.Path.rename

    def busy_once(path, target):
        calls.append(target)
        if len(calls) == 1:
            error = PermissionError("temporary lock")
            error.winerror = 5
            raise error
        return rename(path, target)

    monkeypatch.setattr(storage.Path, "rename", busy_once)
    monkeypatch.setattr(storage, "sleep", lambda _: None)
    path = tmp_path / "published"
    with storage.fresh(path) as draft:
        (draft / "test").write_text("ok", encoding="utf8")
    assert calls == [path, path]
    with pytest.raises(FileExistsError), storage.fresh(path):
        pytest.fail("Existing folder was not protected")
    assert (path / "test").read_text(encoding="utf8") == "ok"


def test_failed_run_is_not_published(tmp_path):
    from src.loan_v32 import storage

    with pytest.raises(ValueError), storage.fresh(tmp_path / "run") as draft:
        (draft / "part").touch()
        raise ValueError("interrupted")
    assert not list(tmp_path.iterdir())
