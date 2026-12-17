import json
from collections import Counter

import pytest

from src.loan_v3 import common as c
from v38 import __main__ as cli
from v38 import engine, study

from .test_objects import fixture


def mock_github(rows):
    return {k: dict(v, reason="TEST") for k, v in engine.flat_panel(rows).items()}


def answers(form, negative=None):
    return {
        "token": form["token"],
        "answers": [
            {
                "task": q,
                "status": "VIOLATION" if q == negative else "SATISFIED",
                "ms": 10000,
                "opened": 3,
                "rows": [1, 2],
                "confidence": 3,
            }
            for q in form["order"]
        ],
    }


@pytest.mark.parametrize("dispute", [True, False])
def test_blind_end_to_end(tmp_path, monkeypatch, dispute):
    monkeypatch.setattr(
        cli.r, "dev", lambda: {f"private-{i}": fixture() for i in range(8)}
    )
    monkeypatch.setattr(cli.comparators, "upstream", lambda path: mock_github)
    monkeypatch.setattr(cli.r, "check", lambda pin: pin)
    folder = tmp_path / "pilot"

    def call(verb, *args):
        return cli.execute(
            cli.parser().parse_args(
                ["--lock-sha256", "pin", "human-" + verb, "--study", str(folder), *args]
            )
        )

    testers = ["P001", "P002", "P003"]
    readers = ["P004", "P005", "P006"]
    sha = call(
        "prepare",
        "--size",
        "6",
        "--protocol-id",
        "QA",
        "--reviewers",
        *testers,
        "--references",
        *readers,
    )["design_sha256"]
    sealed = ["--design-sha256", sha]
    design = study.load(folder / "forms", "pin", sha)
    forms = design["forms"]
    q = design["tasks"][0]["task"]
    assert Counter(forms[x]["arms"][q] for x in testers) == Counter("ABC")
    assert "private-" not in c.encode(design)
    for name, f in forms.items():
        page = (folder / "forms" / (name + ".html")).read_text(encoding="utf8")
        packet = json.loads(page.split('id="packet">')[1].split("</script>")[0])
        assert "labels" not in packet
        if name in testers:
            assert Counter(f["arms"].values()) == Counter("AABBCC")
            continue
        assert all(task["aid"] is None for task in packet["tasks"])
        data = answers(f, q if name == "P005" and dispute else None)
        c.dump(folder / "references" / (name + ".json"), data)
    assert call("adjudicate", *sealed)["disagreements"] == int(dispute)
    if dispute:
        third = folder / "adjudication/P006.html"
        data = json.loads(
            third.read_text(encoding="utf8")
            .split('id="packet">')[1]
            .split("</script>")[0]
        )
        assert [item["task"] for item in data["tasks"]] == [q]
        c.dump(folder / "references/P006.json", answers(dict(data, order=[q]), q))
    gold = call("seal", *sealed)["gold_sha256"]
    for name in testers:
        c.dump(folder / "participants" / (name + ".json"), answers(forms[name]))
    with pytest.raises(ValueError):
        call("score", *sealed, "--gold-sha256", "0")
    summary = call("score", *sealed, "--gold-sha256", gold)
    for v in summary["arms"].values():
        assert v["assigned"] == 6 and v["unsafe"] == int(dispute)
        assert v["opens_per_task"] == 3 and v[
            "correct_per_reported_hour"
        ] == 360 - 60 * int(dispute)
    with pytest.raises(FileExistsError):
        call("score", *sealed, "--gold-sha256", gold)
    (folder / "forms/P001.html").write_bytes(b"changed")
    with pytest.raises(ValueError):
        study.load(folder / "forms", "pin", sha)


@pytest.mark.parametrize(
    "bad",
    [
        {"ms": True},
        {"rows": [0]},
        {"rows": []},
        {"status": "TIMEOUT"},
        {"opened": -1},
        {"confidence": 6},
    ],
)
def test_invalid_response(tmp_path, bad):
    form = {"order": ["q"], "token": "t"}
    data = answers(form)
    data["answers"][0].update(bad)
    c.dump(tmp_path / "a", data)
    with pytest.raises(ValueError):
        study.answers(tmp_path / "a", form, [{"task": "q", "log": [1, 2]}])


def test_cannot_reuse_reviewer(tmp_path):
    with pytest.raises(ValueError):
        study.prepare(
            tmp_path, "p", {}, mock_github, ["P001"] * 3, ["P002"] * 3, 6, "pilot"
        )
    with pytest.raises(ValueError):
        study.assign({}, 7, "s")
    with pytest.raises(ValueError):
        study.assign({}, 6, "s")
    assert b"</script><img" not in study.render({"x": "</script><img>"})
