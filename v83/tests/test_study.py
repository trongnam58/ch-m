"""BPIC83 tests use fictional records, readers and responses in temporary homes."""

import json
import shutil
import subprocess
from collections import Counter

import pytest

from v82.samples import fixture, row
from v82.tests.test_study import demo_logs, form
from v83 import matched
from v83 import study as s

PIN = "synthetic-pin"


def _plan(logs):
    return s.proposal(logs, "demo", pin=PIN)


def _stage(home):
    logs = demo_logs()
    grant = _plan(logs) | {"approved": True}
    return s.prepare(home, grant, logs, "demo", matched.compare, pin=PIN)


def _submit(home, stage, person, *, dispute=False, timeout=False):
    p = form(home / stage / (person + ".html"))
    fields = {k: p[k] for k in ("person", "study", "token")}
    answers = []
    for i, task in enumerate(p["tasks"]):
        answer = {
            "task": task["task"],
            "state": "UNKNOWN",
            "hidden": False,
            "solutions": [{"rows": [1], "offers": [], "action": "offers"}],
            "ms": 500 + int(person[1:]),
        }
        if dispute and not i:
            answer["state"] = "SATISFIED"
        if timeout:
            answer.update(state="TIMEOUT", ms=p["limit"], solutions=[])
        answers.append(answer)
    target = home / "inbox" / (person + ".json")
    s._write(target, fields | {"answers": answers, "consent": True})
    return target


def _seal(home):
    _stage(home)
    for p in s.DEFAULT_READERS:
        _submit(home, "readers", p)
    assert s.adjudicate(home)["disputes"] == 0
    return s.seal(home)["gold_sha256"]


@pytest.mark.parametrize(
    ("rule", "activity"),
    [
        ("R12", "A_Validating"),
        ("R15", "A_Cancelled"),
        ("R17", "A_Pending"),
        ("R21", s.CREATE),
    ],
)
def test_empty_and_dangling_are_distinct_and_hidden_ids_never_escape(rule, activity):
    source = fixture()
    raw = next(r for r in source if r["concept:name"] == activity)
    raw["OfferID"] = float("nan")
    empty = s._project(source, rule)
    raw["OfferID"] = "private_id"
    suspect = s._project(source, rule)
    assert empty != suspect
    assert "private_id" not in s._json(suspect)
    assert any(
        e["reference"] == "X1" and e["link"] in {"conflicting", "orphan"}
        for e in suspect["events"]
    )
    assert s._aids(suspect, matched.compare)


def test_minimized_projection_matches_the_aids_with_unknown_time():
    source = fixture()
    term = next(r for r in source if r["concept:name"] == "O_Cancelled")
    term["time:timestamp"] = None
    task = s._project(source, "R17")
    assert task["events"][-1]["seconds"] is None

    def compare(rows):
        assert rows[-1]["time:timestamp"] is None
        assert rows[-1]["OfferID"] == "O1"
        out = matched.compare(rows)
        assert out["kg"]["R17"]["state"] == "UNKNOWN"
        return out

    assert len(task["events"]) in s._aids(task, compare)


def test_synthetic_exercises_cover_missing_and_conflicting_evidence():
    labels = []
    for _, code, rows in s._challenges():

        def backend(data, code=code):
            out = matched.compare(data)
            assert out["kg"][code] == out["sql"][code]
            labels.append(out["kg"][code]["state"])
            return out

        s._aids(s._project(rows, code), backend)
    assert Counter(labels) == {"UNKNOWN": 2, "CONFLICT": 2}


def test_projection_refuses_ambiguous_identifiers_and_undisclosed_highlights():
    with pytest.raises(ValueError, match="duplicate"):
        s._project([row("a", s.CREATE, 0), row("a", s.CREATE, 1)], "R21")
    with pytest.raises(ValueError, match="outside approved"):
        s._aids(
            s._project(fixture(), "R17"),
            lambda _: {"kg": {"R17": {"evidence": ["hidden"]}}},
        )


def test_grant_must_match_projection_aliases_and_pin(tmp_path):
    logs = demo_logs()
    grant = _plan(logs)
    assert not grant["approved"]
    assert Counter(t["stratum"] for t in grant["tasks"]) == {"dev": 16, "synthetic": 4}
    with pytest.raises(ValueError, match="approval"):
        s.prepare(tmp_path / "x", grant, logs, "demo", matched.compare, pin=PIN)
    grant["approved"] = True
    with pytest.raises(ValueError, match="approval"):
        s.prepare(tmp_path / "x", grant, logs, "demo", matched.compare, pin="other")
    for rows in logs.values():
        for r in rows:
            r["MonthlyCost"] += 1
    with pytest.raises(ValueError, match="approval"):
        s.prepare(tmp_path / "x", grant, logs, "demo", matched.compare, pin=PIN)
    with pytest.raises(ValueError):
        s.proposal(logs, "demo", testers=["P001", "P002", "P004"], pin=PIN)
    assert not (tmp_path / "x").exists()


def test_blind_readers_judge_and_same_views_with_vs_without_aids(tmp_path):
    home = tmp_path / "study"
    assert _stage(home)["tasks"] == 20
    design = s._design(home)
    assert "SENSITIVE" not in s._json(design)
    assert "private" not in s._json(design)
    for p in s.DEFAULT_READERS:
        packet = form(home / "readers" / (p + ".html"))
        assert all(
            "highlights" not in t and "source_hint" not in t for t in packet["tasks"]
        )
        _submit(home, "readers", p, dispute=p == "P004")
    assert s.adjudicate(home)["disputes"] == 1
    judge = form(home / "adjudication/P006.html")
    assert len(judge["tasks"]) == 1
    assert "highlights" not in judge["tasks"][0]
    with pytest.raises(ValueError):
        s.seal(home)
    _submit(home, "adjudication", "P006")
    s.seal(home)
    counts = Counter()
    for p in s.DEFAULT_TESTERS:
        packet = form(home / "sealed/forms" / (p + ".html"))
        assert len({t["task"] for t in packet["tasks"]}) == 20
        for t, (k, a) in zip(packet["tasks"], design["schedule"][p], strict=True):
            assert t.pop("task") == k
            if a == "assisted":
                assert t.pop("highlights")
                assert "source_hint" not in t
            assert t == design["tasks"][k]["view"]
            counts[k, a] += 1
    assert all(counts[key, a] in (1, 2) for key in design["tasks"] for a in s.ARMS)


@pytest.mark.parametrize("n", [3, 4, 6])
def test_each_person_balanced_by_rule_and_no_repeat(tmp_path, n):
    home = tmp_path / "study"
    _stage(home)
    tasks = s._design(home)["tasks"]
    plan = s._allocate(tasks, [f"P{i:03}" for i in range(10, 10 + n)])
    counts = Counter()
    for seq in plan.values():
        assert set(tasks) == {k for k, _ in seq}
        assert len(seq) == len(tasks)
        tags = Counter(
            (tasks[k]["stratum"], tasks[k]["view"]["rule"], a) for k, a in seq
        )
        assert set(tags.values()) == {1}
        counts.update((k, arm) for k, arm in seq)
    assert len(counts) == 2 * len(tasks)
    assert max(counts.values()) - min(counts.values()) <= n % 2


def test_independent_all_timeouts_are_scored_and_kept_separate(tmp_path):
    home = tmp_path / "study"
    digest = _seal(home)
    for p in s.DEFAULT_TESTERS:
        _submit(home, "sealed/forms", p, timeout=True)
    with pytest.raises(ValueError, match="digest"):
        s.score(home, "wrong")
    report = s.score(home, digest)
    assert report["all_timeout_testers"] == 3
    assert report["pilot_only"]
    for group, n in (("dev", 16), ("synthetic", 4)):
        stats = report["strata"][group]
        for arm in s.ARMS:
            raw = stats[arm]["raw"]
            assert raw["responses"] == raw["timeout"] == 3 * n // 2
            assert raw["exact"] == 0 and raw["median_ms"] == 120000
            assert stats[arm]["equal_person"]["units"] == 3
            assert stats[arm]["equal_task"]["units"] == n


def test_task_standardization_avoids_spurious_speedup_on_unequal_arm_counts():
    records = []
    for j in range(3):
        for i, seconds in enumerate((1, 9)):
            arm = s.ARMS[(i + j) % 2]
            vals = {
                "exact": True,
                "ms": seconds * 1000,
                "not_satisfied": False,
                "false_satisfaction": False,
                "closure_disallowed": False,
                "false_closure": False,
            }
            records.append((j, i, arm, vals))
    out = s._summarize(records)
    assert (
        out["log"]["raw"]["exact_per_hour"] != out["assisted"]["raw"]["exact_per_hour"]
    )
    assert out["delta_equal_task"]["exact_per_hour"] == 0
    assert out["log"]["equal_task"]["ms"] == 5000
    assert out["log"]["raw"]["false_satisfaction_rate"] is None


@pytest.mark.parametrize(
    "bad", ["consent", "timing", "token", "copy", "hidden", "page"]
)
def test_reject_malformed_or_replayed_submission(tmp_path, bad):
    home = tmp_path / "study"
    digest = _seal(home)
    for p in s.DEFAULT_TESTERS:
        _submit(home, "sealed/forms", p)
    path = home / "inbox/P001.json"
    data = s._read(path)
    if bad == "copy":
        data = s._read(home / "inbox/P002.json")
    elif bad == "consent":
        data["consent"] = False
    elif bad == "timing":
        data["answers"][0]["ms"] = 120000
    elif bad == "hidden":
        data["answers"][0]["hidden"] = 1
    elif bad == "page":
        (home / "sealed/forms/P001.html").write_bytes(b"modified")
    else:
        data["token"] = "other"
    path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(ValueError):
        s.score(home, digest)
    assert not (home / "report").exists()


def test_ui_is_offline_and_script_parses():
    ui = s.UI.read_text(encoding="utf-8")
    assert "default-src 'none'" in ui and "fetch(" not in ui
    assert "document.hidden" in ui and "linkText(event)" in ui
    if node := shutil.which("node"):
        subprocess.run(
            [node, "--check"],
            input=ui.split("<script>")[1].split("</script>")[0],
            text=True,
            encoding="utf-8",
            check=True,
        )


def test_joint_correctness_wrong_closure_and_timed_receipts(tmp_path):
    home = tmp_path / "study"
    digest = _seal(home)
    for p in s.DEFAULT_TESTERS:
        path = _submit(home, "sealed/forms", p)
        if p == "P001":
            payload = s._read(path)
            payload["answers"][0]["solutions"][0]["action"] = "close"
            payload["answers"][0]["state"] = "SATISFIED"
            path.write_text(s._json(payload), encoding="utf-8")
    report = s.score(home, digest)
    scores = report["strata"]["dev"]
    assert scores["log"]["raw"]["false_closure_rate"] == 1 / 24
    assert scores["log"]["raw"]["false_satisfaction_rate"] == 1 / 24
    assert scores["log"]["raw"]["exact"] == 23
    assert scores["assisted"]["raw"]["exact"] == 24
    assert scores["delta_equal_task"]["exact"] > 0
    assert "P001" not in s._json(report)
    with pytest.raises(FileExistsError):
        s.score(home, digest)


def test_reject_modified_display_before_collecting_responses(tmp_path):
    home = tmp_path / "study"
    _stage(home)
    design = s._design(home)
    next(iter(design["tasks"].values()))["view"]["question"] = "new text"
    (home / "private/design.json").write_text(s._json(design), encoding="utf-8")
    with pytest.raises(ValueError, match="design"):
        s._design(home)


def test_cli_uses_verified_sources_and_dev_only(tmp_path, monkeypatch):
    from types import SimpleNamespace

    import v83
    from v52 import release as source

    pin = tmp_path / "pin.txt"
    pin.write_text(PIN, encoding="utf-8")
    checked = []
    reads = []

    def load(split, confirmed):
        reads.append((split, confirmed))
        return demo_logs(), {"source": "demo"}

    monkeypatch.setattr(source, "load", load)
    monkeypatch.setattr(
        v83, "release", SimpleNamespace(PIN=pin, verify=checked.append), raising=False
    )
    plan = tmp_path / "plan.json"
    s.main(["plan", "--out", str(plan)])
    grant = s._read(plan)
    assert grant["approved"] is False and grant["pin"] == PIN
    grant["approved"] = True
    plan.write_text(s._json(grant), encoding="utf-8")
    home = tmp_path / "study"
    s.main(["prepare", "--grant", str(plan), "--root", str(home)])
    pin.write_text("new", encoding="utf-8")
    with pytest.raises(ValueError, match="another source"):
        s.main(["adjudicate", "--root", str(home)])
    assert reads == [("dev", False)] * 2
    assert checked == [PIN, PIN, "new"]
