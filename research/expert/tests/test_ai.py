"""The prompts for AI models keep both parts apart, and their answers are never called expert answers."""

import json

import pytest

from v90.logic.assumptions import NO, YES

from .. import ai, score
from .test_expert import answers, built, saved, small  # noqa: F401 - shared fixtures


def test_part_a_does_not_show_the_conventions_and_nothing_leaks(built):  # noqa: F811
    page, secret = built
    a, b = ai.prompts(page)
    assert "Quy ước" not in a and all(g["convention"] in b for g in page["groups"])
    assert all(q["question"] in a and q["cites"][0]["text"] in a for q in page["readings"])
    assert all(f"### {n}\n" in b for n in secret["items"])
    for text in (a, b):
        assert page["form"] in text
        for word in ("VIOLATION", "SATISFIED", "R05", "R12", "kienquang", "ours"):
            assert word not in text


def reply(folder, name, secret, part, change=()):
    """A model's answer as pasted from a chat, with words around the JSON."""
    full = answers(secret, change)
    keep = {n: a for n, a in full["answers"].items() if n.startswith("Q") == (part == "A")}
    text = "Đây là kết quả:\n```json\n" + json.dumps({**full, "answers": keep}) + "\n```\n"
    (folder / f"{name}-{part}.json").write_text(text, encoding="utf-8")


def test_answers_of_several_models_are_joined_and_compared(built, tmp_path):  # noqa: F811
    _, secret = built
    other = next(n for n, i in secret["items"].items() if i["label"] == NO)
    for name in ("m1", "m2", "m3"):
        change = {"Q2": {"answer": "yes", "note": "vì a|b"}, other: {"answer": "yes"}} if name == "m3" else {}
        reply(tmp_path, name, secret, "A", change)
        reply(tmp_path, name, secret, "B", change)
    models = ai.load(tmp_path, secret)
    assert list(models) == ["m1", "m2", "m3"] and models["m3"]["Q2"] == ("yes", "vì a|b")
    theirs = {n: score.SAID[i["label"]] for n, i in secret["items"].items()}
    text = ai.report(models, theirs, secret)
    assert "không phải chuyên gia" in text.splitlines()[0]
    assert "| Q2 | R12 | no | yes | no | no | yes | no 2/3 |" in text
    assert text.count(f"| {other} |") == 1 and "vì a/b" in text


def test_a_missing_part_or_a_broken_reply_is_refused(built, tmp_path):  # noqa: F811
    _, secret = built
    with pytest.raises(SystemExit):
        ai.load(tmp_path, secret)
    reply(tmp_path, "m1", secret, "A")
    with pytest.raises(SystemExit, match="m1-B"):
        ai.load(tmp_path, secret)
    (tmp_path / "m1-B.json").write_text("xin lỗi, tôi không làm được", encoding="utf-8")
    with pytest.raises(SystemExit, match="m1-B"):
        ai.load(tmp_path, secret)


def test_the_upstream_checker_answers_the_same_cases():
    secret = {"items": {"C01": {"rule": "R05", "case": "x", "label": YES}, "C02": {"rule": "R12", "case": "x", "label": NO}}}
    said = ai.upstream_answers({"x": ["rows"]}, secret, lambda rows: {"R05": NO, "R12": "UNKNOWN"})
    assert said == {"C01": "no", "C02": "unknown"}
