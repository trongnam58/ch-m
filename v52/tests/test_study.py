from collections import Counter

import pytest

from src.loan_v3 import common as c
from v52 import study


def submit(folder, packet, change=False):
    answers = []
    for i, t in enumerate(packet["tasks"]):
        answers.append(
            {
                "task": t["task"],
                "label": "VIOLATION" if change and not i else "SATISFIED",
                "confidence": 4,
                "rows": [1],
                "opened": 1,
                "ms": 100 + int(packet["person"][-1]),
            }
        )
    data = {k: packet[k] for k in ("study", "person", "token")}
    file = folder / (study.ID + "-" + packet["person"] + ".json")
    c.dump(file, data | {"answers": answers})
    return file


def test_blind_forms_and_score(tmp_path):
    root = tmp_path / "pilot"
    study.prepare(root, "lock")
    d = study.verify(root, "lock")
    panels = d["packets"]
    assert set(panels) == {"P001", "P002", "P003", "P004", "P005"}
    arms = Counter()
    for p, pack in panels.items():
        assert len(pack["tasks"]) == 22
        for t in pack["tasks"]:
            if p in study.READERS:
                assert t["arm"] == "blind"
            assert ("proof" in t) == (t["arm"] == "C")
            assert ("suggestion" in t) == (t["arm"] in ("B", "C"))
            arms[t["task"], t["arm"]] += 1
    assert len(arms) == 88 and all(
        v == 1 if a != "blind" else v == 2 for (_, a), v in arms.items()
    )
    with pytest.raises(ValueError):
        study.verify(root, "other")
    for p in study.READERS:
        submit(root / "references", panels[p], p == "P005")
    assert study.adjudicate(root, d)["disputes"] == 1
    judge = c.read(root / "adjudication/judge.json")
    assert len(judge["tasks"]) == 1 and judge["tasks"][0]["arm"] == "blind"
    submit(root / "references", judge)
    result = study.seal(root, d)
    for p in study.PEOPLE:
        submit(root / "participants", panels[p])
    with pytest.raises(ValueError):
        study.score(root, d, "f" * 64)
    report = study.score(root, d, result["gold"])
    assert len(report["arms"]) == 3
    assert all(a["tasks"] == 22 for a in report["arms"].values())
    (root / "P004.html").write_bytes(b"tamper")
    with pytest.raises(ValueError):
        study.verify(root, "lock")


def test_study_answer_integrity(tmp_path):
    pack = study.packet("P001", [{"task": "id", "log": [{}]}])
    f = submit(tmp_path, pack)
    data = c.read(f)
    for bad in (
        {"ms": 0},
        {"label": "TIMEOUT"},
        {"rows": [2]},
        {"ms": True},
        {"task": "other"},
    ):
        f.write_text(
            c.encode(data | {"answers": [data["answers"][0] | bad]}), encoding="utf8"
        )
        with pytest.raises(ValueError):
            study.replies(tmp_path, pack)
