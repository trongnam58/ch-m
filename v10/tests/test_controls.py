"""The comparisons of V08 and V10, offline: same input, same budget, and an honest count."""

import json

import pytest

from v10 import bench, correlation, find, kg_control, trial, usertest
from v90.base.llm import Client
from v90.tests.conftest import flat_gate

KEY = {"1": {"answer": ["Art8(1)", "Art8(2)"]}, "2": {"answer": ["Art5(1)"]}, "3": {"answer": []}}


def test_every_arm_has_the_same_measures():
    found = {
        bench.SEARCH: {"1": ["Art8(1)", "Art7"], "2": ["Art7"], "3": ["Art7"]},
        bench.CHOICE: {"1": ["Art8(1)", "Art8(2)"], "2": None, "3": []},
    }
    out = bench.compared(found, KEY)
    base, model = out[bench.SEARCH], out[bench.CHOICE]
    assert base.keys() == model.keys()
    assert (base["any"], base["every"], base["invented there"]) == (1, 0, 1)
    assert (model["any"], model["every"], model["invented there"], model["refused"]) == (1, 1, 0, 1)
    assert model["precision"] == 1.0 and model["recall"] == 2 / 3 and base["precision"] == 1 / 4
    assert base["f1 over search"] == 0.0 and model["f1 over search"] > 0
    assert base["errors"] == ["1", "2", "3"] and model["errors"] == ["2"]


def test_an_arm_that_may_stop_learns_its_limit_from_the_other_questions():
    text = {"1": "assess creditworthiness of the consumer", "2": "right of withdrawal", "3": "zebra credit"}
    out = bench._may_stop(text, {"1": ["Art8(1)"], "2": ["Art14(1)"], "3": []})
    assert out["3"] == [] and "Art8(1)" in out["1"]


def test_the_rehearsal_says_that_it_is_one_and_keeps_its_replies_apart(tmp_path, monkeypatch, capsys):
    few = dict(list(correlation.load().items())[:4])
    monkeypatch.setattr(correlation, "load", lambda: few)
    monkeypatch.setattr(bench, "RESULTS", tmp_path)
    assert bench.main(["try"]) == 0
    assert "DIỄN TẬP" in capsys.readouterr().out
    result = json.loads((tmp_path / "bench" / "try" / "metrics.json").read_text(encoding="utf-8"))
    assert result["kind"] == "try" and result["model"] == "stand-in" and result["prompts"]
    assert result["cost"]["requests"] == 2 * 2 * len(few) == result["cost"]["new requests"]
    assert not (tmp_path / "cache").exists()  # where real replies are kept
    with pytest.raises(SystemExit, match="--confirm-external"):
        bench.main(["run"])
    with pytest.raises(SystemExit, match="Request limit"):
        monkeypatch.setattr(
            correlation, "load", lambda: {"x": {"heading": "new words", "lead": "", "answer": []}}
        )
        bench.main(["try", "--limit", "0"])


def test_a_reply_without_content_counts_as_a_cost_and_as_no_answer(tmp_path):
    client = Client(tmp_path, True, 9, lambda body: {"content": None, "input": 10, "output": 2, "ms": 5})
    meter = bench.Meter(client)
    out = bench.picks({"1": "credit"}, {"1": ["Art8(1)"]}, meter)
    assert out[bench.CHOICE] == {"1": None} == out[bench.WORDS]
    assert meter.empty == len(meter.seen) == client.used and meter.tokens["input"] == 10 * client.used


# --- the graph ----------------------------------------------------------------------------


def test_a_table_with_the_same_relations_finds_the_same_provisions():
    for q in list(correlation.load().values())[::6]:
        base = find.scores(q["heading"])
        table, graph = kg_control._by_table(base), find.spread(base)
        assert table == pytest.approx(graph) and find.order(table)[:5] == find.order(graph)[:5]


def test_exceptions_are_scored_against_a_hand_reading():
    out = kg_control.exceptions()
    ways = out["ways"]
    assert out["wanted"] == 34 and ways[kg_control.TABLE] == ways[kg_control.GRAPH]
    assert (
        ways[kg_control.TEXT]["f1"] < ways[kg_control.GRAPH]["f1"]
        and "không phải nhãn độc lập" in out["label"]
    )


def test_questions_are_split_without_a_rest():
    groups = kg_control._groups(correlation.load())
    whole, crossed, plain, _ = groups.values()
    assert len(whole) == 32 == len(crossed) + len(plain) and not crossed.keys() & plain.keys()


# --- people -------------------------------------------------------------------------------


@pytest.fixture(scope="module")
def tasks(world):
    habit = dict.fromkeys(("R05", "R07", "R09", "R17"), "O_Create Offer")
    from openlaw import questions

    return usertest.make(trial.Setting(world, [flat_gate(0.3)], questions.load(), habit), 8, "test")


def test_a_form_names_no_case_no_person_and_no_date(tasks):
    text = usertest.form(tasks, "X") + usertest.form(tasks, "Y")
    assert tasks and not any(x in text for x in ("Application", "User_", "2016", "E4"))
    assert not {"useful", "answer"} & set(text.split()) and "Đáp án" not in text


def test_each_task_shows_its_hint_to_one_group(tasks):
    shown = {g: usertest.form(tasks, g).count("Gợi ý của hệ thống") for g in usertest.GROUPS}
    assert sum(shown.values()) == len(tasks) and abs(shown["X"] - shown["Y"]) <= 1


def _line(**more):
    base = {
        "person": "P01",
        "task": "T01",
        "minutes": "2",
        "requests": "",
        "routed": "không",
        "answer": "chưa đủ",
    }
    return base | more


TASK = {"task": "T01", "hint for": "X", "answer": "chưa đủ", "useful": ["A"], "withheld": ["B"]}


@pytest.mark.parametrize(
    ("line", "counts"),
    [
        (_line(requests="A"), {}),
        (_line(), {"missed": 1}),
        (_line(routed="có"), {"missed": 1, "needless route": 1}),
        (_line(requests="A; C"), {"redundant": 1}),
        (_line(requests="B"), {"redundant": 1, "missed": 1, "no right": 1}),
        (_line(requests="A", answer="đạt"), {"unsupported": 1}),
    ],
)
def test_scoring_one_answer(line, counts):
    got = usertest.score([TASK], {"X": [line], "Y": []})
    names = ("redundant", "missed", "needless route", "unsupported", "wrong", "no right")
    assert {k: got[usertest.WITH][k] for k in names} == dict.fromkeys(names, 0) | counts
    assert got[usertest.WITHOUT] == {"answers": 0} and got["people"] == 1


def test_a_concluded_task_can_only_be_right_or_wrong():
    done = TASK | {"answer": "không đạt", "useful": []}
    got = usertest.score([done], {"X": [], "Y": [_line(answer="đạt")]})[usertest.WITHOUT]
    assert (got["wrong"], got["unsupported"], got["missed"]) == (1, 0, 0)
    with pytest.raises(ValueError, match="sai mẫu"):
        usertest.score([done], {"X": [_line(answer="maybe")], "Y": []})


def test_the_rehearsal_runs_from_forms_to_scores(world, tmp_path, monkeypatch, capsys):
    from v10 import __main__ as cli

    monkeypatch.setattr(usertest, "RESULTS", tmp_path)
    monkeypatch.setattr(cli, "_dev", lambda: (world, [flat_gate(0.3)]))
    assert usertest.main(["try", "--tasks", "4"]) == 0
    assert "invented people" in capsys.readouterr().out
    assert usertest.main(["make", "--tasks", "4"]) == 0
    with pytest.raises(SystemExit, match="Đã có phiếu"):
        usertest.main(["make"])
    real = tmp_path / "usertest" / "real"
    blank = [str(real / f"tra-loi-{g}.csv") for g in usertest.GROUPS]
    assert usertest.main(["score", *blank]) == 0  # nobody answered yet: counts, no rates
    assert json.loads((real / "score.json").read_text(encoding="utf-8"))["people"] == 0
    with pytest.raises(SystemExit, match="hai bảng"):
        usertest.main(["score", blank[0]])
