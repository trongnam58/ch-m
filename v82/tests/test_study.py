"""No real cases, authorized packets, human responses or scores used by these tests."""

import hashlib
import json
import shutil
import subprocess
from collections import Counter

import pytest

from v82 import study


def demo_logs():
    by_case = {}
    for case in range(16):
        cid = f"CaseSecret_{case}"
        log = []
        by_case[cid] = log
        for i in range(1 + case % 2):
            oid = f"offer-private-{case}-{i}"
            for activity in (
                study.CREATE,
                "O_Created",
                study.SENT,
                "O_Accepted",
                "O_Cancelled",
                "A_Validating",
                "A_Cancelled",
                "A_Pending",
                "UNRELATED-PRIVATE",
            ):
                log.append(
                    {
                        "case:concept:name": cid,
                        "concept:name": activity,
                        "lifecycle:transition": "complete",
                        "org:resource": "SENSITIVE",
                        "EventID": oid
                        if activity == study.CREATE
                        else f"event-private-{case}-{len(log)}",
                        "OfferID": oid if activity.startswith("O_") else None,
                        "time:timestamp": f"2026-01-01T00:00:{len(log):02}+00:00",
                        "MonthlyCost": 100,
                        "OfferedAmount": 3000,
                        "CreditScore": 5,
                    }
                )
    return by_case


def backend(rows):
    hints = {
        r: {"evidence": [rows[0]["EventID"]], "state": "NEVER_SHARE_LABEL"}
        for r in study.RULES
    }
    return {"kg": hints, "sql": hints}


def stage(tmp_path):
    home = tmp_path / "pilot"
    logs = demo_logs()
    study.prepare(
        home,
        study.proposal(logs, "synthetic") | {"approved": True},
        logs,
        "synthetic",
        backend,
    )
    return home


def form(page):
    return json.loads(
        page.read_text(encoding="utf8").split('id="packet">')[1].split("</script>")[0]
    )


def submit(
    home, page, *, dispute=False, timeout=False, fake_offer=False, all_paths=False
):
    payload = form(page)
    responses = []
    for i, task in enumerate(payload["tasks"]):
        first = {"offers": ["O1"], "rows": [1], "action": "offers"}
        second = {"offers": ["O1"], "rows": [1], "action": "reconcile"}
        if fake_offer:
            second["offers"] = ["O99"]
        responses.append(
            {
                "task": task["task"],
                "state": "UNKNOWN",
                "ms": 1000 + int(payload["person"][1:]),
                "hidden": False,
                "solutions": [first, second] if all_paths else [second],
            }
        )
        if dispute and task["rule"] == "R16":
            responses[-1]["state"] = "CONFLICT"
        if timeout and i == 0:
            responses[-1].update(state="TIMEOUT", ms=payload["limit"], solutions=[])
    submission = {k: payload[k] for k in ["study", "person", "token"]}
    target = home / "inbox" / (payload["person"] + ".json")
    study._write(target, submission | {"answers": responses, "consent": True})


def test_proposal_and_scope_cannot_be_extended(tmp_path):
    logs = demo_logs()
    proposal = study.proposal(logs, "synthetic")
    assert proposal["approved"] is False and len(proposal["tasks"]) == 16
    assert "CaseSecret" not in study._json(proposal)
    with pytest.raises(ValueError, match="approval"):
        study.prepare(tmp_path / "unapproved", proposal, logs, "synthetic", backend)
    with pytest.raises(ValueError, match="approval"):
        study.prepare(
            tmp_path / "different",
            proposal | {"approved": True},
            logs,
            "different",
            backend,
        )
    with pytest.raises(ValueError, match="distinct aliases"):
        study.proposal(logs, "synthetic", testers=("P101", "P102", "P006"))
    assert not list(tmp_path.iterdir())


def test_distinct_views_and_balanced_assignments(tmp_path):
    home = stage(tmp_path)
    d = study._design(home)
    assert len(d["tasks"]) == 16
    counts = Counter()
    for p, schedule in d["schedule"].items():
        assert len({x[0] for x in schedule}) == len(schedule) == 16
        assert Counter((d["tasks"][k]["view"]["rule"], a) for k, a in schedule) == {
            (rule, a): 1 for rule in study.RULES for a in study.ARMS
        }
        for k, arm in schedule:
            counts[k, arm] += 1
        packet = study._packet(d, p)
        assert sum("source_hint" in t for t in packet["tasks"]) == 8
        assert all(t["highlights"] == [1] for t in packet["tasks"])
    assert all({counts[k, a] for a in study.ARMS} == {1, 2} for k in d["tasks"])
    for page in (home / "readers").glob("*.html"):
        raw = study._json(form(page))
        for forbidden in (
            "event-private",
            "CaseSecret",
            "offer-private",
            "SENSITIVE",
            "UNRELATED",
            "2026-01-01",
            "NEVER_SHARE_LABEL",
            "source_hint",
            "highlights",
            "evidence",
            "P001",
            "org:resource",
        ):
            assert forbidden not in raw
        for t in form(page)["tasks"]:
            assert all(
                set(e["values"]) <= set(study.ATTRS.get(t["rule"], ()))
                for e in t["events"]
            )
    assert not (home / "sealed").exists()


def test_real_engines_on_same_minimized_synthetic_input(tmp_path):
    from v82.matched import compare

    logs = demo_logs()
    grant = study.proposal(logs, "synthetic") | {"approved": True}
    calls = []

    def paired(rows):
        assert {r["case:concept:name"] for r in rows} == {"pilot"}
        assert not any("org:resource" in r for r in rows)
        assert not any(r["concept:name"] == "UNRELATED-PRIVATE" for r in rows)
        calls.append(len(rows))
        return compare(rows)

    home = tmp_path / "paired"
    study.prepare(home, grant, logs, "synthetic", paired)
    assert len(calls) == 16
    design = study._design(home)
    assert all(t["kg"] and t["sql"] for t in design["tasks"].values())
    assert study._packet(design, "P004")["limit"] is None
    assert "source_hint" not in study._json(study._packet(design, "P004"))
    with pytest.raises(ValueError):
        study._packet(design, "P922")


def test_blind_adjudication_and_alternative_paths(tmp_path):
    home = stage(tmp_path)
    submit(home, home / "readers/P004.html", all_paths=True)
    with pytest.raises(ValueError):
        study.adjudicate(home)
    submit(home, home / "readers/P005.html", all_paths=True, dispute=True)
    assert study.adjudicate(home)["disputes"] == 2
    court = home / "adjudication/P006.html"
    assert all(
        t["rule"] == "R16" and "highlights" not in t for t in form(court)["tasks"]
    )
    with pytest.raises(ValueError):
        study.seal(home)
    submit(home, court, all_paths=True)
    result = study.seal(home)
    digest = result["gold_sha256"]
    assert (
        digest
        == hashlib.sha256((home / "sealed/private/gold.json").read_bytes()).hexdigest()
    )
    for person in study.DEFAULT_TESTERS:
        page = home / f"sealed/forms/{person}.html"
        assert "solutions" not in study._json(form(page))
        submit(home, page, timeout=person == "P001")
    with pytest.raises(ValueError, match="digest"):
        study.score(home, "wrong")
    scores = study.score(home, digest)
    assert set(scores["arms"]) == {"kg", "sql"} and scores["pilot_only"]
    assert sum(x["timeout"] for x in scores["arms"].values()) == 1
    assert sum(x["exact"] for x in scores["arms"].values()) == 47
    assert all(
        x["responses"] == 24 and x["exact_per_hour"] > 0
        for x in scores["arms"].values()
    )
    with pytest.raises(FileExistsError):
        study.score(home, digest)


def test_reject_wrong_offer(tmp_path):
    home = stage(tmp_path)
    submit(home, home / "readers/P004.html", fake_offer=True)
    with pytest.raises(ValueError, match="offer"):
        study.adjudicate(home)


def test_identical_readings_no_judge_and_digest_protection(tmp_path):
    home = stage(tmp_path)
    for p in study.DEFAULT_READERS:
        submit(home, home / f"readers/{p}.html")
    assert study.adjudicate(home)["disputes"] == 0
    assert not (home / "adjudication/P006.html").exists()
    target = home / "inbox/P004.json"
    data = study._read(target)
    data["answers"][0]["ms"] += 8
    target.write_text(study._json(data), encoding="utf8")
    with pytest.raises(ValueError, match="readings changed"):
        study.seal(home)


def test_valid_parts_cannot_be_mixed():
    a = {"rows": [1], "action": "offers", "offers": ["O1"]}
    b = {"rows": [3], "action": "dispatch", "offers": ["O2"]}
    answer = {
        "solutions": [a | {"action": "dispatch"}],
        "state": "UNKNOWN",
        "hidden": False,
        "ms": 1400,
    }
    item = study._compare(answer, {"state": "UNKNOWN", "solutions": [a, b]})
    assert item["action_match"] and item["offers_match"] and not item["exact"]


@pytest.mark.skipif(not shutil.which("node"), reason="Node.js is optional")
def test_ui_is_offline_and_compiles():
    ui = study.UI.read_text(encoding="utf8")
    assert "default-src 'none'" in ui
    assert "fetch(" not in ui and "XMLHttpRequest" not in ui
    src = ui.split("<script>")[1].split("</script>")[0]
    subprocess.run(["node", "--check"], input=src.encode(), check=True)
