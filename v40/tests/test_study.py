"""All responses in these tests are temporary synthetic fixtures."""

import shutil
import subprocess
from collections import Counter

import pytest

from src.loan_v3 import common as c
from v40 import study as s

from .test_rules import CASE, event, sample


def logs():
    rows = sample() + [
        event(11, "A_Create Application", **{"case:ApplicationType": "Limit raise"}),
        event(12, "A_Concept"),
        event(13, "A_Denied"),
        event(14, "O_Created", "A"),
    ]
    return {
        f"private-{j}": [
            r | {CASE: f"private-{j}", "org:resource": "secret"} for r in rows
        ]
        for j in range(25)
    }


@pytest.fixture
def pilot(tmp_path):
    folder = tmp_path / "pilot"
    result = s.prepare(folder, logs(), "pin")
    return folder, s.verify(folder, "pin", result["design"])


def synthetic(folder, pack, **override):
    data = {k: pack[k] for k in ("study", "person", "token")}
    data["answers"] = [
        {
            "task": item["task"],
            "label": "SATISFIED",
            "ms": 1234,
            "confidence": 3,
            "rows": [1],
            "opened": 1,
        }
        for item in pack["tasks"]
    ]
    data["answers"][0].update(override)
    c.dump(folder / (s.ID + "-" + pack["person"] + ".json"), data)


def test_blinding_rotation_anonymization_and_tampering(pilot):
    folder, d = pilot
    by_task = {}
    assert len(list(folder.glob("*.html"))) == 6
    assert "private-" not in c.encode(d) and "secret" not in c.encode(d)
    assert "EventID" not in c.encode(d) and "OfferID" not in c.encode(d)
    assert d == s.design(dict(reversed(list(logs().items()))), "pin")
    for pid, p in d["packets"].items():
        assert len(p["tasks"]) == len({t["rule"] for t in p["tasks"]}) == 25
        if pid in s.READERS:
            assert all(
                t["arm"] == "blind" and "proof" not in t and "suggestion" not in t
                for t in p["tasks"]
            )
            continue
        assert sorted(Counter(t["arm"] for t in p["tasks"]).values()) == [8, 8, 9]
        for t in p["tasks"]:
            assert ("suggestion" in t) == (t["arm"] != "A")
            assert ("proof" in t) == (t["arm"] == "C")
            by_task.setdefault(t["task"], {})[t["arm"]] = t
    assert all(
        set(v) == set("ABC") and v["B"]["suggestion"] == v["C"]["suggestion"]
        for v in by_task.values()
    )
    assert b"</script><script>" not in s.render({"name": "</script><script>"})
    (folder / "P002.html").write_text("bad")
    with pytest.raises(ValueError):
        s.verify(folder, "pin", c.digest(folder / "design.json"))
    with pytest.raises(FileExistsError):
        s.prepare(folder, logs(), "pin")


@pytest.mark.parametrize(
    "diff",
    [
        {},
        {"label": "VIOLATION"},
        {"rows": [2]},
        {"label": "TIMEOUT", "rows": [], "confidence": 0, "ms": s.LIMIT},
    ],
)
def test_blind_to_sealed_and_score(pilot, diff):
    folder, d = pilot
    packs = d["packets"]
    for pid in s.READERS:
        synthetic(folder / "references", packs[pid], **(diff if pid == "P005" else {}))
    assert s.adjudicate(folder, d)["disputes"] == int(bool(diff))
    assert (folder / "adjudication/P006.html").exists() == bool(diff)
    if diff:
        judge = s.comparison(folder, d)["judge"]
        assert len(judge["tasks"]) == 1 and "suggestion" not in judge["tasks"][0]
        with pytest.raises(FileNotFoundError):
            s.seal(folder, d)
        synthetic(folder / "references", judge)
    gold = s.seal(folder, d)["gold"]
    for pid in s.PEOPLE:
        synthetic(folder / "participants", packs[pid])
    with pytest.raises(ValueError):
        s.score(folder, d, "x")
    result = s.score(folder, d, gold)
    assert all(
        r["tasks"] == r["correct"] == r["exact_citations"] == 25 and r["opens"] == 25
        for r in result.values()
    )
    assert len(c.read(folder / "report/scores.json")["paired_by_task"]) == 25
    with pytest.raises(FileExistsError):
        s.score(folder, d, gold)


@pytest.mark.parametrize(
    "bad",
    [
        {"rows": [True]},
        {"rows": [0]},
        {"rows": []},
        {"task": "another"},
        {"label": "TIMEOUT"},
        {"ms": 0},
        {"confidence": -1},
        {"ms": True},
        {"rows": [1, 1]},
        {"label": "other"},
        {"opened": -2},
    ],
)
def test_invalid_response(tmp_path, bad):
    pack = s.packet("dummy", [{"task": "trial", "log": [{}]}])
    synthetic(tmp_path, pack, **bad)
    with pytest.raises(ValueError):
        s.replies(tmp_path, pack)


def test_changed_reader_and_unanswerable():
    with pytest.raises(ValueError):
        s.assign({})
    assert s.measure([])["accuracy"] is None
    assert (
        s.measure(
            [({"ms": 10, "label": "UNKNOWN", "opened": 1}, {"label": "UNKNOWN"})]
        )["decidable"]
        == 0
    )


def test_browser_logic(tmp_path):
    node = shutil.which("node")
    if not node:
        pytest.skip("Optional Node runtime")
    t = {
        "arm": "blind",
        "log": [{"activity": "a", "details": {}, "life": "complete", "seconds": 0}],
        "rule": "R",
        "question": "?",
    }
    pack = s.packet("reader", [t | {"task": str(i)} for i in range(2)])
    script = s.render(pack).decode().split("<script>")[1].split("</script>")[0]
    prefix = """
const assert=require('node:assert/strict'), tags={};
function element(){return {insertRow:element,insertCell:element,add(){},append(){},setAttribute(){},replaceChildren(){},value:""}}
const document={getElementById:id=>tags[id]??=element(),createElement:element,addEventListener(){}};
const window={scrollTo(){},addEventListener(){}},Option=function(){},setInterval=()=>{};
let now=0; const performance={now:()=>now};
"""
    suffix = """
show();save(false);assert.equal(answers.length,0);
now=500;document.hidden=true;tick();now+=300000;document.hidden=false;tick();
el("answer").value="UNKNOWN";el("certainty").value="3";el("next").onclick();
assert.equal(answers[0].ms,500);show();now+=limit;el("next").onclick();
assert.equal(answers.length,2);assert.equal(answers[1].label,"TIMEOUT");assert.equal(el("done").hidden,false);
"""
    f = tmp_path / "browser.cjs"
    f.write_text(prefix + script + suffix, encoding="utf8")
    subprocess.run([node, str(f)], check=True, timeout=15)
