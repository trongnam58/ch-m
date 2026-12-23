"""The form gives nothing away, and the scorer counts rightly. Synthetic cases only."""

import json

import pytest

from v90.base.tests.conftest import loan, raw, rows, small  # noqa: F401 - shared fixtures
from v90.core.graph import sources
from v90.logic.assumptions import NO, YES

from .. import form, score


@pytest.fixture(scope="module")
def built(small):  # noqa: F811
    cases = sorted(small.clean)
    gold = {
        c: dict.fromkeys([r["id"] for r in form.questions()["rules"]], NO if i % 2 else YES)
        for i, c in enumerate(cases)
    }
    return form.build(small._replace(gold=gold), 2, 1)


def test_the_page_gives_nothing_away(built):
    page, secret = built
    text = form.render(page)
    assert "__DATA__" not in text and "</script><" not in text.split('id="data">')[1].split("</script>")[0]
    for item in secret["items"].values():
        assert item["case"] not in text
    for word in ("VIOLATION", "SATISFIED", "Application_", "User_", '"ours"', '"rules"', "R05", "R12"):
        assert word not in text
    assert {c["id"] for g in page["groups"] for c in g["cases"]} == secret["items"].keys()


def test_a_draw_is_repeatable_and_takes_both_labels():
    gold = {f"c{i}": {"R05": NO if i < 5 else YES, "R07": NO if i < 9 else YES} for i in range(20)}
    pairs = form.draw(gold, ["R05", "R07"], 3, 2)
    assert pairs == form.draw(gold, ["R05", "R07"], 3, 2) and len(pairs) == 10
    assert sum(gold[c][r] == NO for r, c in pairs) == 6
    assert len({c for _, c in pairs}) == 10  # no case twice while fresh ones are left


def test_every_question_is_complete():
    words = form.questions()
    assert all(q["ours"] in q["options"] for q in words["readings"])
    assert set(words["answers"]) == {"yes", "no", "off", "unknown"}


def test_the_law_is_quoted_word_for_word():
    law = {n["id"]: n["props"].get("text", "") for n in sources()[1]["policy"]["nodes"]}
    for q in form.questions()["readings"]:
        assert q["cites"]
        for c in q["cites"]:
            assert c["gist"] and c["text"] in law[c["node"]], (q["id"], c["ref"])


def test_part_b_states_the_convention_and_part_a_does_not(built):
    page, _ = built
    stated = {r["question"]: r["convention"] for r in form.questions()["rules"]}
    assert all(g["convention"] == stated[g["question"]] for g in page["groups"])
    assert "Quy ước" not in json.dumps(page["readings"], ensure_ascii=False)
    for rule in ("R05", "R07", "R15", "R16"):  # the channel was missing from the first form
        text = next(r["convention"] for r in form.questions()["rules"] if r["id"] == rule)
        assert "chỉ trực tuyến không tính" in text


def test_part_b_waits_for_part_a(built):
    text = form.render(built[0])
    assert "partB.hidden = data.readings.some(" in text


def answers(secret, change=()):
    said = {n: {"answer": score.SAID[i["label"]], "note": ""} for n, i in secret["items"].items()}
    said |= {q: {"answer": r["ours"]} for q, r in secret["readings"].items()}
    return {"form": secret["form"], "answers": {**said, **dict(change)}}


def saved(folder, name, data):
    path = folder / name
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def test_agreement_and_differences_are_counted(built, tmp_path):
    _, secret = built
    other = next(n for n, i in secret["items"].items() if i["label"] == NO)
    change = {other: {"answer": "yes", "note": "đã gửi | <b>"}, "Q1": {"answer": "yes"}}
    a = score.load(saved(tmp_path, "a.json", answers(secret)), secret)
    b = score.load(saved(tmp_path, "b.json", answers(secret, change)), secret)
    rule = secret["items"][other]["rule"]
    assert score.against(a, secret)[rule][f"{NO} same"] == score.against(b, secret)[rule][f"{NO} same"] + 1
    text = score.report([a, b], secret)
    assert "không cho biết quy ước đó đúng luật" in text
    assert "**xem lại**" in text and "đã gửi / &lt;b>" in text and "kappa" in text
    assert text.count(f"| {other} |") == 1


def test_answers_to_another_form_or_question_are_refused(built, tmp_path):
    _, secret = built
    good = answers(secret)
    bad = (
        {**good, "form": "x"},
        {**good, "answers": {"C99": {"answer": "yes"}}},
        {**good, "answers": {"C01": {"answer": "maybe"}}},
        [],
    )
    for i, data in enumerate(bad):
        with pytest.raises(SystemExit):
            score.load(saved(tmp_path, f"{i}.json", data), secret)
    empty = score.load(saved(tmp_path, "empty.json", {**good, "answers": {}}), secret)
    assert "Không có." in score.report([empty], secret)


def test_kappa():
    assert score.kappa("yyn", "yyn") == 1 and score.kappa("yyy", "yyy") is None
    assert score.kappa("yynn", "ynyn") == 0 and score.kappa("", "") is None


def test_one_set_of_answers_is_not_two_readers(built, tmp_path):
    _, secret = built
    bare = {n: {"answer": a["answer"]} for n, a in answers(secret)["answers"].items()}
    files = {"a": answers(secret), "b": answers(secret, bare), "c": answers(secret, {"Q1": {"answer": None}})}
    one, copy, other = (score.load(saved(tmp_path, f"{n}.json", d), secret) for n, d in files.items())
    score.distinct([one])
    score.distinct([one, other])
    with pytest.raises(SystemExit, match="cùng một bộ"):
        score.distinct([one, copy])
