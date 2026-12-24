"""The adapter of the comparison: the same inputs, every item in every denominator, no number for a side
that was not run. The replies here are written by hand."""

import json
from types import SimpleNamespace

import pytest

from lawkg import review
from research.compare_github import upstream, v102
from v90.core.graph import CODES, catalog

pytestmark = pytest.mark.skipif(
    not (upstream.HOME / upstream.RULES).exists(), reason="upstream files are not here"
)


def lines(path, codes, **change):
    rows = []
    for c in codes:
        r = catalog()[c]
        rows.append(
            {
                "item": c,
                "clause": r.clause,
                "template": r.template,
                "a": r.a,
                "b": r.b,
                "days": r.days,
                "guard": r.guard,
            }
            | change
        )
    path.write_text("\n".join(map(json.dumps, rows)), encoding="utf-8")
    return path


def test_both_sides_get_the_same_items_and_no_question_names_an_article(tmp_path):
    v102.packets(tmp_path / "p")
    files = sorted((tmp_path / "p").iterdir())
    assert len(files) == 3
    for f in files:
        rows = [json.loads(x) for x in f.read_text(encoding="utf-8").splitlines()]
        assert [r["item"] for r in rows] == list(CODES)
        assert not any("Article" in r["question"] for r in rows)
    full = [
        json.loads(x)
        for x in (tmp_path / "p" / "full-text.jsonl")
        .read_text(encoding="utf-8")
        .splitlines()
    ]
    assert all("clause" not in r and "text" not in r for r in full)
    with pytest.raises(SystemExit):
        v102.packets(tmp_path / "p")


def test_what_was_not_found_and_what_was_refused_stay_in_the_denominator(tmp_path):
    path = lines(tmp_path / "a", CODES[:10])
    with path.open("a", encoding="utf-8") as f:
        f.write("\n" + json.dumps({"item": CODES[10], "clause": None}))
    x = v102.judged(path)
    assert (x["mục"], x["không có dòng"], x["từ chối"], x["đúng cả hai"]) == (
        22,
        11,
        1,
        10,
    )
    assert x["đúng cả hai trên mọi mục"] == 10 / 22
    assert v102.judged(lines(tmp_path / "b", CODES, clause="Art1"))["đúng cả hai"] == 0
    assert v102.judged(lines(tmp_path / "c", CODES, days=9))["đúng khoản"] == 22


def test_a_rule_without_its_guard_or_with_a_condition_of_its_own_is_another_rule(tmp_path):
    guarded = [c for c, r in catalog().items() if r.guard]
    bare = v102.judged(lines(tmp_path / "a", CODES, guard=None))
    assert bare["đúng quy tắc"] == 22 - len(guarded) and len(guarded) == 7
    told = v102.judged(lines(tmp_path / "b", CODES, condition="if the consumer asks"))
    assert told["đúng quy tắc"] == 0 and told["có điều kiện riêng"] == 22


def test_the_system_as_it_stands_is_scored_beside_the_simulated_answers(tmp_path):
    x = v102.score("passage", lines(tmp_path / "a", CODES), None)
    assert x["sides"][v102.OURS] == x["sides"][v102.SETTLED]
    assert v102.score("passage", None, None)["not run"] == [v102.OURS, v102.SETTLED, v102.SAME_R12]


def test_a_side_that_was_not_run_has_no_number(tmp_path):
    x = v102.score("passage", lines(tmp_path / "a", CODES), None)
    assert x["sides"][v102.SAME_R12] is None and x["not run"] == [v102.SAME_R12]


def test_two_lines_for_one_item_are_refused(tmp_path):
    with pytest.raises(ValueError):
        v102.judged(lines(tmp_path / "a", [CODES[0], CODES[0]]))


def test_an_empty_denominator_is_undefined():
    assert set(v102.rates(dict.fromkeys(v102.COUNTS, 0)).values()) == {None}


def test_every_check_stays_in_from_the_text_to_the_verdict(tmp_path):
    one = {
        "pairs": 10,
        "concluded": 8,
        "wrong": 1,
        "violations": 3,
        "claimed": 2,
        "claimed right": 2,
    }
    rules = {c: {a: one for a in v102.ARMS} for c in CODES}
    given = tmp_path / "given.json"
    given.write_text(
        json.dumps({"scopes": {"edits": {"từng quy tắc": rules}}}), encoding="utf-8"
    )
    x = v102.score("passage", lines(tmp_path / "a", CODES[:20]), None, given)[
        "đầu cuối"
    ]["edits"]
    ours = x[v102.SETTLED]
    assert (
        x[v102.SAME_R12] is None
        and ours["lượt kiểm"] == 220
        and ours["vi phạm thật"] == 66
    )
    parts = (
        "mất vì khoản, quy tắc hoặc từ chối",
        "kết luận đúng",
        "kết luận sai",
        "bỏ ngỏ",
    )
    assert [ours[p] for p in parts] == [20, 140, 20, 40]


DRAFT = pytest.mark.skipif(
    not (review.RESULTS / "draft.json").exists(), reason="no draft here"
)


@DRAFT
def test_a_draft_becomes_a_line_without_a_look_at_the_answer(tmp_path):
    draft = review.RESULTS / "draft.json"
    line = v102.converted("R07", draft)
    assert (line["clause"], line["template"], line["b"]) == (
        "Art5(1)",
        "Precedence",
        "O_Accepted",
    )
    assert v102.converted("R15", draft) == line | {
        "item": "R15"
    }  # the same draft, whatever the item
    path = tmp_path / "line"
    path.write_text(json.dumps(line), encoding="utf-8")
    assert v102.judged(path)["mục đúng cả hai"] == ["R07"]
    empty = tmp_path / "draft.json"
    empty.write_text('{"clauses": {}}', encoding="utf-8")
    assert v102.converted("R07", empty)["clause"] is None


def test_no_loan_is_judged_by_a_model_that_learned_from_it():
    """Version g of a loan in fold g left out only fold g, and so did gate g."""
    versions = {c: [f"{c}{g}" for g in range(5)] for c in "ab"}
    world = SimpleNamespace(base=SimpleNamespace(models=versions), known=versions)
    gates = [f"gate{g}" for g in range(5)]
    assert v102._parts(world, gates, "a", 2) == ("a2", "a2", "gate2")
    with pytest.raises(ValueError):  # one gate for all has seen every loan of dev
        v102._parts(world, ["release"], "a", 0)
