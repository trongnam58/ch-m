"""Regression and falsification checks for the v3.2 experiment, synthetic inputs only."""

import runpy
from copy import deepcopy

import pytest

from src.loan_v3 import common, d4
from src.loan_v32 import RANKING_K, READ_BUDGET, benchmark, dataset, sql
from src.loan_v32.evidence import assess

CORE = runpy.run_path(str(common.ROOT / "tests/test_loan_v3_core.py"))
stamp, table = CORE["stamp"], CORE["table"]
RANKS = {"create": {d4.CREATE: 1.0}, "support": {d4.RETURN: 1.0}}


def records():
    items, _ = dataset.build(table())
    return items


@pytest.mark.parametrize(
    "value,expected",
    [
        ("1e-500", "POSITIVE"),
        ("-0.0", "ZERO"),
        ("0e500", "ZERO"),
        ("1.00000000000000000000001", "POSITIVE"),
        ("-1", "INSUFFICIENT"),
        ("NaN", "INSUFFICIENT"),
    ],
)
def test_sql_compares_exact_score_as_decimal(value, expected):
    rows = [
        d4.record(d4.CREATE, stamp(1), "e", "x", value),
        d4.record(d4.ACCEPT, stamp(3), "a", "x"),
    ]
    assert sql.check(rows)["status"] == assess(rows)[0]["status"] == expected
    assert sql.check(rows)["witnesses"] == ["row:0", "row:1"]


@pytest.mark.parametrize("value", ["1e-500", "1e500"])
def test_exact_projection_preserves_signs_and_raw_conflicts(value):
    rows = [
        d4.record(d4.CREATE, stamp(1), "x", None, value),
        d4.record(d4.ACCEPT, stamp(3), "a", "x"),
    ]
    result = benchmark.predict_one(rows, RANKS)
    for name in ("B1", "B2", "B3", "B4", "B5", "B6", "sql_guard", "exact_name"):
        assert result[name]["status"] == "POSITIVE"
    assert rows[0]["score"] == value
    rows[0]["score"] = "700"
    rows.insert(1, dict(rows[0], score="701"))
    result = benchmark.predict_one(rows, RANKS)
    for name in ("B5", "B6", "sql_guard"):
        assert result[name]["status"] == "CONFLICT"
        assert result[name]["witnesses"] == ["row:0", "row:1", "row:2"]


def test_sql_handles_duplicates_conflicts_and_visibility():
    rows = [
        d4.record(d4.CREATE, stamp(1), "e", "x", "700"),
        d4.record(d4.ACCEPT, stamp(3), "a", "x"),
        d4.record(d4.CREATE, stamp(4), "e", None, "0"),
        d4.record("O_Created", stamp(1), "early", "e", lifecycle="start"),
    ]

    def verify(status, witnesses):
        for proof in (sql.check(rows), assess(rows)[0]):
            assert proof["status"] == status
            assert proof["witnesses"] == witnesses

    verify("POSITIVE", ["row:0", "row:1"])
    rows[2].update(time=stamp(1), score="700.00000000000000001")
    verify("CONFLICT", ["row:0", "row:1", "row:2"])
    rows[2].update(score="700.0")
    verify("POSITIVE", ["row:0", "row:1", "row:2"])
    rows[2].update(time=stamp(2))
    verify("CONFLICT", ["row:0", "row:1", "row:2"])
    rows[2].update(version="another")
    verify("POSITIVE", ["row:0", "row:1"])
    rows[3]["lifecycle"] = "complete"
    verify("CONFLICT", ["row:0", "row:1", "row:3"])


def test_sql_declines_reused_event_id_and_ignores_start():
    rows = [
        d4.record(d4.CREATE, stamp(1), "x", None, "700"),
        d4.record(d4.ACCEPT, stamp(2), "a", "x", lifecycle="start"),
        d4.record(d4.ACCEPT, stamp(3), "a", "x"),
    ]
    assert sql.check(rows)["status"] == "POSITIVE"
    rows[2]["event_id"] = "x"
    assert sql.check(rows)["status"] == "INSUFFICIENT"
    assert sql.check(rows)["confirmed"] is None


@pytest.mark.parametrize("budget", [0, 1, 2, 3])
def test_replay_and_read_budget_are_independent_from_top_k(budget):
    items = records()
    rows = list(benchmark.predictions(items, RANKS, budget=budget))
    stats = benchmark.score(items, rows, budget=budget, ranks=RANKS)
    assert stats["full_replay_verified"]
    assert stats["budgets"] == {"read_budget": budget, "ranking_k": RANKING_K}
    assert all(len(p["candidates"]) <= RANKING_K for p in rows[0]["masked"].values())
    for name, p in stats["simulated_opening"].items():
        assert p["opens"] <= budget
        assert p["solved"] + p["referred"] + p["unsafe"] == p["n"] == 1
        assert p["unsafe"] == 0
        if name in ("adaptive", "adaptive_sql", "checklist"):
            assert p["solved"] == int(budget >= 2)
            assert p["infeasible"] == int(budget < 2)
    assert stats["policy_contrasts"]["checklist_vs_adaptive"]["different_actions"] == 0
    if budget == 2:
        assert (
            stats["policy_contrasts"]["fixed_return_vs_adaptive"]["different_actions"]
            == 1
        )


@pytest.mark.parametrize(
    "mutation",
    [
        "empty_referral",
        "cost",
        "false_cost",
        "history",
        "wrong_stop",
        "proof",
        "missing_method",
        "extra_method",
        "missing_policy",
        "wrong_document",
        "wrong_budget",
    ],
)
def test_score_rejects_fabricated_logs_without_neural_ranks(mutation):
    items = records()
    rows = list(benchmark.predictions(items, RANKS))
    p = rows[0]["policies"]["adaptive"]
    if mutation == "empty_referral":
        p.update(stop="refer", cost=0, history=[])
    elif mutation == "cost":
        p["cost"] = READ_BUDGET + 1
    elif mutation == "false_cost":
        p["history"][0]["cost"] = True
    elif mutation == "history":
        p["history"].reverse()
    elif mutation == "wrong_stop":
        p["stop"] = "refer"
    elif mutation == "proof":
        p["witnesses"] = []
    elif mutation == "missing_method":
        rows[0]["natural"].pop("B6")
    elif mutation == "extra_method":
        rows[0]["masked"]["B7"] = {}
    elif mutation == "missing_policy":
        del rows[0]["policies"]["adaptive_sql"]
    elif mutation == "wrong_document":
        p["history"][0]["document_sha256"] = "0" * 64
    else:
        rows[0]["read_budget"] = READ_BUDGET + 1
    with pytest.raises(ValueError):
        benchmark.score(items, rows)


def test_replay_checks_ranks_truth_and_method_outputs():
    items = records()
    original = list(benchmark.predictions(items, RANKS))
    assert not benchmark.score(items, original)["full_replay_verified"]
    for section, name, key, value in (
        ("masked", "B6", "candidates", ["invented"]),
        ("natural", "sql_guard", "status", "POSITIVE"),
        ("natural", "B5", "witnesses", []),
    ):
        altered = deepcopy(original)
        altered[0][section][name][key] = value
        with pytest.raises(ValueError, match="replay"):
            benchmark.score(items, altered, ranks=RANKS)
    items[0]["status"] = "POSITIVE"
    with pytest.raises(ValueError, match="reference"):
        benchmark.score(items, original, ranks=RANKS)


def test_ranking_controls_cannot_depend_on_hidden_scores():
    items = records()
    altered = deepcopy(items)
    for e in altered[0]["events"]:
        if e["score"] is not None:
            e["score"] = "0" if e["score"] != "0" else "100"
    a = next(benchmark.predictions(items, RANKS))
    b = next(benchmark.predictions(altered, RANKS))
    assert a["masked"] == b["masked"]
    assert a["uid"] == b["uid"]
    assert a["score_aware"] != b["score_aware"]
    for bad in (["x"] * (RANKING_K + 1), ["a", "a"], [None], [""]):
        with pytest.raises(ValueError, match="budget"):
            benchmark.ranking_hit(bad, "x")


def test_position_shortcut_and_exact_pair_recovery():
    report = benchmark.synthetic(RANKS)
    for panel, n in (
        (report, 40),
        (report["interleaved"], 40),
        (report["event_id_pairs"], 16),
    ):
        assert panel["pairs"] == n
        for name in ("B5", "B6", "sql_guard"):
            counts = panel["methods"][name]
            assert (
                counts["pairs"] == counts["both_correct"] == counts["both_exact"] == n
            )
            assert counts["exact_witnesses"] == 2 * n
            assert counts["unsafe"] == 0
    for panel in (report, report["interleaved"]):
        for name in ("B5", "B6"):
            assert panel["requests"][name + "_exact"] == 32
    position = report["position_control"]
    assert position["original"]["exact_witnesses"] == 80
    assert position["interleaved"]["exact_witnesses"] == 0
    assert position["event_id_pairs"]["exact_witnesses"] == 16
    assert position["event_id_pairs"]["both_exact"] == 0
    assert (
        report["event_id_pairs"]["by_type"]["opposite_sign"]["position"]["both_correct"]
        == 0
    )


def test_creation_id_pair_is_indistinguishable_when_id_removed():
    for sign, pair in benchmark._event_id_pairs():
        (x, _, _), (y, _, _) = pair
        masked = [benchmark._without_variable(rows, True) for rows in (x, y)]
        assert common.encode(masked[0]) == common.encode(masked[1])
        assert x != y
        p, q = (sql.check(rows) for rows in (x, y))
        assert p["witnesses"] != q["witnesses"]
        assert (p["status"] == q["status"]) == (sign == "same_sign")
