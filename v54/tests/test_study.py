"""Protocol checks with synthetic, temporary responses only."""

import json
import shutil
import subprocess
from collections import Counter
from pathlib import Path

import pytest

from v5.graph import ACT, CASE, LIFE, TIME
from v54 import study as s


@pytest.fixture
def pilot(tmp_path, monkeypatch):
    logs, queue = {}, []
    for i in range(s.N):
        cid = f"private-{i}"
        logs[cid] = [
            {
                CASE: cid,
                ACT: activity,
                LIFE: "complete",
                TIME: f"2016-01-0{n}T00:00:00Z",
                "EventID": f"secret-{i}-{n}",
            }
            for n, activity in enumerate(("W_Call after offers", "A_Validating"), 1)
        ]
        event = s.Graph.build(s.visible(logs[cid]), s.key("blind-view")).events[1]
        queue.append(
            {
                "tier": 0,
                "case_key": s.case_key(cid),
                "rule": "R12",
                "state": "UNKNOWN",
                "tasks": [
                    {
                        "source": "call_log",
                        "anchor": 2,
                        "event": event.uid,
                        "context": [["earlier_abort", 1]],
                    }
                ],
            }
        )

    def dev_only(split, confirmed):
        assert (split, confirmed) == ("dev", False)
        return logs, {"source": s.DEV_SHA}

    monkeypatch.setattr(s.release, "load", dev_only)
    monkeypatch.setattr(s.previous, "assign", lambda _: [])
    dev = tmp_path / "dev"
    dev.mkdir()
    raw = b"".join(map(s._bytes, queue))
    (dev / "queue.jsonl").write_bytes(raw)
    (dev / "manifest.json").write_bytes(
        s._bytes({"split": "dev", "files": {"queue.jsonl": s.sha(raw)}})
    )
    home = tmp_path / "pilot"

    def run(mode, digest=None):
        return s.run(mode, home, dev, "test-pin", digest)

    run("study")
    return home, run, s._design(dev, "test-pin")


def submit(home, pack, ms, timeouts=()):
    p = pack["person"]
    folder = "participants" if p in s.PEOPLE else "references"
    path = home / folder / f"{s.ID}-{p}.json"
    answers = []
    for t in pack["tasks"]:
        expired = t["task"] in timeouts
        answers.append(
            {
                "task": t["task"],
                "source": "TIMEOUT" if expired else "call_log",
                "rows": [] if expired else [1],
                "ms": s.LIMIT if expired else ms,
                "hidden": False,
            }
        )
    data = {k: pack[k] for k in ("study", "person", "token")}
    path.write_bytes(s._bytes(data | {"answers": answers}))
    return path


def test_balanced_blind_and_anonymous(pilot):
    home, run, (_, packs) = pilot
    assert not (home / "sealed").exists()
    with pytest.raises(FileExistsError):
        run("study")
    for p, pack in packs.items():
        items = pack["tasks"]
        assert len({t["task"] for t in items}) == s.N
        page = s._page(pack)
        for field in (b"private-", b"secret-", b"2016-01", b"UNKNOWN", b'"source":'):
            assert field not in page
        if p in s.PEOPLE:
            assert Counter(t["arm"] for t in items) == dict.fromkeys(s.ARMS, 6)
        else:
            assert all(t["arm"] == "blind" for t in items)
        for t in items:
            assert ("anchors" in t) == (t["arm"] in ("trace", "context"))
            assert ("cues" in t) == (t["arm"] == "context")
    for i in range(s.N):
        assert {packs[p]["tasks"][i]["arm"] for p in s.PEOPLE} == set(s.ARMS)
    for t in packs[s.READERS[0]]["tasks"]:
        variants = [
            v for p in s.PEOPLE for v in packs[p]["tasks"] if v["task"] == t["task"]
        ]
        assert {v["arm"] for v in variants} == set(s.ARMS)
        assert all(v["log"] == t["log"] for v in variants)


def test_resolution_timings_and_seal(pilot):
    home, run, (design, packs) = pilot
    a, b = [packs[p] for p in s.READERS]
    k, u = [t["task"] for t in a["tasks"][:2]]
    submit(home, a, 3100)
    reader = submit(home, b, 3200, [k, u])
    assert run("adjudicate")["disputes"] == 2
    judge = s._compare(home, design, packs)[1]
    assert all(t["arm"] == "blind" for t in judge["tasks"])
    submit(home, judge, 1500, [u])
    seal = run("seal")
    digest = seal["gold_sha256"]
    assert seal["unresolved"] == 1
    for i, p in enumerate(s.PEOPLE):
        submit(home, packs[p], 2000 + i, [k] if i == 0 else [])
    with pytest.raises(ValueError, match="wrong gold"):
        run("score", "0" * 64)
    original = reader.read_bytes()
    submit(home, b, 3500, [k, u])
    with pytest.raises(ValueError, match="Changed"):
        run("score", digest)
    reader.write_bytes(original)
    result = run("score", digest)
    arms = list(result["arms"].values())
    assert all(a["resolved"] == 17 for a in arms)
    assert sum(a["exact_matches"] for a in arms) == 50
    assert sum(a["timeouts"] for a in arms) == 1
    assert sum(a["total_ms"] for a in arms) == s.LIMIT + 18 * 6003 - 2000
    assert (home / "report/scores.json").is_file()


def test_reject_drift_and_invalid_responses(pilot):
    home, run, (_, packs) = pilot
    pack = packs[s.READERS[0]]
    path = submit(home, pack, 5000)
    original = path.read_bytes()
    for edit in (
        {"ms": True},
        {"ms": 0},
        {"ms": s.LIMIT},
        {"source": "TIMEOUT"},
        {"rows": [True]},
        {"rows": [3]},
        {"rows": [1, 1]},
        {"hidden": 1},
        {"source": "other"},
        {"task": "wrong"},
    ):
        data = json.loads(original)
        data["answers"][0].update(edit)
        path.write_bytes(s._bytes(data))
        with pytest.raises(ValueError):
            s._answers(path.parent, pack)
    path.write_bytes(original)
    submit(home, packs[s.READERS[1]], 5000)
    with pytest.raises(ValueError, match="Identical reader"):
        run("adjudicate")
    (home / "P004.html").write_text("changed")
    with pytest.raises(ValueError, match="Changed"):
        run("adjudicate")
    (home.parent / "dev/queue.jsonl").write_bytes(b"")
    with pytest.raises(ValueError, match="queue mismatch"):
        run("adjudicate")
    with pytest.raises(ValueError, match="pinned dev"):
        s.run("study", home, Path("wrong-split"), "test-pin")


@pytest.mark.skipif(shutil.which("node") is None, reason="Node.js unavailable")
def test_browser_deadline_even_if_timer_callback_is_delayed(pilot):
    _, _, (_, packs) = pilot
    html = s._page(packs[s.PEOPLE[0]]).decode()
    js = html.split("<script>")[1].split("</script>")[0]
    mock = """
    const assert = require("node:assert/strict");
    const nodes = {};
    const document = {
      hidden: false, addEventListener(){},
      getElementById(id) {return nodes[id] ??= {querySelectorAll:()=>[{value:"1"}]};}
    };
    document.getElementById("packet").textContent = JSON.stringify({
      study:"BPIC54",person:"P001",token:"x",limit:90000,tasks:[{task:"x"}]
    });
    """
    delayed = """
    startTick=performance.now(); startWall=Date.now()-91000; running=true; hidden=true;
    $("source").value="call_log"; $("submit").onclick();
    assert.deepEqual(answers,[{task:"x",source:"TIMEOUT",rows:[],ms:90000,hidden:true}]);
    assert.equal($("save").hidden,false);
    """
    subprocess.run(["node", "-"], input=(mock + js + delayed).encode(), check=True)
