"""Integration boundaries. Every experiment and official input here is a stub."""

import json
import subprocess
from pathlib import Path

import pytest

from v53.benchmark import PRIMARY
from v54 import __main__ as cli
from v54 import engine, release, report
from v54.routing import queue_rows


def forbid(*args, **kwargs):
    pytest.fail("Unexpected access to experiment inputs")


@pytest.mark.parametrize(
    "args",
    [
        ["heldout"],
        ["heldout", "--verify"],
        ["dev", "--confirm-heldout"],
        ["check", "--confirm-heldout"],
        ["study", "--verify"],
        ["feedback"],
        ["study", "--register", "file.json"],
        ["feedback", "--reply", "file.json"],
        ["score"],
        ["study", "--gold-sha256", "fake"],
        ["dev", "--workers", "0"],
        ["heldout", "--confirm"],
        ["check", "--output", "item"],
    ],
)
def test_invalid_cli_rejects_before_access(monkeypatch, args):
    monkeypatch.setattr(release, "check", forbid)
    monkeypatch.setattr(release, "run", forbid)
    with pytest.raises(SystemExit):
        cli.main(args + ["--lock-sha256", "pin"])


def test_boundaries(monkeypatch, tmp_path):
    monkeypatch.setattr(release.release, "load", forbid)
    monkeypatch.setattr(release.frozen, "build", forbid)
    for split, consent in [("test", False), ("heldout", False), ("smoke", True)]:
        with pytest.raises(ValueError):
            release.build(tmp_path, split, "pin", 1, consent)
    monkeypatch.setattr(release, "BASE", tmp_path)
    for key in ("v52_official_output_exists", "v53_official_output_exists"):
        status = {
            "v52_official_output_exists": False,
            "v53_official_output_exists": False,
        }
        status[key] = True
        monkeypatch.setattr(release, "check", lambda pin, status=status: status)
        with pytest.raises(ValueError, match="already opened"):
            release.run("heldout", "pin", 1, True)


def test_cli_study_and_feedback_use_sealed_dev(monkeypatch, tmp_path):
    from v54 import feedback, study

    monkeypatch.setattr(release, "BASE", tmp_path)
    monkeypatch.setattr(release, "check", lambda pin: None)
    opened = []
    monkeypatch.setattr(release, "inspect", lambda *args: opened.append(args))
    monkeypatch.setattr(study, "run", lambda *args: args)
    monkeypatch.setattr(feedback, "run", lambda *args: args)
    pin = ["--lock-sha256", "pin"]
    assert cli.main(["study"] + pin) == (
        "study",
        release.STUDY,
        tmp_path / "dev",
        "pin",
        None,
    )
    feedback_cmd = [
        "feedback",
        *pin,
        "--register",
        "source",
        "--register-sha256",
        "x",
        "--reply",
        "reply",
        "--output",
    ]
    assert cli.main(feedback_cmd + ["set1"]) == (
        tmp_path / "dev",
        tmp_path / "feedback" / "set1",
        Path("source"),
        "x",
        Path("reply"),
        "pin",
    )
    assert opened == [(tmp_path / "dev", "dev", "pin")] * 2
    for directory in ("..", "NUL", "com1", "bad.out", "../dev", "dir/x", ""):
        with pytest.raises(SystemExit):
            cli.main(feedback_cmd + [directory])


def test_published_run_replay_and_tamper(monkeypatch, tmp_path):
    monkeypatch.setattr(release, "BASE", tmp_path)
    monkeypatch.setattr(release, "check", lambda pin: {})
    monkeypatch.setattr(engine, "manifest", lambda *args: ("digest", {"sample": {}}))
    monkeypatch.setattr(release.release, "load", lambda *args: ({}, {}))
    monkeypatch.setattr(engine, "infer", lambda *args: ({}, {"clean": {}}, []))
    monkeypatch.setattr(engine, "targets", lambda *args: {})

    def score(folder, *args):
        for p in ("by_rule.csv", "budget.csv", "scores.csv"):
            (folder / p).write_bytes(b"")
        return [], []

    monkeypatch.setattr(engine, "score", score)
    monkeypatch.setattr(release.ranking, "evaluate", forbid)
    run = release.run("smoke", "pin", 2)
    assert release.run("smoke", "pin", 1, verify=True) == run | {"verified": True}
    with pytest.raises(FileExistsError):
        release.run("smoke", "pin", 1)
    (tmp_path / "smoke" / "queue.html").write_bytes(b"changed")
    with pytest.raises(ValueError, match="changed"):
        release.run("smoke", "pin", 1, verify=True)


def test_official_branch_only_uses_nested_fresh_baseline(monkeypatch, tmp_path):
    def fake_baseline(folder, split, pin, workers, confirmed, fresh):
        assert (folder, split, pin, workers, confirmed, fresh) == (
            tmp_path / "baseline",
            "heldout",
            engine.PIN,
            2,
            True,
            True,
        )
        raise RuntimeError("Mock boundary")

    monkeypatch.setattr(release.release, "load", forbid)
    monkeypatch.setattr(release.frozen, "build", fake_baseline)
    with pytest.raises(RuntimeError, match="Mock boundary"):
        release.build(tmp_path, "heldout", "pin", 2, True)


def test_label_join_rejects_drift(monkeypatch, tmp_path):
    monkeypatch.setattr(
        engine, "manifest", lambda *args: ("digest", {"unique_views": 1})
    )
    case = {"R12": "UNKNOWN"}
    cache = {"u": (case, {}, {"R12"}, {"R12": {"proof_digest": "proof"}})}
    records = [
        {
            "view": "u",
            "predictions": {PRIMARY: case, "kg_trace": {"R12": "VIOLATION"}},
            "proof_digest": "proof",
        },
        {
            "scenario": "clean",
            "selected": [["c", "u"]],
            "reference": {"c": {"R12": "VIOLATION"}},
        },
    ]

    def read():
        (tmp_path / "ledger.jsonl").write_text(
            "".join(json.dumps(r) + "\n" for r in records)
        )
        return engine.targets(tmp_path, "dev", cache, {"clean": {"c": "u"}})

    assert read() == records[1]["reference"]
    records[0]["proof_digest"] = "different"
    with pytest.raises(ValueError, match="proof"):
        read()
    records[0]["predictions"][PRIMARY] = {}
    with pytest.raises(ValueError, match="decisions"):
        read()


def example(cid):
    item = {
        "state": "UNKNOWN",
        "missing_witness": True,
        "rule": "R12",
        "tier": 0,
        "tasks": [
            {
                "anchor": 1,
                "activity": "</script><script>forbidden()",
                "context": [],
                "source": "call_log",
                "target": "application",
            }
        ],
    }
    return next(queue_rows(cid, "u", {"R12": item}))


def test_group_keys_cannot_cross_cases(tmp_path):
    rows = [example("a"), example("b")]
    rows[0]["tasks"][0]["lookup"] = rows[1]["tasks"][0]["lookup"]
    with pytest.raises(ValueError, match="Mismatched"):
        engine.write_queue(tmp_path, rows)


def test_queue_search_pagination_and_download(tmp_path):
    rows = [example(f"case-{i}") for i in range(10)]
    stats = engine.write_queue(tmp_path, rows)
    page = report.queue_html(rows, stats, "dev").decode()
    assert page.count("</script>") == 2
    payload = page.split('id="payload">')[1].split("</script>")[0]
    assert json.loads(payload)["rows"] == rows
    js = page.split("<script>")[1].split("</script>")[0]
    harness = (
        """
    const assert=require('node:assert/strict');
    let exported;
    const elements={};
    function elem(){return {value:'',children:[],appendChild(x){this.children.push(x)},
      setAttribute(){},replaceChildren(){this.children=[]},click(){exported=this.download}}}
    const document={createElement:elem,getElementById(k){return elements[k]??=elem()}};
    document.getElementById('payload').textContent="""
        + json.dumps(payload)
        + """;
    const URL={createObjectURL(){return 'blob'},revokeObjectURL(){}};
    const setTimeout=(fn)=>fn();
    """
    )
    post = """
    assert.equal($('list').children.length,8);
    $('next').onclick();assert.equal($('list').children.length,2);
    $('prev').onclick();assert.equal($('list').children.length,8);
    $('q').value='CASE-5';refresh();assert.equal(filtered.length,1);
    $('detail').children.at(-1).onclick();assert.equal(exported,'BPIC54-case-5-R12.json');
    $('state').value='CONFLICT';refresh();assert.equal(filtered.length,0);
    $('reset').onclick();assert.equal(filtered.length,10);
    $('tier').value='1';refresh();assert.equal(filtered.length,0);
    """
    subprocess.run(
        ["node", "-"], input=(harness + js + post).encode(), check=True, timeout=15
    )
