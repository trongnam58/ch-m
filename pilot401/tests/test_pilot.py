import shutil
import subprocess

import pytest

from pilot401 import study as s
from src.loan_v3 import common as c
from v40.tests.test_study import logs


@pytest.fixture
def pilot(tmp_path):
    root = tmp_path / "p"
    out = s.prepare(root, logs(), "synthetic")
    return root, s.verify(root, "synthetic", out["design"])


def fill(root, pack, **changes):
    who = pack["person"]
    directory = "participants" if who in s.PEOPLE else "references"
    data = {k: pack[k] for k in ("token", "study", "person")}
    data["answers"] = [
        {
            "task": item["task"],
            "label": "SATISFIED",
            "ms": 1000 + int(who[-1]),
            "opened": 1,
            "rows": [1],
            "confidence": 3,
        }
        for item in pack["tasks"]
    ]
    data["answers"][0].update(changes)
    c.dump(root / directory / f"{s.ID}-{who}.json", data)


def test_new_design(pilot):
    root, d = pilot
    assert len(d["predictions"]) == 22
    assert "private-" not in c.encode(d)
    for i, p in enumerate(s.PEOPLE + s.READERS):
        tasks = d["packets"][p]["tasks"]
        assert len({t["task"] for t in tasks}) == 22
        if i < 3:
            assert tasks[0]["arm"] == "ABC"[i]
        for t in tasks:
            if i >= 3 or t["arm"] == "A":
                assert not {"suggestion", "proof", "needs_coverage"}.intersection(t)
            else:
                assert t["suggestion"] == d["predictions"][t["task"]]["strict"]
                assert ("proof" in t) == (t["arm"] == "C")
    assert "Tập dượt" in (root / "P001.html").read_text(encoding="utf8")


def test_citations_do_not_change_consensus_and_missing_subject(pilot):
    root, d = pilot
    for p in (*s.READERS, "P001", "P002"):
        fill(root, d["packets"][p], rows=[2] if p == "P005" else [1])
    info = s.adjudicate(root, d)
    assert info["disputes"] == 0 and info["citation_disagreements"] == 1
    assert not (root / "adjudication/P006.html").exists()
    digest = s.seal(root, d)["gold"]
    assert all(
        x["label"] == "SATISFIED" for x in s.resolved(root, d)["labels"].values()
    )
    with pytest.raises(FileNotFoundError):
        s.score(root, d, digest)
    result = s.score(root, d, digest, ["P003"])
    assert result["complete_triplets"] == 0 and len(result["submissions"]) == 2
    assert result["machine_vs_blind"]["strict"]["decidable"] == 22
    with pytest.raises(FileExistsError):
        s.seal(root, d)


@pytest.mark.parametrize("timeout", [True, False])
def test_no_timeout_gold(pilot, timeout):
    root, d = pilot
    fill(root, d["packets"]["P004"])
    fill(root, d["packets"]["P005"], label="VIOLATION")
    assert s.adjudicate(root, d)["disputes"] == 1
    pack = s.comparison(root, d)["judge"]
    assert all(x["arm"] == "blind" and "suggestion" not in x for x in pack["tasks"])
    if timeout:
        fill(root, pack, label="TIMEOUT", ms=s.LIMIT, confidence=0, rows=[])
    result = s.seal(root, d, judge_withdrawn=not timeout)
    assert result["tasks"] == 21 and result["unresolved"] == 1
    assert "TIMEOUT" not in c.encode(c.read(root / "sealed/gold.json"))


def test_replacement_reader(pilot):
    root, d = pilot
    fill(root, d["packets"]["P004"])
    assert s.adjudicate(root, d, "P005")["disputes"] == 22
    fill(root, s.comparison(root, d, "P005")["judge"], label="VIOLATION")
    assert s.seal(root, d)["unresolved"] == 1


def test_practice_does_not_enter_answers(pilot, tmp_path):
    node = shutil.which("node")
    if not node:
        pytest.skip("Node unavailable")
    root, _ = pilot
    js = (
        (root / "P001.html")
        .read_text(encoding="utf8")
        .split("<script>")[1]
        .split("</script>")[0]
    )
    prefix = """
const assert=require('node:assert/strict'),tags={};
function elem(){return {insertRow:elem,insertCell:elem,add(){},append(){},setAttribute(){},replaceChildren(){},value:""}}
const document={getElementById:id=>tags[id]??=elem(),createElement:elem,addEventListener(){}};
const window={scrollTo(){},addEventListener(){}},Option=function(){},setInterval=()=>{};
"""
    suffix = """
show();assert(practice);save(true);assert(!practice);assert.equal(answers.length,0);
show();assert.equal(el("aid").hidden,true);save(true);assert.equal(answers.length,1);
assert.equal(answers[0].task,packet.tasks[0].task);
"""
    f = tmp_path / "browser.cjs"
    f.write_text(prefix + js + suffix, encoding="utf8")
    subprocess.run([node, str(f)], timeout=15, check=True)
