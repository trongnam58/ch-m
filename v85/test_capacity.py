import pytest

from .capacity import measure, rank, tie_sensitivity


def test_equal_budget_no_partial_credit_and_no_cross_case_merging():
    table = {
        ("A", "a"): {
            "review": True,
            "screen": True,
            "lookups": {"x", "y"},
            "high_tasks": {"x"},
        },
        ("A", "b"): {
            "review": True,
            "screen": True,
            "lookups": {"x"},
            "high_tasks": set(),
        },
        ("B", "b"): {
            "review": True,
            "screen": False,
            "lookups": {"x"},
            "high_tasks": set(),
        },
        ("B", "c"): {
            "review": False,
            "screen": False,
            "lookups": set(),
            "high_tasks": set(),
        },
    }
    truth = dict.fromkeys(table, "VIOLATION")
    scores = measure(table, truth, cached=True)
    for policy in scores.values():
        assert policy["10"]["tasks"] == 1
        assert policy["100"]["tasks"] == 3
        assert policy["100"]["positive_pairs_scheduled"] == 3
        assert policy["100"]["recall"] == 0.75
    for arm in ("B6_grouped", "B8_verified"):
        assert scores[arm]["10"]["positive_pairs_scheduled"] == 1
    assert set(measure(table, truth, cached=False)) == {
        "no_priority",
        "B6_grouped",
        "fewest_first",
    }
    assert scores["fewest_first"]["10"]["positive_pairs_scheduled"] == 1
    sample = tie_sensitivity(table, truth, cached=True, draws=10)
    assert sample["slots"] == 1 and sample["methods"]["fewest_first"]["mean"] == 1
    assert sample == tie_sensitivity(table, truth, cached=True, draws=10)
    before = rank(table, "B6_grouped")
    table["B", "b"]["high_tasks"] = {"x"}
    assert rank(table, "B6_grouped") == before
    assert (
        measure(table, dict.fromkeys(table, "UNKNOWN"), cached=False)["B6_grouped"][
            "10"
        ]["recall"]
        is None
    )


def test_unpriced_task_is_not_silently_dropped():
    with pytest.raises(ValueError):
        rank({("c", "a"): {"review": True, "lookups": set()}}, "B6_grouped")
