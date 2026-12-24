"""The pack beside a provision is chosen by what each relation means (B5). Offline."""

import pytest

from lawkg import effects
from v10 import evidence, references


def test_the_exact_points_are_fetched_and_not_the_whole_paragraph():
    pack = evidence.gather(["Art4(3)"], 10_000) + evidence.gather(["Art10(5)"], 10_000)
    assert pack and all(p.words for p in pack)
    for p in pack:
        assert (p.point == "") or p.words.startswith(p.point)


def test_every_piece_says_for_whom_and_why():
    for p in evidence.gather(["Art6(3)", "Art8(1)"], 10_000):
        assert p.of in ("Art6(3)", "Art8(1)") and p.why in evidence.ORDER
        assert p.unit not in ("Art6(3)", "Art8(1)")  # the provisions themselves are read already


def test_a_list_of_what_still_applies_is_no_ground_of_the_unit_that_lists():
    """Article 2(5) names most of the act. None of it is needed to read Article 2(5)."""
    listed = {x.target for x in references.of("Art2(5)") if x.effect == effects.ONLY_THESE}
    fetched = {p.unit for p in evidence.gather(["Art2(5)"], 100_000) if p.why != evidence.LIMIT}
    assert len(listed) > 5 and not listed & fetched


def test_a_sentence_that_may_switch_the_provision_off_is_fetched():
    found = {p.unit for p in evidence.gather(["Art5(1)"], 100_000) if p.why == evidence.LIMIT}
    assert {x.source for x in references.limits("Art5(1)")} - {"Art5(1)"} == found


@pytest.mark.parametrize("budget", [0, 300, 3000])
def test_the_budget_holds_and_nothing_is_paid_for_twice(budget):
    pack = evidence.gather(["Art5(1)", "Art6(1)", "Art10(2)"], budget)
    assert sum(p.end - p.start for p in pack) <= budget
    assert len({(p.unit, p.start, p.end) for p in pack}) == len(pack)


def test_a_table_with_the_same_rows_fetches_the_same():
    for unit in references.texts():
        assert evidence.gather([unit]) == evidence.by_table([unit], evidence.BUDGET)


def test_the_five_provisions_stay_those_of_the_search():
    found = evidence.compare(3000)
    for rows in found.values():
        assert rows.pop("graph and table fetch the same")
        first = rows["chỉ năm khoản"]
        assert all(r["answers whole"] >= first["answers whole"] for r in rows.values())
        assert first["characters a question"] == 0
