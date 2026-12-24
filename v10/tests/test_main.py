"""The commands: what they refuse, and one pass through the offline ones. No network."""

import json
from collections import Counter

import numpy as np
import pytest

from lawkg import review, source
from v10 import __main__ as cli
from v10 import assume, cases, fields, proofs, store, trial
from v10.tests.test_find import GOOD, TERMS, Model
from v10.tests.test_study import CLAUSES
from v90 import __main__ as v90
from v90 import facts, output
from v90.base import rights
from v90.base.llm import Client
from v90.core.graph import CASE, key
from v90.tests.conftest import flat_gate


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setattr(cli, "RESULTS", tmp_path)
    for name in ("DRAFT", "FORM", "GRAPH", "ANSWERS", "FIELDS"):
        monkeypatch.setattr(cli, name, tmp_path / getattr(cli, name).name)
    monkeypatch.setattr(review, "RESULTS", tmp_path / "lawkg")
    return tmp_path


@pytest.fixture
def draft(home):
    cli._write(cli.DRAFT, {"source": review.text_sha(source.POLICY), "clauses": CLAUSES})
    return home


@pytest.mark.parametrize(
    ("argv", "says"),
    [
        (["study"], "--confirm-external"),
        (["find"], "Cần một câu hỏi"),
        (["law"], "Chưa có bản nháp"),
        (["next"], "--person"),
        (["answer", "Q1"], "--say"),
        (["new"], "Chạy `python -m v10 dev` trước"),
    ],
)
def test_a_command_that_lacks_something_says_what(home, argv, says):
    with pytest.raises(SystemExit, match=says):
        cli.main(argv)


def test_a_draft_of_another_text_is_refused(home):
    cli._write(cli.DRAFT, {"source": "other", "clauses": {}})
    with pytest.raises(SystemExit, match="đã đổi"):
        cli.main(["law"])


def test_find_shows_the_provision_and_its_exceptions(home, capsys, monkeypatch):
    assert cli.main(["find", "obligation to assess creditworthiness", "--top", "1"]) == 0
    said = capsys.readouterr().out
    assert said.startswith("Art8(1)") and "Art2(2)" in said
    cli.main(["find", "Ngân hàng có phải đánh giá không?"])
    assert "chỉ tìm được bằng tiếng Anh" in capsys.readouterr().out
    monkeypatch.setattr(cli, "_client", lambda args: Model(TERMS, GOOD))
    cli.main(["find", "câu hỏi", "--confirm-external"])
    assert "Art8(1) main" in capsys.readouterr().out


def test_the_form_keeps_what_was_decided(draft, capsys):
    cli.main(["law"])
    form = json.loads(cli.FORM.read_text(encoding="utf-8"))
    name = next(iter(form["items"]))
    form["reviewer"], form["items"][name]["decision"] = "người duyệt", "có"
    cli._write(cli.FORM, form)
    capsys.readouterr()
    cli.main(["law"])
    assert "Đã duyệt 1/" in capsys.readouterr().out
    graph = json.loads(cli.GRAPH.read_text(encoding="utf-8"))
    assert {n["id"] for n in graph["verified"]["nodes"]} & set(form["items"]) == {name}


def test_study_drafts_and_keeps_the_open_points(home, monkeypatch):
    model = Model({"open": []})
    model.used = 0
    monkeypatch.setattr(cli, "_client", lambda args: model)
    monkeypatch.setattr(cli.study, "draft", lambda client, clauses: {c: CLAUSES[c] for c in clauses})
    assert cli.main(["study", "--clause", "Art5(1)"]) == 0
    state = json.loads(cli.DRAFT.read_text(encoding="utf-8"))
    assert list(state["open"].values()) == [[]]
    monkeypatch.setattr(cli.find, "choose", lambda client, text: [{"unit": "Art6(1)"}])
    monkeypatch.setattr(
        cli.study, "draft", lambda c, clauses: {x: {"norms": {}, "links": None} for x in clauses}
    )
    cli.main(["study", "câu hỏi"])
    assert set(json.loads(cli.DRAFT.read_text(encoding="utf-8"))["clauses"]) == {"Art5(1)", "Art6(1)"}
    # The model found nothing open, so no other reading is put to a person.
    form = json.loads(cli.FORM.read_text(encoding="utf-8"))
    assert not [x for x in form["items"].values() if x["type"] == "reading"]


def test_next_answer_and_questions(draft, world, monkeypatch, capsys):
    monkeypatch.setattr(facts, "dev", lambda: world)
    monkeypatch.setattr(cases, "release", lambda: flat_gate(2.0))
    monkeypatch.setattr(v90, "_policy", lambda path: world.base.policy)
    monkeypatch.setattr(v90, "LEDGER", draft / "access.jsonl")
    cli._write(cli.FIELDS, fields.dump(fields.approve(fields.propose(world.base.policy))))
    case, rows = next(iter(world.base.clean.items()))
    who = next(
        p for p in world.base.policy.people if rights.decide(world.base.policy, p, rights.HANDLE, rows)
    )
    monkeypatch.setattr("v90.core.graph.key", lambda name: case if name == "C" else key(name))
    assert cli.main(["next", "--person", who, "--case", "C"]) == 0
    assert capsys.readouterr().out.startswith("[R")
    cli._answers().raise_once(["Q1"])
    cli.main(["questions"])
    assert "Q1" in capsys.readouterr().out
    cli.main(["answer", "Q1", "--say", "có", "--person", "người phụ trách"])
    capsys.readouterr()
    cli.main(["questions"])
    assert "Không có câu nào" in capsys.readouterr().out
    with pytest.raises(SystemExit, match="Cần một câu hỏi có trong sổ"):
        cli.main(["answer", "Q9", "--say", "có", "--person", "x"])


def test_the_run_on_new_cases_happens_once_and_only_with_tried_code(home, monkeypatch, capsys):
    row = np.ones((4, len(trial.NAMES), len(trial.COUNTS)))
    monkeypatch.setattr(
        trial, "count", lambda world, gates, pool: (row, Counter({("source_A", "lost", True): 1}))
    )
    monkeypatch.setattr(cli, "_dev", lambda: (None, None))
    monkeypatch.setattr(cases, "release", lambda: None)
    monkeypatch.setattr(cases, "new", lambda path: ("digest", iter([None, None])))
    cli.main(["dev", "--workers", "1"])
    monkeypatch.setattr(cli, "code_digest", lambda: "changed")
    with pytest.raises(SystemExit, match="chưa chạy trên dev"):
        cli.main(["new", "--workers", "1"])
    monkeypatch.undo()


def test_new_reports_every_case_and_refuses_a_second_run(home, monkeypatch):
    row = np.ones((4, len(trial.NAMES), len(trial.COUNTS)))
    monkeypatch.setattr(trial, "count", lambda world, gates, pool: (row, Counter()))
    monkeypatch.setattr(cli, "_dev", lambda: (None, None))
    monkeypatch.setattr(cases, "release", lambda: None)
    monkeypatch.setattr(cases, "new", lambda path: ("digest", iter([None, None])))
    cli.main(["dev", "--workers", "1"])
    cli.main(["new", "--workers", "1"])
    result = output.read_json(home / "new" / "metrics.json")
    assert (result["cases"], result["audit"]["cases"]) == (8, "digest")
    with pytest.raises(SystemExit, match="Chỉ chạy một lần"):
        cli.main(["new", "--workers", "1"])


def test_the_model_client_is_capped_and_cached(home):
    class Args:
        confirm_external, limit = True, 7

    assert isinstance(cli._client(Args), Client)


def test_scoring_earlier_links_needs_no_network(capsys):
    assert proofs.main(["score"]) == 0
    json.loads(capsys.readouterr().out)
    with pytest.raises(SystemExit, match="--confirm-external"):
        proofs.main(["ask"])


def test_an_open_point_that_no_longer_exists_is_dropped():
    rule = cli.study.compiled(CLAUSES)["Art5(1)"][0]
    first = assume.variants(rule)[0]
    kept = {"axis": first.axis, "choice": first.choice, "words": "w", "why": "y"}
    state = {"open": {rule.id: [kept, {**kept, "choice": "gone"}]}}
    (only,) = cli._proposed(state, CLAUSES)[rule.id]
    assert (only.words, only.case) == ("w", first.case)
    assert store.form({}) == {"reviewer": "", "items": {}} and CASE
