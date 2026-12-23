"""The command line and the external cohort. No network, no dev data."""

import json

import pytest

from v90.base import external as external89
from v90.base import facts as facts89
from v90.base import service as service89
from v90.core.graph import DAY

from .. import __main__ as cli
from .. import breach, external, facts, output, protocol
from .conftest import flat_gate


@pytest.fixture
def desk_files(monkeypatch, tmp_path, small, world):
    monkeypatch.setattr(facts89, "dev", lambda: small)
    monkeypatch.setattr(facts, "dev", lambda: world)
    monkeypatch.setattr(cli, "_release", lambda: flat_gate(2.0))
    monkeypatch.setattr(output, "RESULTS", tmp_path)
    names = {"POLICY": "policy.json", "APPROVED": "approved", "LEDGER": "access.jsonl", "DESK": "."}
    names |= {"GRANTS": "grants.json", "GRANTED": "granted", "FIXED": "fixed.json"}
    for name, file in names.items():
        monkeypatch.setattr(cli, name, tmp_path / file)
    return tmp_path


def question(person="User_3", case="Application_1", text="R07 đạt không?"):
    return ["ask", "--person", person, "--case", case, "--question", text]


def allow(code):
    data = json.loads(cli.GRANTS.read_text(encoding="utf-8"))
    data["rules"] = {role: [code] for role in data["rules"]}
    cli.GRANTS.write_text(json.dumps(data), encoding="utf-8")


def test_two_approvals_stand_between_a_person_and_the_checker(desk_files, capsys, monkeypatch):
    cli.main(["policy"])
    cli.main(question())
    assert capsys.readouterr().out.strip().endswith(service89.REFUSED)
    cli.main(["approve"])
    cli.main(["grants"])
    allow("R07")
    capsys.readouterr()
    cli.main(question())
    assert "Bộ kiểm" not in capsys.readouterr().out  # written, not approved
    cli.main(["approve_grants"])
    capsys.readouterr()
    cli.main(question())
    assert "Bộ kiểm không có câu trả lời cho R07" in capsys.readouterr().out
    assert cli.main(["audit"]) == 0
    monkeypatch.setattr(breach, "now", lambda: DAY)
    assert cli.main(["audit"]) == 0


def test_the_policy_is_kept_and_unknown_cases_are_refused(desk_files, capsys):
    cli.main(["policy"])
    with pytest.raises(SystemExit):
        cli.main(["policy"])  # never overwrites the administrator's file
    capsys.readouterr()
    assert cli.main(["approve"]) == 0 and "User_" not in capsys.readouterr().out
    cli.main(question(case="Application_999"))
    assert capsys.readouterr().out.strip().endswith(service89.REFUSED)


def test_an_edit_after_approval_cancels_it(desk_files, capsys):
    cli.main(["policy"])
    cli.main(["approve"])
    data = json.loads(cli.POLICY.read_text(encoding="utf-8"))
    data["roles"]["VT1"].append("O_Accepted")
    cli.POLICY.write_text(json.dumps(data), encoding="utf-8")
    capsys.readouterr()
    cli.main(question("User_2"))
    assert capsys.readouterr().out.strip().endswith(service89.REFUSED)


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
    assert json.loads(capsys.readouterr().out)["newest_hash"] == service89.Ledger(cli.LEDGER).last["hash"]


def test_a_later_policy_does_not_disturb_the_audit_of_earlier_answers(desk_files):
    cli.main(["policy"])
    cli.main(["approve"])
    cli.main(question())
    data = json.loads(cli.POLICY.read_text(encoding="utf-8"))
    cli.POLICY.write_text(json.dumps({**data, "revoked": ["User_3"]}), encoding="utf-8")
    cli.main(["approve"])
    cli.main(question())
    assert cli.main(["audit"]) == 0


def test_grants_of_another_policy_are_refused(desk_files):
    cli.main(["policy"])
    cli.main(["approve"])
    cli.main(["grants"])
    with pytest.raises(SystemExit):
        cli.main(["grants"])  # never overwrites the administrator's file
    data = json.loads(cli.POLICY.read_text(encoding="utf-8"))
    cli.POLICY.write_text(json.dumps({**data, "revoked": ["User_2"]}), encoding="utf-8")
    cli.main(["approve"])
    with pytest.raises(SystemExit):
        cli.main(["approve_grants"])


def test_runs_that_need_an_owner_stop_early(desk_files, monkeypatch):
    fixed = (["--out", "y"], ["--cases", "50"], ["--error-cases", "9"])  # sizes and folder were fixed before the run
    for mode in (["live"], ["external"], *(["external", "--events", "x", *f] for f in fixed)):
        with pytest.raises(SystemExit):
            cli.main(mode)
    (desk_files / "external").mkdir()
    (desk_files / "external" / "metrics.json").write_text("{}", encoding="utf-8")
    monkeypatch.setattr(external, "load", lambda *a: pytest.fail("must not load"))
    with pytest.raises(SystemExit):
        cli.main(["external", "--events", "x.parquet"])
    assert (protocol.POLICY_CASES, protocol.CASES, protocol.ERROR_CASES) == (125, 1000, 300)


def test_the_external_cohort_uses_dev_dependencies(monkeypatch, small, known):
    asked = []
    monkeypatch.setattr(
        external89, "load", lambda *a: asked.append(a) or (small, {"reserved_verified": True})
    )
    monkeypatch.setattr(facts89, "dev", lambda: small)
    world, audit = external.load("events", "public")
    assert asked == [("events", "public", 125, 1000, 300)] and audit["reserved_verified"]
    assert {len(k) for k in world.known.values()} == {1}


def test_the_dev_model_is_refused_when_its_files_are_missing(monkeypatch, tmp_path):
    monkeypatch.setattr(output, "RESULTS", tmp_path)
    with pytest.raises(SystemExit, match="no manifest"):
        cli._release()
