"""Exercise the two-reader path exclusively with generated answers."""

import json
import re
from datetime import datetime, timedelta

import pytest

from research.bpic84_forms import bpic
from research.bpic84_forms import intake as forms
from research.bpic84_forms import workflow as wf
from research.bpic84_forms.test_intake import fake_synthetic
from v82.samples import row
from v84.grading import grade_family


def artificial(folder, other=False):
    folder.mkdir()
    syn = fake_synthetic()
    if other:
        syn = syn.replace(b"[19] R20 C | KQ T", b"[19] R20 C | KQ K")
    (folder / forms.SYN.name).write_bytes(syn)

    def answer(m):
        status = "K" if other and m[1] == "H14" else "T"
        return f"[{m[1]}] KQ {status} | ID nội bộ - | Gửi S | ID gửi -"

    source = forms.REAL.read_text(encoding="utf-8")
    text = re.sub(r"(?m)^\[(H\d\d)\].*$", answer, source)
    (folder / forms.REAL.name).write_text(text, encoding="utf-8")


def test_notes_and_structure():
    src = forms.SYN.read_bytes()
    data = (
        fake_synthetic()
        .replace(b"[02]", b"Note for 01\n[02]")
        .replace(b"[01] R08 A", b"[01]   R08 A")
    )
    notes = {}
    assert len(forms.answers(src, data, notes=notes)) == 24
    assert notes == {"01": ["Note for 01"]}
    with pytest.raises(ValueError):
        forms.answers(src, data.replace(b"O_Create Offer", b"Other", 1))


@pytest.mark.skipif(not forms.REAL.is_file(), reason="private blank dev worksheet")
def test_draft_and_pair(tmp_path):
    first, second = tmp_path / "readerA", tmp_path / "readerB"
    artificial(tmp_path / "A")
    artificial(tmp_path / "B", True)
    file = tmp_path / "A" / forms.REAL.name
    saved = file.read_bytes()
    file.write_bytes(saved.replace(b"[H01] KQ T", b"[H01] KQ ?"))
    draft = tmp_path / "draft"
    assert forms.run(file.parent, draft, draft=True)["pending"] == ["H01"]
    assert not (draft / "receipt.json").exists()
    with pytest.raises(ValueError):
        forms.run(file.parent, first)
    file.write_bytes(saved.replace(b"[H02]", b"Note for H01\n[H02]"))
    forms.run(file.parent, first)
    assert json.loads((first / "notes.json").read_bytes())["bpic2017_dev"]["H01"]
    forms.run(tmp_path / "B", second)
    assert wf.verified(first)
    with pytest.raises(ValueError):
        wf.review(first, first)
    report, _, _ = wf.review(first, second)
    assert set(report["disputes"]) == {"19", "H14"}
    assert report["agreement"]["bpic2017_dev"]["complete_match"] == 23
    d = tmp_path / "resolve.json"
    output = tmp_path / "gold.json"
    wf.write(d, report)
    with pytest.raises(ValueError):
        wf.seal(first, second, d, output, ["X", "Y"], "Z")
    for r in report["disputes"].values():
        r.update(choice="B", reason="simulated")
    d.write_text(json.dumps(report), encoding="utf-8")
    with pytest.raises(ValueError):
        wf.seal(first, second, d, output, ["X", "Y"], "Y")
    pin = wf.seal(first, second, d, output, ["X", "Y"], "Z")
    assert pin == forms.digest(output.read_bytes())
    payload = json.loads(output.read_bytes())
    assert payload["bpic2017_dev"][13]["status"] == "INACTIVE"
    assert payload["synthetic"][-1]["worlds"][2]["expected"][0]["status"] == "INACTIVE"
    with pytest.raises(ValueError):
        wf.score(output, "bad pin", tmp_path / "wrong.json")
    with pytest.raises(FileExistsError):
        wf.seal(first, second, d, output, ["X", "Y"], "Z")
    (first / "synthetic.json").write_text("[]", encoding="utf-8")
    with pytest.raises(ValueError):
        wf.review(first, second)


def test_bpictype_with_only_invented_events():
    rows = [
        row("a", "A_Accepted", 1),
        row("b", "O_Create Offer", 3),
        row("c", "O_Create Offer", 6),
    ]
    meta = {
        "item": "H99",
        "rule": "R08",
        "recipient": "Kiểm toán viên độc lập",
        "ref": "example",
        "allowed_shown_ids": ["E01", "E03"],
    }
    record = dict(
        meta,
        status="SATISFIED",
        kind="exact",
        internal_proofs=[["E01", "E02"], ["E01", "E03"]],
        proofs=[["E01", "E03"]],
    )
    mapping = {"E01": "a", "E02": "b", "E03": "c"}

    def run(r):
        a, w, g = bpic.bind(r, meta, rows, mapping, set(mapping))
        return grade_family(a, [w], [("R08", "explain")], [[g]], has_scope=False)[0]

    out = run(record)
    assert out["matched"] == 1 and out["scope_assessed"] == 0
    assert (
        run(dict(record, internal_proofs=[["E01", "E03"]]))["wrong_internal_proof"] == 1
    )
    with pytest.raises(ValueError):
        run(dict(record, recipient="Other"))
    with pytest.raises(ValueError):
        run(dict(record, proofs=[["E02", "E01"]]))


def test_observation_is_not_an_imputation():
    assert (
        bpic.observation(
            [row("a", "A_Create Application", 0, **{"case:RequestedAmount": 0})], "R20"
        )
        == "VIOLATION"
    )
    assert bpic.observation([row("a", "A_Create Application", 0)], "R20") == "UNKNOWN"
    events = [
        row("a", "O_Create Offer", 0),
        row("b", "O_Sent (mail and online)", 1, "a"),
        row("c", "A_Cancelled", 20161),
    ]
    for e in events:
        e["time:timestamp"] = datetime.fromisoformat(e["time:timestamp"])
    assert bpic.observation(events, "R15") == "SATISFIED"
    events[-1]["time:timestamp"] += timedelta(microseconds=1)
    assert bpic.observation(events, "R15") == "VIOLATION"
    assert bpic.observation(events[::2], "R15") == "UNKNOWN"
    assert bpic.observation(events[:-1], "R15") == "INACTIVE"
    assert wf.metric([("x", "x")])["cohen_kappa"] is None
