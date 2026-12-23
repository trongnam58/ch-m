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
    total, _ = score.tally([item])
    assert total["any"] == 0 and total["norms"] == 1
    for fault in score.FAULTS:
        assert total[fault] == 1 and total[f"{fault}: caught"] == 1, fault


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


def test_the_locked_half_opens_only_for_the_frozen_checks(tmp_path, monkeypatch):
    monkeypatch.setattr(score, "FROZEN", "other")
    with pytest.raises(SystemExit, match="frozen"):
        score.main([str(tmp_path / "x.jsonl"), "--half", "locked"])
