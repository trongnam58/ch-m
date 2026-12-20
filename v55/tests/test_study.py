"""Only synthetic events and responses in temporary directories."""

import json
import shutil
import subprocess
from collections import Counter

import pytest

from v5.graph import CASE, LIFE, TIME
from v55 import study as s


@pytest.fixture
def pilot(tmp_path, monkeypatch):
    logs, decisions = {}, []
    for i in range(s.N):
        cid = f"private-{i}"
        logs[cid] = [
            {
                CASE: cid,
                s.ACT: act,
                LIFE: "complete",
                TIME: f"2016-01-0{n}T00:00:00Z",
                "EventID": f"event-secret-{i}-{n}",
                "case:RequestedAmount": 5000,
                "org:resource": "staff-secret",
            }
            for n, act in enumerate(s.TRIGGER.values(), 1)
        ]
        decisions.append(
            {
                "case_key": s.case_key(cid),
                "decisions": dict.fromkeys(
                    s.TRIGGER, "UNKNOWN" if i < 4 else "SATISFIED"
                ),
            }
        )

    def load(split, confirmed):
        assert (split, confirmed) == ("dev", False)
        return logs, {"source": s.DEV_SHA}

    monkeypatch.setattr(s.release, "load", load)
    dev, home = tmp_path / "dev", tmp_path / "pilot"
    dev.mkdir()
    raw = b"".join(map(s._bytes, decisions))
    (dev / "manifest.json").write_bytes(
        s._bytes({"split": "dev", "files": {"decisions.jsonl": s.sha(raw)}})
    )

    def run(mode, digest=None):
        return s.run(mode, home, dev, "pin", digest)

    # The predictions themselves are unavailable while sampling or sealing.
    run("study")
    design, packs = s._design(dev, "pin")
    return home, run, design, packs, raw


def submit(home, pack, ms, edits=None):
    p = pack["person"]
    root = home / ("participants" if p in s.PEOPLE else "references")
    path = root / f"{s.ID}-{p}.json"
    data = {k: pack[k] for k in ("study", "person", "token")}
    answers = []
    for t in pack["tasks"]:
        a = {
            "task": t["task"],
            "ms": ms,
            "hidden": False,
            "label": "SATISFIED",
            "source": "call_log",
            "rows": [1],
        }
        a.update((edits or {}).get(t["task"], {}))
        answers.append(a)
    path.write_bytes(s._bytes(data | {"answers": answers}))
    return path


def test_no_predictions_and_balanced_tasks(pilot):
    home, run, design, packs, _ = pilot
    assert sorted(p.name for p in home.glob("*.html")) == ["P004.html", "P005.html"]
    assert len({pair[0] for pair in design["index"].values()}) == s.N
    with pytest.raises(FileExistsError):
        run("study")
    for p in s.READERS:
        page = (home / f"{p}.html").read_bytes()
        assert page == s._page(packs[p])
        for token in (
            b"secret",
            b"private-",
            b"2016-01",
            b'"decisions"',
            b'"label":',
            b'"source":',
        ):
            assert token not in page
        assert packs[p]["limit"] is None
        assert all(
            t["arm"] == "blind" and "triggers" not in t and "related" not in t
            for t in packs[p]["tasks"]
        )
    for p in s.PEOPLE:
        ts = packs[p]["tasks"]
        assert {t["task"] for t in ts} == set(design["index"])
        assert Counter((t["rule"], t["arm"]) for t in ts) == {
            (k, a): 1 for k in s.TRIGGER for a in s.ARMS
        }
    for i in range(s.N):
        ts = [packs[p]["tasks"][i] for p in s.PEOPLE]
        assert {t["arm"] for t in ts} == set(s.ARMS)
        assert len({t["task"] for t in ts}) == 1
        assert all(t["log"] == ts[0]["log"] for t in ts)


def test_dispute_cost_seal_and_blind_scoring(pilot):
    home, run, design, packs, raw = pilot
    a, b = [packs[p] for p in s.READERS]
    keys = list(design["index"])
    submit(home, a, 130000)
    second = submit(
        home,
        b,
        110000,
        {
            keys[0]: {"label": "UNKNOWN"},
            keys[1]: {"source": "offers"},
            keys[2]: {"rows": [2]},
        },
    )
    result = run("adjudicate")
    assert result["disputes"] == 3
    assert result["matches"] == dict.fromkeys(["label", "source", "rows"], 14)
    assert result["label_kappa"] == pytest.approx(0)
    judge = s._compare(home, design, packs)[1]
    assert {t["task"] for t in judge["tasks"]} == set(keys[:3])
    assert all(t["arm"] == "blind" and "label" not in t for t in judge["tasks"])
    with pytest.raises(ValueError):
        run("seal")
    submit(home, judge, 60000, {keys[0]: {"label": "UNKNOWN"}})
    result = run("seal")
    digest = result["gold_sha256"]
    assert result["effort"]["person_minutes"] == 63
    assert result["effort"]["need_more_evidence"] == 1
    for i, p in enumerate(s.PEOPLE):
        expired = {"ms": s.LIMIT, "label": "TIMEOUT", "source": None, "rows": []}
        submit(home, packs[p], 5000 + i, {keys[0]: expired} if i == 0 else {})
    with pytest.raises(ValueError, match="digest"):
        run("score", "0" * 64)
    original = second.read_bytes()
    submit(home, b, 1200)
    with pytest.raises(ValueError, match="Changed"):
        run("score", digest)
    second.write_bytes(original)
    path = home.parent / "dev/decisions.jsonl"
    path.write_bytes(raw + b" ")
    with pytest.raises(ValueError, match="Changed model"):
        run("score", digest)
    path.write_bytes(raw)
    scores = run("score", digest)
    assert scores["machine"]["human_review_requests"] == 4
    assert sum(r["timeouts"] for r in scores["arms"].values()) == 1
    assert sum(r["exact_matches"] for r in scores["arms"].values()) == 42
    assert (home / "report/scores.json").is_file()


def test_reject_malformed_or_early_answers(pilot):
    home, run, design, packs, _ = pilot
    a, b = [packs[p] for p in s.READERS]
    k = next(iter(design["index"]))
    for edit in (
        {"ms": True},
        {"ms": 0},
        {"label": "bad"},
        {"source": None},
        {"rows": []},
        {"rows": [True]},
        {"rows": [1, 1]},
        {"rows": [6]},
        {"hidden": 1},
        {"task": "wrong"},
        {"label": "TIMEOUT", "ms": s.LIMIT, "source": None, "rows": []},
    ):
        submit(home, a, 1500, {k: edit})
        with pytest.raises(ValueError):
            s._answers(home, a)
    submit(home, a, 1234)
    submit(home, b, 1234)
    with pytest.raises(ValueError, match="Identical"):
        run("adjudicate")
    submit(home, b, 1235)
    participant = packs[s.PEOPLE[0]]
    submit(home, participant, s.LIMIT)
    with pytest.raises(ValueError, match="technical"):
        s._answers(home, participant)
    with pytest.raises(ValueError, match="before"):
        run("adjudicate")
    (home / "P004.html").write_bytes(b"changed")
    with pytest.raises(ValueError, match="Changed"):
        run("adjudicate")
    with pytest.raises(ValueError, match="frozen dev"):
        s.run("study", home, home.parent / "other", "pin")


def test_consensus_needs_no_judge_and_refuses_gold_tampering(pilot):
    home, run, _, packs, _ = pilot
    for i, p in enumerate(s.READERS):
        submit(home, packs[p], 3000 + i)
    result = run("adjudicate")
    assert result["disputes"] == 0 and result["label_kappa"] is None
    assert not (home / "adjudication/P006.html").exists()
    seal = run("seal")
    path = home / "sealed/gold.json"
    data = json.loads(path.read_bytes())
    data["labels"] = {}
    path.write_bytes(s._bytes(data))
    with pytest.raises(ValueError, match="Changed"):
        run("score", seal["gold_sha256"])


@pytest.mark.skipif(shutil.which("node") is None, reason="Node.js unavailable")
def test_deadline_does_not_apply_to_blind_readers(pilot):
    _, _, _, packs, _ = pilot
    mock = """
    const assert=require("node:assert/strict"), nodes={};
    const document={hidden:false,addEventListener(){},
      getElementById(i){return nodes[i]??={querySelectorAll:()=>[{value:"1"}]};}};
    """
    exercise = """
    started=performance.now();wall=Date.now()-125000;running=true;hidden=false;
    $("label").value="UNKNOWN";$("source").value="offers";$("submit").onclick();
    const a=answers[0];
    assert.equal(a.label,limit ? "TIMEOUT" : "UNKNOWN");
    assert.equal(a.source,limit ? null : "offers");
    assert.deepEqual(a.rows,limit ? [] : [1]);
    assert.ok(limit ? a.ms===limit : a.ms>120000);
    """
    for p in (s.READERS[0], s.PEOPLE[0]):
        js = s._page(packs[p]).decode().split("<script>")[1].split("</script>")[0]
        data = s.encode(packs[p])
        script = (
            mock
            + f'document.getElementById("packet").textContent={json.dumps(data)};\n'
            + js
            + exercise
        )
        subprocess.run(["node", "-"], input=script.encode(), check=True)
