"""Release checks that run on generated events even in the source-only ZIP."""

import runpy
from argparse import Namespace

import pytest

from scripts.run_loan_v35 import main
from src.loan_v3 import common, d4
from src.loan_v35 import acquisition, benchmark, dataset, release, study, workflow

helpers = runpy.run_path(str(common.ROOT / "tests/test_v35_regression.py"))
A, X, frame, record, ranks, fill, setup_review, reveal = (
    helpers[k]
    for k in ("A", "X", "frame", "record", "ranks", "fill", "setup_review", "reveal")
)


def synthetic():
    rows = [
        record(d4.CREATE, 1, "x", None, "700"),
        record(d4.CREATE, 2, "y", None, "0"),
        A,
    ]
    items, design = dataset.build(frame("mock", rows))
    return items, dict(design, split="dev")


def test_cli_roundtrip_rejects_changed_output(tmp_path, monkeypatch):
    items, design = synthetic()

    def synthetic_source(path, split, exclude):
        assert split == "dev" and not exclude
        return items, design

    monkeypatch.setattr(dataset, "cohort", synthetic_source)
    monkeypatch.setattr(release.experiment, "rankings", lambda _: ranks)
    options = [
        "--root",
        str(tmp_path),
        "--split",
        "dev",
        "--lock-sha256",
        release.check(),
    ]
    for command in ("prepare", "run", "verify"):
        assert main([command, *options]) == 0
    out = tmp_path / "dev/results"
    report = common.read(out / "metrics.json")
    assert report["neural_study"]["paired_panels"]["natural"]["n"] == 1
    assert report["synthetic"]["methods"]["B5"]["unsafe"] == 0
    assert (
        report["information_limits"]["alternative_sources"]["bounds"]["independent"][
            "scenarios"
        ]
        == 27
    )
    assert report["legal_accuracy"] == report["human_effect"] == "not assessed"
    with (out / "metrics.json").open("a", encoding="utf8") as stream:
        stream.write(" ")
    assert main(["verify", *options]) == 1


@pytest.mark.parametrize("kind", ["query", "design", "extra_file"])
def test_masked_query_integrity(tmp_path, kind):
    items, design = synthetic()
    folder = tmp_path / "data"
    release.prepare_inputs(folder, items, design, "fixture")
    release.validate_inputs(folder, items, design, "fixture")
    query = next((folder / "queries").glob("*.json"))
    assert all(e["score"] is None for e in common.read(query)["events"])
    target = {
        "query": query,
        "design": folder / "design.json",
        "extra_file": folder / "queries/unexpected",
    }[kind]
    target.write_text("{}", encoding="utf8")
    with pytest.raises(ValueError):
        release.validate_inputs(folder, items, design, "fixture")


def test_release_guards_before_loading_data(monkeypatch):
    def forbidden(*args):
        pytest.fail("A rejected command reached the data loader")

    monkeypatch.setattr(dataset, "cohort", forbidden)
    with pytest.raises(ValueError, match="lock mismatch"):
        release.check("0" * 64)
    with pytest.raises(ValueError, match="Reserved split"):
        release.execute(
            Namespace(lock_sha256=None, command="prepare", split="heldout_test")
        )
    with pytest.raises(ValueError, match="separate"):
        release.execute(
            Namespace(
                lock_sha256=None,
                command="prepare",
                split="dev",
                root=release.previous.BASE,
            )
        )


@pytest.mark.parametrize("approve", [True, False])
def test_supplemental_review_of_initial_only(tmp_path, approve):
    args, design = setup_review(tmp_path, [X, dict(X, event_id="c"), A])
    gold = ("positive", "verified_creation", "0 2")
    alternative = ("positive", "verified_creation", "1 2")
    reveal(args, design, gold, alternative)
    for key in design["packets"]:
        fill(args.study / "second" / key, gold)
    study.score(args)
    first = common.read(args.out)
    assert not first["final"] and first["pending_blind_review"]["questions"] == 4
    folder = args.out.parent / first["pending_blind_review"]["directory"]
    fill(folder, alternative if approve else ("reject", "Different evidence", ""))
    args.provisional = args.out
    args.provisional_sha256 = common.digest(args.out)
    args.review_answers_sha256 = common.digest(folder / "answers.csv")
    args.out = tmp_path / "final.json"
    study.finalize(args)
    final = common.read(args.out)
    assert final["final"] and final["pending_blind_review"] is None
    assert final["approved_candidates"] == (4 if approve else 0)
    for pair in final["cases"].values():
        for arm in pair.values():
            (entry,) = arm["results"]
            assert entry["correct"] and not entry["initial"]["pending"]
            assert entry["initial"]["correct"] is approve


def test_identical_anchor_copies_stay_in_queue_only(tmp_path):
    args, design = setup_review(tmp_path, [X, A, A])
    assert (
        design["duplicate_anchors_collapsed"] == 4
        and design["excluded_tied_first"] == 0
    )
    assert len(common.lines(args.queue)[0]["events"]) == 3
    blind = common.lines(args.study / "reference_1/evidence.jsonl")
    assert all(len(c["events"]) == 2 and len(c["triggers"]) == 1 for c in blind)


def test_mandatory_crosscheck_needs_all_three_documents():
    from src.loan_v32 import limits

    r, b, s, *_ = limits.ACTIONS
    docs = helpers["documents"]()
    rows = [dict(limits.VIEW[0], score="700"), dict(limits.VIEW[-1], offer_id="x")]
    for missing in (r, b, s, None):
        available = {k: v for k, v in docs.items() if k != missing}
        out = acquisition.session(rows, available, 3, require_crosscheck=True)
        assert out["proof"]["scope_complete"] is (missing is None)
        assert (out["stop"] == "resolved") is (missing is None)
        assert out["cost"] == sum(row["cost"] for row in out["history"])


def test_invalid_documents_cannot_change_ownership(tmp_path):
    case = {
        "case_id": "app",
        "events": [dict(X, event_node="c"), dict(A, event_node="a", offer_id=None)],
    }
    link = {
        "event_node": "a",
        "event_id": A["event_id"],
        "time": A["time"],
        "reviewer": "r",
        "case_id": "app",
        "offer_id": "x",
        "transaction_id": "tx",
        "reviewed_at": "2016-01-02T00:00:00Z",
        "basis": "receipt",
        "documents": [],
    }
    with pytest.raises(ValueError, match="Inadequate"):
        workflow.resolution(case, [link], tmp_path)
    with pytest.raises(ValueError, match="review time"):
        workflow.resolution(case, [dict(link, reviewed_at=X["time"])], tmp_path)
    with pytest.raises(ValueError, match="unknown candidate"):
        workflow.resolution(case, [dict(link, offer_id="unknown-offer")], tmp_path)
    assert case["events"][1]["offer_id"] is None


def test_legacy_multi_and_competing_are_separate():
    [item], _ = dataset.build(
        frame(
            "mock",
            [
                record(d4.CREATE, 1, "x", None, "700"),
                record(d4.CREATE, 3, "y", None, "0"),
                A,
            ],
        )
    )
    preds = list(benchmark.predictions([item], ranks))
    report = benchmark.score([item], preds, ranks=ranks)
    assert report["ranking"]["multi"]["B6"]["n"] == 1
    assert report["ranking"]["non_competing"]["B6"]["n"] == 1
    assert "competing" not in report["ranking"]
