import json

import pytest

from research.linking import form, llm, score


def filled(**change):
    names = [e["id"] for e in form.page()["events"]]
    return {"form": form.page()["form"], "answers": {n: [form.NOTHING] for n in names} | change}


def test_every_event_is_in_the_words_of_the_clause_and_every_activity_is_there():
    data = form.items()
    assert form.faults(data) == []
    assert len({e["id"] for e in data["events"]}) == 36
    changed = data | {"events": [data["events"][0] | {"words": "the bank sends a letter"}]}
    assert form.faults(changed) == ["E01: not in Art5(1)"]


def test_the_page_shows_no_rule_and_no_draft(tmp_path):
    form.main(["--out", str(tmp_path)])
    text = (tmp_path / "Phieu-noi-su-kien.html").read_text(encoding="utf-8")
    assert "__DATA__" not in text and form.page()["form"] in text
    assert "R07" not in text and "lawkg" not in text and "Application_" not in text


@pytest.mark.parametrize(
    "bad",
    [
        {"form": "other"},
        filled(E01=[]),
        filled(E01=["none", "O_Accepted"]),
        filled(E01=["O_Unknown"]),
        filled(E01="O_Accepted"),
        filled(E99=["none"]),
    ],
)
def test_an_unfinished_or_foreign_form_is_refused(bad):
    with pytest.raises(SystemExit):
        score.check(bad, "x")


def test_agreement_is_counted_on_whole_answers_and_on_traces():
    a = score.check(filled(E01=["O_Accepted"], E02=["O_Accepted", "A_Pending"]), "a")
    b = score.check(filled(E01=["O_Accepted"], E02=["A_Pending"]), "b")
    same, near = score.compare(a, a), score.compare(a, b)
    assert (same["same"], same["trace"], same["cells"]) == (36, 1, 1)
    assert (near["same"], near["trace"]) == (35, 1) and near["cells"] < 1
    text = score.report([a, b], {"names": a})
    assert "Hai người trùng nhau ở 35/36" in text and "O_Accepted" in text


class Model:
    def __init__(self):
        self.bodies = []

    def ask(self, body):
        self.bodies.append(body)
        names = body["response_format"]["json_schema"]["schema"]["required"]
        return {"content": {n: ["O_Accepted"] if n == "E02" else [] for n in names}}


def test_the_model_does_the_same_task_within_the_limit():
    model = Model()
    data = [llm.answers(model, d) for d in (False, True)]
    assert len(model.bodies) <= llm.LIMIT
    assert score.check(data[0], "x")["E02"] == {"O_Accepted"}
    sent = [json.loads(b["messages"][1]["content"]) for b in model.bodies]
    assert isinstance(sent[0]["activities"], list) and isinstance(sent[-1]["activities"], dict)
    assert "Application_" not in json.dumps(sent)


def test_nothing_is_sent_without_consent(tmp_path):
    with pytest.raises(SystemExit, match="confirm-external"):
        llm.main(["--out", str(tmp_path)])


def saved(folder, **files):
    for name, data in files.items():
        (folder / f"{name}.json".replace("_", "-")).write_text(json.dumps(data), encoding="utf-8")
    return [str(folder / "a.json"), str(folder / "b.json"), "--out", str(folder)]


def test_the_command_scores_two_files(tmp_path, capsys):
    score.main(saved(tmp_path, a=filled(E01=["O_Accepted"]), b=filled()))
    assert "35/36" in capsys.readouterr().out


def test_one_set_of_answers_is_not_two_readers(tmp_path):
    one, turned = filled(E01=["O_Accepted", "A_Pending"]), filled(E01=["A_Pending", "O_Accepted"])
    with pytest.raises(SystemExit, match="cùng một bộ"):
        score.main(saved(tmp_path, a=one, b=turned))


def test_answers_of_the_model_are_not_a_reader(tmp_path):
    with pytest.raises(SystemExit, match="của mô hình"):
        score.main(saved(tmp_path, a=filled(), b=filled(E01=["O_Accepted"]), llm_names=filled()))
