"""The package for real respondents: the hints come from the chooser of this version, and answer sheets that
are short, doubled or wrong are counted or refused, never guessed. All answers here are invented."""

import csv
import json

import pytest

from openlaw import questions
from v10 import VERSION, choose, desk, trial, usertest
from v10 import __main__ as cli
from v10.usertest import COLUMNS, GROUPS
from v90.tests.conftest import flat_gate


@pytest.fixture
def folder(world, tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(cli, "_dev", lambda: (world, [flat_gate(0.3)]))
    assert usertest.main(["make", "--tasks", "12", "--out", str(tmp_path)]) == 0
    capsys.readouterr()
    return tmp_path / "real"


def tasks_of(folder):
    return json.loads((folder / "key.json").read_text(encoding="utf-8"))["tasks"]


def fill(folder, group, rows, columns=COLUMNS):
    path = folder / f"tra-loi-{group}.csv"
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, columns, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    return path


def run(folder):
    sheets = [str(folder / f"tra-loi-{g}.csv") for g in GROUPS]
    assert usertest.main(["score", *sheets, "--out", str(folder.parent)]) == 0
    return json.loads((folder / "score.json").read_text(encoding="utf-8"))


def test_the_hint_is_the_first_request_of_the_chooser(world, monkeypatch):
    asked = []
    best = choose.best

    def noted(open_, costs):
        asked.append(best(open_, costs))
        return asked[-1]

    monkeypatch.setattr(choose, "best", noted)
    habit = dict.fromkeys(usertest.RULES, "O_Create Offer")
    made = usertest.make(trial.Setting(world, [flat_gate(0.3)], questions.load(), habit), 8, "test")
    says = {desk.say(a[0].step) if a else desk.DONE for a in asked}
    assert made and {t["hint"] for t in made} <= says


def test_the_package_is_balanced_and_names_the_version_of_its_hints(folder):
    key, tasks = (json.loads((folder / "key.json").read_text(encoding="utf-8")), tasks_of(folder))
    assert VERSION in key["hints from"] and len(tasks) == 12
    assert [t["hint for"] for t in tasks].count("X") == 6
    forms = {g: (folder / f"phieu-{g}.md").read_text(encoding="utf-8") for g in GROUPS}
    assert all(f.count("## T") == 12 and "Đáp án" not in f for f in forms.values())


def test_people_who_stop_early_are_counted(folder):
    tasks = tasks_of(folder)
    fill(folder, "X", usertest.rehearsed(tasks, "X")[:-5])
    fill(folder, "Y", usertest.rehearsed(tasks, "Y"))
    got = run(folder)
    assert (got["people"], got["stopped early"], got["answers missing"]) == (4, 2, 5)


@pytest.mark.parametrize(
    "change", ["twice", "both groups", "unknown task", "answer", "minutes", "column", "cells"]
)
def test_a_sheet_that_is_wrong_is_refused_and_scores_nothing(folder, change):
    tasks = tasks_of(folder)
    x, y, columns = (usertest.rehearsed(tasks, "X"), usertest.rehearsed(tasks, "Y"), COLUMNS)
    if change == "twice":
        x.append(x[0])
    elif change == "both groups":
        y[0] = y[0] | {"person": x[0]["person"], "task": "T12"}
    elif change == "column":
        columns = COLUMNS[:-1]
    elif change != "cells":
        x[0] = x[0] | {"unknown task": {"task": "T99"}, "answer": {"answer": "có lẽ"}}.get(
            change, {"minutes": "-1"}
        )
    path = fill(folder, "X", x, columns)
    if change == "cells":
        path.write_text(path.read_text(encoding="utf-8-sig") + "P01,T01\n", encoding="utf-8")
    fill(folder, "Y", y)
    with pytest.raises(ValueError):
        run(folder)
    assert not (folder / "score.json").exists()


def test_every_file_of_a_rehearsal_says_that_it_is_simulated(world, tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(cli, "_dev", lambda: (world, [flat_gate(0.3)]))
    again = ["try", "--tasks", "4", "--out", str(tmp_path)]
    assert usertest.main(again) == 0
    made = tmp_path / "try"
    names = {p.name for p in made.iterdir()}
    sheets = {f"tra-loi-{g}-mo-phong.csv" for g in GROUPS}
    assert names == {"key.json", "score.json", *sheets, *(f"phieu-{g}-mo-phong.md" for g in GROUPS)}
    for g in GROUPS:
        assert (made / f"phieu-{g}-mo-phong.md").read_text(encoding="utf-8").startswith("# BẢN MÔ PHỎNG")
    assert json.loads((made / "key.json").read_text(encoding="utf-8"))["kind"] == usertest.SIMULATED
    assert json.loads((made / "score.json").read_text(encoding="utf-8"))["kind"] == usertest.SIMULATED
    # The saved answers are the ones that were scored.
    saved = {g: usertest._sheet(made / f"tra-loi-{g}-mo-phong.csv") for g in GROUPS}
    got = usertest.score(tasks_of(made), saved)
    assert got.items() <= json.loads((made / "score.json").read_text(encoding="utf-8")).items()
    with pytest.raises(SystemExit, match="Đã có phiếu"):
        usertest.main(again)
