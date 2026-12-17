"""Independent regression tests on synthetic data. No official datasets or LLM calls."""

import runpy
from copy import deepcopy
from itertools import permutations

import pandas as pd
import pytest

from scripts.run_loan_v31 import main
from src.evaluation.loan_compliance import iter_evidence_graphs
from src.loan_v3 import common, d4
from src.loan_v3.queue import event_rows
from src.loan_v31 import (
    acquisition,
    benchmark,
    dataset,
    evidence,
    release,
    study,
    workflow,
)

core = runpy.run_path(str(common.ROOT / "tests/test_loan_v3_core.py"))
human = runpy.run_path(str(common.ROOT / "tests/test_loan_v3_human.py"))
events = core["events"]
table = core["table"]
stamp = core["stamp"]
RANKS = {"create": {d4.CREATE: 1.0}, "support": {d4.RETURN: 1.0}}


def test_conflicting_partial_duplicate_reaches_graph():
    f = table().iloc[[0, 0, 6]].copy()
    f["EventID"] = ["e", "e", "a"]
    f["OfferID"] = ["x", None, "x"]
    f["CreditScore"] = ["700", "0", None]
    data = event_rows(next(iter_evidence_graphs(f, {}, {}))["nodes"])
    for rows in permutations(data):
        answer = evidence.assess(rows)[0]
        assert answer["status"] == "CONFLICT"
        assert len(answer["witnesses"]) == 3
        assert answer["signal"] is None
        assert answer["observed_score_signs"] == ["POSITIVE", "ZERO"]


def test_same_sign_conflict_and_future():
    rows = events()
    rows[0]["score"] = "700"
    other = dict(rows[0], score="100")
    answer = evidence.assess([other, *rows])[0]
    assert answer["status"] == "CONFLICT" and answer["observed_score_signs"] == [
        "POSITIVE"
    ]
    assert evidence.assess([*rows, dict(other, time=stamp(8))]) == evidence.assess(rows)


def test_unknown_identity_never_confirmed_by_same_sign():
    rows = events()
    rows[-1]["offer_id"] = None
    rows[0]["score"] = "100"
    p = evidence.assess(rows)[0]
    assert not p["confirmed"] and p["status"] == "INSUFFICIENT"
    assert "UNKNOWN" in p["possible_signals"]


@pytest.mark.parametrize(
    "bad", ["1__2", "_0_", "NaN", "inf", "-1", "1.2.3", "1e100000", ""]
)
def test_bad_scores(bad):
    rows = events()
    rows[0]["score"] = bad
    assert evidence.assess(rows)[0]["status"] == "INSUFFICIENT"


def test_missing_anchor_date():
    rows = events()
    rows[-1]["time"] = None
    assert evidence.assess(rows)[0]["requests"] == [["dated_acceptance"]]
    rows[-1]["time"] = stamp(7)
    assert evidence.assess(rows)[0]["status"] == "ZERO"


@pytest.mark.parametrize("missing", ["unknown", "N/A", "-", "null", " "])
def test_unknown_id_never_hashed(missing):
    f = table()
    f.loc[f["EventID"] == "x", "EventID"] = missing
    f.loc[f["OfferID"] == "x", "OfferID"] = missing
    assert dataset.extract(f) == "missing_identity"


def test_tied_group_and_lifecycle():
    f = table()
    other = f.iloc[[0]].copy()
    other[d4.TIME] = f.iloc[-1][d4.TIME]
    assert (
        dataset.extract(pd.concat([f, other]))
        == dataset.extract(pd.concat([other, f]))
        == "ambiguous_creation"
    )
    f.loc[4, [d4.ACT, d4.LIFE]] = [d4.ACCEPT, None]
    assert dataset.extract(f) == "ambiguous_acceptance"


def test_one_blind_per_case_dedup_and_scope(tmp_path):
    f = pd.concat([table("one"), table("two")])
    with pytest.raises(ValueError, match="after deduplication"):
        dataset.build(f, limit=2)
    items, design = dataset.build(f)
    assert len(items) == design["applications"] == 1
    p = tmp_path / "inputs"
    release.prepare_inputs(p, items, design, "pin")
    release.validate_inputs(p, items, design, "pin")
    (q,) = list((p / "queries").glob("*.json"))
    data = common.read(q)
    assert all(e["score"] is None for e in data["events"])
    assert not next(e for e in data["events"] if e["activity"] == d4.ACCEPT)["offer_id"]
    assert "reference" not in str(data)
    assert (
        main(["review-step", "--query", str(q), "--out", str(tmp_path / "first.json")])
        == 0
    )
    assert common.read(tmp_path / "first.json")["next"] == "acceptance_record"
    q.write_text("{}", encoding="utf8")
    with pytest.raises(ValueError, match="changed"):
        release.validate_inputs(p, items, design, "pin")


@pytest.mark.parametrize("order", [list("bcda"), ["x", "x"], [None]])
def test_scorer_budget(order):
    with pytest.raises(ValueError, match="budget"):
        benchmark.ranking_hit(order, "a")


def test_controlled_pairs():
    result = benchmark.synthetic(RANKS)
    assert result["methods"]["last_return"]["both_correct"] == 0
    for name in ("B5", "B6", "sql_guard"):
        assert result["methods"][name]["both_correct"] == 40
        assert result["methods"][name]["unsafe"] == 0
    for name in ("B5", "B6"):
        assert result["methods"][name]["exact_witnesses"] == 80
        assert result["requests"][name + "_exact"] == 32


def test_recovery_and_unknown_document():
    source = events()
    view = dataset.blind(source)
    original = deepcopy(view)
    docs = acquisition.vault(source)
    assert acquisition.minimum_reads(view, docs, 2) == 2
    outcome = acquisition.session(view, docs, 2)
    assert outcome["stop"] == "resolved" and outcome["proof"]["status"] == "ZERO"
    assert outcome["history"][1]["request"] == "creation/x"
    assert acquisition.session(view, docs, 1)["stop"] == "budget"
    assert acquisition.session(view, {}, 2)["stop"] == "refer"
    assert view == original
    assert acquisition.session(view, docs, 2, "fixed_return")["stop"] != "resolved"
    assert acquisition.session(view, docs, 2, "checklist")["stop"] == "resolved"


def test_acquisition_conflict_multifield_and_wrong_scope():
    source = events()
    view = dataset.blind(source)
    view[-1]["time"] = None
    vault = acquisition.vault(source)
    assert acquisition.session(view, vault, 2)["stop"] == "resolved"
    view[-1]["time"] = stamp(6)
    assert acquisition.session(view, vault, 2)["stop"] == "conflict"
    vault["acceptance_record"]["event_id"] = "unrelated"
    with pytest.raises(ValueError):
        acquisition.session(view, [{"request": "bogus", "document": None}], 2, "manual")


def test_recheck(tmp_path):
    data = [dict(e, event_node=e["event_id"]) for e in events()]
    data[-1]["offer_id"] = None
    case = {"case_id": "c", "events": data}
    path = tmp_path / "receipt"
    path.write_text("proof", encoding="utf8")
    keys = {"case_id": "c", "offer_id": "x", "transaction_id": "tx"}
    form = dict(
        **keys,
        event_node="a",
        event_id="a",
        time=stamp(7),
        reviewer="R1",
        reviewed_at=stamp(9),
        basis="Matched original",
        documents=[
            dict(
                **keys,
                role="acceptance_record",
                file="receipt",
                sha256=common.digest(path),
            )
        ],
    )
    assert workflow.resolution(case, [form], tmp_path)[0]["after"]["status"] == "ZERO"
    for bad in ({"reviewer": "N/A"}, {"basis": "unknown"}, {"transaction_id": "-"}):
        with pytest.raises(ValueError):
            workflow.resolution(case, [form | bad], tmp_path)


def test_fallback_requires_both_matching_documents():
    view = dataset.blind(events())
    docs = acquisition.vault(events())
    docs["acceptance_record"] = None
    docs["transaction_bridge"] = {"transaction_id": "tx", "event_id": "a"}
    docs["signed_offer"] = {"transaction_id": "tx", "offer_id": "x"}
    out = acquisition.session(view, docs, 4, alternatives=True)
    assert out["stop"] == "resolved" and out["cost"] == 4
    assert out["history"][1]["result"] == "pending_link"
    assert acquisition.session(view, docs, 4)["stop"] == "refer"
    docs["signed_offer"]["transaction_id"] = "other"
    assert acquisition.session(view, docs, 4, alternatives=True)["stop"] == "conflict"


def test_strong_fixed_control_and_rank_without_scores():
    items, _ = dataset.build(table())
    a = list(benchmark.predictions(items, RANKS))
    switched = deepcopy(items)
    for event in switched[0]["events"]:
        if event["score"] is not None:
            event["score"] = "0" if float(event["score"]) else "700"
    b = list(benchmark.predictions(switched, RANKS))
    assert a[0]["masked"] == b[0]["masked"]
    assert a[0]["score_aware"] != b[0]["score_aware"]
    assert a[0]["policies"]["fixed_return"]["stop"] != "resolved"
    a[0]["masked"]["B6"]["candidates"] = list("abcd")
    with pytest.raises(ValueError, match="budget"):
        benchmark.score(items, a)


def test_future_or_incompatible_reference():
    case = {"events": [dict(e, raw_offer_id=e["offer_id"]) for e in events()]}
    case["events"].append(dict(case["events"][0], time=stamp(8)))
    for ref in (
        {"answer": "zero", "supports": [[0, 6, 7]]},
        {"answer": "conflict", "supports": [[0, 6]]},
        {"answer": "positive", "supports": [[0, 6]]},
    ):
        assert study.problems(case, 6, dict(ref, basis="Observed"))


def test_reference_detects_omitted_counterevidence():
    rows = [
        d4.record(d4.CREATE, stamp(1), "e", "x", "700"),
        d4.record(d4.CREATE, stamp(1), "e", None, "0"),
        d4.record(d4.ACCEPT, stamp(2), "a", "x"),
    ]
    case = {"events": [dict(e, raw_offer_id=e["offer_id"]) for e in rows]}
    answer = {"answer": "positive", "supports": [[0, 2]], "basis": "Source"}
    assert "counterevidence_in_visible_rows" in study.problems(case, 2, answer)
    rows[1]["time"] = stamp(3)
    case["events"][1]["time"] = stamp(3)
    assert not study.problems(case, 2, answer)


def test_no_credit_for_abstention():
    rows = {
        "a": [
            {
                "answer": "uncertain",
                "reference": "uncertain",
                "correct": True,
                "support_ok": True,
                "seconds": 5,
            }
        ]
    }
    stats = study.summary(rows, 10)
    assert stats["resolved_per_allocated_hour"] == 0
    assert (
        stats["correct_referrals"] == 1
        and stats["unsafe_per_claiming_application"] is None
    )


def test_consensus_wrong_offer_must_be_adjudicated(tmp_path):
    def run(*args):
        return main(list(map(str, args)))

    data = []
    for name in ["app_A", "app_B"]:
        f = table(name).iloc[[0, 2, 6]].copy()
        f["CreditScore"] = ["700", "0", None]
        f["OfferID"] = ["x", "y", "x"]
        f["case:ApplicationType"] = "New credit"
        data.append(f)
    path = tmp_path / "data.parquet"
    pd.concat(data).to_parquet(path, index=False)
    assert run("workflow", "--events", path, "--out", tmp_path / "run") == 0
    q = tmp_path / "run/review/queue.jsonl"
    folder = tmp_path / "study"
    assert (
        run(
            "human-prepare",
            "--queue",
            q,
            "--reviewers",
            "r1",
            "r2",
            "--references",
            "a",
            "b",
            "--adjudicator",
            "c",
            "--out",
            folder,
            "--budget-seconds",
            30,
        )
        == 0
    )
    for key in ("reference_1", "reference_2"):
        human["edit"](
            folder / key,
            lambda r, i: r.update(answer="zero", evidence_rows="1 2", basis="fixture"),
        )
    args = ["--study", folder, "--design-sha256", common.read(folder / "design.sha256")]
    assert run("human-adjudicate", *args) == 0
    packet = common.read(folder / "adjudication/disputes.json")["packet"]
    assert (
        len(packet["questions"]) == 2
        and "wrong_offer" in packet["questions"][0]["checks"]
    )
    assert run("human-seal", *args) == 1
    assert not (folder / "gold.json").exists()

    def correct(row, _):
        row.update(answer="positive", evidence_rows="0 2", basis="corrected")
        if "seconds" in row:
            row["seconds"] = "1"

    human["edit"](folder / "adjudication", correct)
    assert run("human-seal", *args) == 0
    for key in common.read(folder / "design.json")["packets"]:
        human["edit"](folder / key, correct)
    out = tmp_path / "results.json"
    assert (
        run(
            "human-score",
            *args,
            "--gold-sha256",
            common.read(folder / "gold.sha256"),
            "--out",
            out,
        )
        == 0
    )
    assert common.read(out)["arms"]["assisted"]["resolved_applications"] == 2
