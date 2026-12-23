"""On a page written for the test. The dataset itself is not in Git."""

import hashlib
import json

import pytest

from research.oblex import data, score

MARKS = [
    ("Where asked,", "ANTECEDENT"),
    ("the bank", "HOLDER"),
    ("shall", "TYPE"),
    ("in- form the client", "CONSEQUENT"),
]


def page(name, marks=MARKS):
    tokens = [
        {"text": w, "ob_category_map": {"ob1": c} if c else {}}
        for text, c in [("Intro.", None), *marks]
        for w in text.split()
    ]
    return {"document_name": name, "tokens": tokens}


def only(rows):
    half = data.halves(rows)[rows[0]["document_name"]]
    (item,) = data.items(rows, half)
    return item


def test_marked_words_become_one_norm():
    item = only([page("a")])
    assert item.norm == {
        "quote": "Where asked, the bank shall inform the client",
        "bearer": "the bank",
        "modality": "obligation",
        "conditions": ["Where asked,"],
    }


def test_the_halves_do_not_share_a_document():
    rows = [page(n) for n in "abcde"]
    names = {h: {i.document for i in data.items(rows, h)} for h in (data.DESIGN, data.LOCKED)}
    assert not names["design"] & names["locked"] and set().union(*names.values()) == set("abcde")


def test_the_expert_norm_passes_and_each_planted_fault_is_seen():
    marks = [*MARKS[:-1], ("inform the client", "CONSEQUENT")]
    item = only([page("a", marks)])._replace(parties=("client",))
    total, _ = score.tally([item, item])
    assert total["any"] == 0 and total["norms"] == 2
    for fault in score.FAULTS:
        assert total[fault] == 2 and total[f"{fault}: caught"] == 2, fault


def test_words_that_grant_or_forbid():
    assert data.modality("may", "The bank may") == "right"
    assert data.modality("shall not", "The bank shall not") == "prohibition"
    assert data.modality("may", "No bank may") == "prohibition"
    assert data.modality("", "The bank") is None


def test_only_the_published_file_is_read(tmp_path, monkeypatch):
    path = tmp_path / "x.jsonl"
    path.write_text(json.dumps(page("a")), encoding="utf-8")
    with pytest.raises(SystemExit, match="published"):
        data.pages(path)
    monkeypatch.setattr(data, "SHA256", hashlib.sha256(path.read_bytes()).hexdigest())
    assert len(data.pages(path)) == 1


@pytest.mark.parametrize("frozen", [True, False])
def test_numbers_of_changed_checks_are_never_shown_as_a_blind_test(tmp_path, monkeypatch, capsys, frozen):
    path = tmp_path / "x.jsonl"
    path.write_text("\n".join(json.dumps(page(n)) for n in "ab"), encoding="utf-8")
    monkeypatch.setattr(data, "SHA256", hashlib.sha256(path.read_bytes()).hexdigest())
    now = score.review.text_sha(score.Path(score.verify.__file__))
    monkeypatch.setattr(score, "FROZEN", now if frozen else "other")
    score.main([str(path), "--half", "locked"])
    assert ("not a blind test" in capsys.readouterr().out) is not frozen


def test_a_check_that_fired_before_the_fault_has_not_caught_it():
    item = only([page("a", [*MARKS[:-1], ("inform the client", "CONSEQUENT")])])
    item = item._replace(norm=item.norm | {"conditions": ["the bank"]})  # the real condition is not marked
    total, _ = score.tally([item, item])
    assert total["condition"] == 2 and total["condition left out"] == 2
    assert total["condition left out: caught"] == 0
