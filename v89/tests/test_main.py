"""The command line, the external cohort and the live measurement. No network, no dev data."""

import json

import pandas as pd
import pytest

from v85.api import ServiceError

from .. import __main__ as cli
from .. import ask, explain, external, facts, live, llm, output, protocol, rights, service
from .conftest import flat_gate, raw


@pytest.fixture
def desk_files(monkeypatch, tmp_path, small):
    monkeypatch.setattr(facts, "dev", lambda: small)
    monkeypatch.setattr(cli, "_release", lambda: flat_gate(0.3))
    monkeypatch.setattr(output, "RESULTS", tmp_path)
    names = {"DESK": ".", "POLICY": "policy.json", "APPROVED": "approved", "LEDGER": "access.jsonl"}
    for name, file in names.items():
        monkeypatch.setattr(cli, name, tmp_path / file)
    return tmp_path


def question(person="User_3", case="Application_1", text="R07 đạt không?"):
    return ["ask", "--person", person, "--case", case, "--question", text]


def test_nobody_sees_anything_before_the_administrator_approves(desk_files, capsys):
    assert cli.main(["policy"]) == 0
    with pytest.raises(SystemExit):
        cli.main(["policy"])  # never overwrites the administrator's file
    capsys.readouterr()
    cli.main(question())
    assert capsys.readouterr().out.strip() == service.REFUSED
    assert cli.main(["approve"]) == 0 and "User_" not in capsys.readouterr().out
    cli.main(question())
    assert capsys.readouterr().out.startswith("R07")
    cli.main(question(case="Application_999"))
    assert capsys.readouterr().out.strip() == service.REFUSED
    assert cli.main(["audit"]) == 0


def test_an_edit_after_approval_cancels_it(desk_files, capsys):
    cli.main(["policy"])
    cli.main(["approve"])
    data = json.loads(cli.POLICY.read_text(encoding="utf-8"))
    data["roles"]["VT1"].append("O_Accepted")
    cli.POLICY.write_text(json.dumps(data), encoding="utf-8")
    capsys.readouterr()
    cli.main(question("User_2"))
    assert capsys.readouterr().out.strip() == service.REFUSED


def test_a_tampered_access_log_fails_the_audit(desk_files, capsys):
    cli.main(["policy"])
    cli.main(["approve"])
    cli.main(question())
    lines = cli.LEDGER.read_text(encoding="utf-8").splitlines()
    cli.LEDGER.write_text("\n".join(lines[:1] + lines[2:]) + "\n", encoding="utf-8")
    assert cli.main(["audit"]) == 1


def test_a_damaged_access_log_stops_answers_and_the_audit(desk_files):
    cli.main(["policy"])
    cli.main(["approve"])
    cli.main(question())
    text = cli.LEDGER.read_text(encoding="utf-8")
    cli.LEDGER.write_text(text.replace('"case"', '"case" ', 1), encoding="utf-8")
    for command in (["audit"], question()):
        with pytest.raises(SystemExit, match="line 1"):
            cli.main(command)


def test_the_audit_names_the_newest_hash_to_keep_elsewhere(desk_files, capsys):
    cli.main(["policy"])
    cli.main(["approve"])
    cli.main(question())
    capsys.readouterr()
    cli.main(["audit"])
    assert json.loads(capsys.readouterr().out)["newest_hash"] == service.Ledger(cli.LEDGER).last["hash"]


def test_a_later_policy_does_not_disturb_the_audit_of_earlier_answers(desk_files):
    cli.main(["policy"])
    cli.main(["approve"])
    cli.main(question())
    data = json.loads(cli.POLICY.read_text(encoding="utf-8"))
    cli.POLICY.write_text(json.dumps({**data, "revoked": ["User_3"]}), encoding="utf-8")
    cli.main(["approve"])
    cli.main(question())
    assert cli.main(["audit"]) == 0


def test_runs_that_need_an_owner_stop_early(desk_files, monkeypatch):
    with pytest.raises(SystemExit):
        cli.main(["live"])
    with pytest.raises(SystemExit):
        cli.main(["external"])
    (desk_files / "external").mkdir()
    (desk_files / "external" / "metrics.json").write_text("{}", encoding="utf-8")
    monkeypatch.setattr(external, "load", lambda *a: pytest.fail("must not load"))
    with pytest.raises(SystemExit):
        cli.main(["external", "--events", "x.parquet"])


@pytest.mark.parametrize("extra", [["--out", "elsewhere"], ["--cases", "50"], ["--error-cases", "9"]])
def test_the_external_run_has_no_knobs(desk_files, monkeypatch, extra):
    """Its sizes and its folder are part of what was fixed before the run."""
    monkeypatch.setattr(external, "load", lambda *a: pytest.fail("must not load"))
    with pytest.raises(SystemExit) as stopped:
        cli.main(["external", "--events", "x.parquet", *extra])
    assert stopped.value.code == 2
    assert (protocol.POLICY_CASES, protocol.CASES, protocol.ERROR_CASES) == (1500, 1000, 300)


def test_the_dev_model_is_refused_when_its_files_are_missing(monkeypatch, tmp_path):
    monkeypatch.setattr(output, "RESULTS", tmp_path)
    with pytest.raises(SystemExit, match="no manifest"):
        cli._release()


@pytest.fixture
def cohort(monkeypatch, small):
    logs = {c: raw(c) for c in (f"Application_{i}" for i in range(100, 130))}
    frame = pd.DataFrame([{k: v for k, v in r.items() if k != "_position"} for x in logs.values() for r in x])
    audit = {"reserved_verified": True, "reserved_excluded": 512}
    monkeypatch.setattr(external, "select", lambda path, public, split, limit: (frame, dict(audit)))
    monkeypatch.setattr(facts, "dev", lambda: small)
    monkeypatch.setattr(rights, "propose", lambda logs: seen.append(set(logs)) or small.policy)
    seen = []
    return seen


def test_roles_come_from_other_cases_than_the_measured_ones(cohort):
    world, audit = external.load("x", "y", policy_cases=20, cases=10, error_cases=4)
    assert len(world.clean) == 10 and len(world.logs) == 4 and len(cohort[0]) == 20
    assert not cohort[0] & world.clean.keys() and audit["policy_cases"] == 20
    assert set(facts.visible(world.logs)) <= world.clean.keys()
    assert {len(m) for m in world.models.values()} == {1}


@pytest.mark.parametrize("sizes", [(0, 10, 4), (20, 10, 11), (20, 9, 4), (20, 10, 0)])
def test_wrong_cohort_sizes_are_refused(cohort, sizes):
    with pytest.raises(ValueError):
        external.load("x", "y", *sizes)


def client(tmp_path, send):
    return llm.Client(tmp_path / "cache", True, 200, send)


def reply(content):
    return {"content": content, "input": 10, "output": 5, "ms": 100}


def test_reading_scores_each_arm_against_the_labels(tmp_path):
    label = {ask.redact(q["question"]): q for q in json.loads(live.QUESTIONS.read_text(encoding="utf-8"))}

    def send(body):
        item = label[body["messages"][1]["content"]]
        return reply({"rule": item["rule"] or "none", "intent": item["intent"]})

    got = live.reading(client(tmp_path, send))
    assert got["model"] == {"questions": 70, live.RIGHT: 70}
    assert got["both"][live.RIGHT] == got["offline"][live.RIGHT] + got["offline"][live.ASKS]
    assert set(live.reading()) == {"offline"}


def test_a_service_error_stops_the_measurement(tmp_path):
    def send(body):
        raise ServiceError("Provider returned HTTP 429.")

    with pytest.raises(ServiceError):
        live.reading(client(tmp_path, send))


def test_wording_counts_what_the_checker_lets_through(tmp_path, small):
    desk = service.Desk(small.policy, facts.mined(small.clean), flat_gate(0.3))
    sent = []

    def send(body):
        sent.append(body)
        told = json.loads(body["messages"][1]["content"])
        text = [{"facts": [k], "text": v} for k, v in told.items()]
        if len(sent) % 2:
            text[0]["text"] = text[0]["text"].rstrip(".") + " chắc chắn."
        return reply({"sentences": text})

    counts, samples = live.wording(client(tmp_path, send), small, desk, 12)
    assert counts["texts"] == 12 and counts["accepted"] == sum(not s["refused"] for s in samples)
    assert 0 < counts["accepted"] < 12 and counts["facts words"] == counts["model words"]
    text = live.report({"reading": live.reading(), "wording": counts})
    assert f"{counts['accepted']}/12" in text and "None" not in text
    assert set(explain.SHOWN) == {s["intent"] for s in samples}
