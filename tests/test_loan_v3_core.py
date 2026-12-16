"""Blind D4 stress tests with synthetic data. No access to a reserved cohort."""

import json
from copy import deepcopy
from itertools import combinations

import pandas as pd
import pytest

from scripts.run_loan_v3 import main
from src.loan_v3 import d4, experiment, metrics, release
from src.loan_v3.adjudication import resolution
from src.loan_v3.common import CONFIG, digest, dump, read
from src.loan_v3.reasoning import minimal_requests, review_signals


def stamp(day):
    return f"2016-01-{day:02d}T00:00:00Z"


def events():
    return [
        d4.record("O_Create Offer", stamp(1), "x", None, "0"),
        d4.record("O_Created", stamp(2), "e1", "x"),
        d4.record("O_Create Offer", stamp(3), "y", None, "850"),
        d4.record("O_Created", stamp(4), "e2", "y"),
        d4.record("O_Returned", stamp(5), "r1", "x"),
        d4.record("O_Returned", stamp(6), "r2", "y"),
        d4.record("O_Accepted", stamp(7), "a", "x"),
    ]


def table(case="case1"):
    return pd.DataFrame(
        [
            {
                d4.CASE: case,
                d4.ACT: e["activity"],
                d4.LIFE: e["lifecycle"],
                d4.TIME: pd.Timestamp(e["time"]),
                "OfferID": e["offer_id"],
                "EventID": e["event_id"],
                "CreditScore": e["score"],
                "Selected": True,
                "Accepted": False,
                "secret": case,
            }
            for e in events()
        ]
    )


def signal(rows):
    return review_signals(rows)[0]


def test_no_followup_leaks_into_historical_decision():
    rows = events()
    expected = signal(rows)
    rows.append(d4.record(d4.CREATE, stamp(8), "x", "y", "700"))
    assert signal(rows) == expected
    assert expected["status"] == "ZERO"
    rows[0]["time"] = stamp(7)
    assert signal(rows)["status"] == "INSUFFICIENT"
    rows[0]["time"] = None
    assert signal(rows)["gaps"] == ["time"]


def test_duplicate_anchors_with_incompatible_owners():
    rows = events()
    rows.append(dict(rows[-1], offer_id="y"))
    assert all(
        x["status"] == "CONFLICT" and not x["confirmed"] for x in review_signals(rows)
    )


def test_one_creation_cannot_be_owned_by_two_offers():
    rows = events()
    rows[0].update(event_id="duplicate", offer_id="x")
    rows[2].update(event_id="duplicate", offer_id="y")
    rows.append(dict(rows[-1], event_id="b", offer_id="y", time=stamp(8)))
    for item in review_signals(rows):
        assert item["status"] == "CONFLICT" and item["confirmed"] is None
        assert item["gaps"] == ["conflicting_owner"]


def test_pinned_review_exclusions_require_both_exact_packets(tmp_path, monkeypatch):
    one, two = tmp_path / "pilot", tmp_path / "independent"
    for name, case in [(one, "a"), (two, "b")]:
        dump(
            name,
            {
                "events_sha256": CONFIG["official_sha256"],
                "seed": name.name,
                "selected_case_ids": [case],
            },
        )
    with pytest.raises(ValueError):
        d4.review_exclusions([one, two])
    monkeypatch.setattr(
        d4, "REVIEW_PROTOCOLS", {digest(x): (x.name, 1) for x in (one, two)}
    )
    assert d4.review_exclusions([two, one]) == {"a", "b"}
    with pytest.raises(ValueError):
        d4.review_exclusions([one, one])
    two.write_text("{}")
    with pytest.raises(ValueError):
        d4.review_exclusions([one, two])


@pytest.mark.parametrize("bad", ["", None, "N/A", "unknown", "null"])
def test_missing_lifecycle_or_identifier_abstains(bad):
    for i, field in [
        (0, "lifecycle"),
        (-1, "lifecycle"),
        (-1, "event_id"),
        (0, "score"),
    ]:
        rows = events()
        rows[i][field] = bad
        assert signal(rows)["status"] == "INSUFFICIENT"


def test_observation_is_not_identity_even_after_hiding_correct_return():
    rows = events()
    rows[-1]["offer_id"] = None
    rows = [e for e in rows if e["event_id"] != "r1"]
    v = signal(rows)
    assert v["status"] == "INSUFFICIENT" and v["confirmed"] is None
    assert v["candidates"][0] == "y"
    assert set(v["possible_signals"]) == {"ZERO", "POSITIVE", "UNKNOWN"}
    assert all(e[1] == "CANDIDATE_FOR" for e in v["candidate_edges"])


def test_minimum_plan_independent_exhaustive_oracle():
    rules = {"one": [["a"], ["b", "c"]], "two": [["a", "d"], ["b"]]}
    costs = {"a": 1, "b": 4, "c": 1, "d": 2}

    def enough(subset):
        return all(
            any(set(option) <= subset for option in disjunction)
            for disjunction in rules.values()
        )

    sufficient = [
        set(g) for n in range(5) for g in combinations(costs, n) if enough(set(g))
    ]
    oracle = [s for s in sufficient if not any(t < s for t in sufficient)]
    got = minimal_requests(list(rules), rules=rules, costs=costs)
    assert {tuple(sorted(o)) for o in oracle} == set(map(tuple, got))
    assert got[0] == ["a", "d"]
    assert minimal_requests(list(rules), ["b", "c"], rules=rules, costs=costs) == []
    with pytest.raises(ValueError):
        minimal_requests(["unknown"])


def test_d4_single_blind_query_and_control_pairs():
    blind, refs, design = d4.build(table(), "dev")
    assert design["applications"] == 1 and design["items"] == 24
    assert all(
        set(r) == {"uid", "events"}
        and all(set(e) == set(CONFIG["visible"]) for e in r["events"])
        for r in blind
    )
    assert len({d4.canonical(r["events"]) for r in blind}) == len(blind)
    for g in refs:
        if g["scenario"] == "G7":
            assert len({w["latent_owner"] for w in g["worlds"]}) == 2
            assert all(w["observed_sha256"] == g["uid"] for w in g["worlds"])
    assert {g["status"] for g in refs if g.get("off_target")} == {"ZERO"}
    for name in CONFIG["specificity_controls"]:
        assert {g["off_target"] for g in refs if g["scenario"] == name} == {True, False}
    body = json.dumps(blind)
    assert not any(
        s in body for s in ['"Selected"', '"Accepted"', '"secret"', '"x"', '"case1"']
    )
    assert (blind, refs, design) == d4.build(table(), "dev")


def test_split_before_transformation_and_no_future():
    base = table()
    future = base.iloc[:1].copy()
    future[d4.TIME] = pd.Timestamp(stamp(12))
    future["OfferID"] = "z"
    data = pd.concat([base, future, table("other")])
    assert d4.build(data, "dev", excluded={"other"})[:2] == d4.build(base, "dev")[:2]
    with pytest.raises(ValueError):
        d4.build(base, "dev", excluded={"case1"})
    with pytest.raises(ValueError):
        d4.build(base, "dev", limit=2)


def test_symbolic_outcomes_and_minimum_requests_independent_of_neural_ranking():
    blind, gold, _ = d4.build(table(), "dev")
    ranks = {
        "create": {d4.CREATE: 1.0},
        "support": {d4.RETURN: -1.0, "O_Created": 0.99},
    }
    preds = list(experiment.predict(blind, ranks))
    assert preds == list(reversed(list(experiment.predict(reversed(blind), ranks))))
    report = metrics.score(gold, preds, bootstrap=5)
    strata = report["methods"]["B5"]["by_group"]
    assert strata["on_target"]["n"] == strata["off_target"]["n"] == 7
    assert (
        strata["on_target"]["decisions"] == 0 and strata["off_target"]["decisions"] == 7
    )
    for method in ("B5", "B6", "sql_guard"):
        assert report["methods"][method]["all"]["grounded_accuracy"] == 1
    for method in ("B5", "B6"):
        assert report["methods"][method]["all"]["minimal_exact_when_needed"] == 1
        assert report["methods"][method]["invariance"]["status"] == 1
    with pytest.raises(ValueError):
        list(experiment.predict([dict(blind[0], scenario="G1")], ranks))
    assert all(
        len(v["candidates"]) <= CONFIG["budget"]
        for p in preds
        for v in p["methods"].values()
    )


def test_adjudication_rechecks_single_technical_link_without_changing_source(tmp_path):
    rows = [dict(e, event_node=e["event_id"]) for e in events()]
    rows[-1]["offer_id"] = None
    case = {"events": rows, "case_id": "c"}
    original = deepcopy(case)
    path = tmp_path / "doc"
    path.write_text("fixture")
    proof = {"case_id": "c", "offer_id": "x", "transaction_id": "tx"}
    form = {
        **proof,
        "event_node": "a",
        "event_id": "a",
        "time": stamp(7),
        "reviewer": "R",
        "reviewed_at": stamp(9),
        "basis": "fixture",
        "documents": [
            {
                **proof,
                "role": "acceptance_record",
                "file": "doc",
                "sha256": digest(path),
            }
        ],
    }
    answer = resolution(case, [form], tmp_path)[0]
    assert (
        answer["before"]["status"] == "INSUFFICIENT"
        and answer["after"]["status"] == "ZERO"
    )
    assert case == original
    case["events"].append(dict(rows[-1], event_node="other", event_id="other"))
    second = dict(
        form,
        event_node="other",
        event_id="other",
        offer_id="y",
        documents=[dict(form["documents"][0], offer_id="y")],
    )
    with pytest.raises(ValueError, match="transaction"):
        resolution(case, [form, second], tmp_path)
    with pytest.raises(ValueError):
        resolution(case, [dict(form, offer_id="y")], tmp_path)
    with pytest.raises(ValueError):
        resolution(case, [dict(form, documents=[])], tmp_path)
    path.write_text("changed")
    with pytest.raises(ValueError):
        resolution(case, [form], tmp_path)


def test_preflight_no_reserved_run_and_stale_lock(tmp_path, monkeypatch):
    monkeypatch.setattr(release, "LOCK", tmp_path / "lock.json")
    dump(release.LOCK, {"version": "wrong"})
    assert main(["preflight", "--root", str(tmp_path)]) == 1
    assert (
        main(
            [
                "workflow",
                "--events",
                str(tmp_path / "unused"),
                "--out",
                str(tmp_path / "output"),
            ]
        )
        == 1
    )
    assert not (tmp_path / "output").exists()
    assert not (tmp_path / "heldout_test").exists()


def test_release_rebuild_and_refusal_on_tamper(tmp_path, monkeypatch):
    if not d4.DEV_LOG.exists() or not experiment.DEFAULT_ENCODER.is_dir():
        pytest.skip("Local dev subset and offline encoder needed")
    monkeypatch.setattr(release, "LOCK", tmp_path / "test.json")
    dump(release.LOCK, release.sources())
    args = ["--root", str(tmp_path)]
    assert main(["prepare", *args]) == 0
    assert main(["prepare", *args]) == 1
    assert main(["run", *args]) == 0
    assert main(["preflight", *args]) == 0
    assert main(["preflight", *args, "--lock-sha256", "X"]) == 1
    assert main(["run", *args]) == 1
    report = tmp_path / "dev/results/metrics.json"
    report.write_text("{}")
    manifest = report.with_name("manifest.json")
    value = read(manifest)
    value["files"]["metrics.json"] = digest(report)
    manifest.write_text(json.dumps(value))
    assert main(["verify", *args]) == 1
    assert not (tmp_path / "heldout_test").exists()
