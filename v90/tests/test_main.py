"""The command line and the external cohort. No network, no dev data."""

import json

import pytest

from v5.graph import DAY
from v89 import external as external89
from v89 import facts as facts89
from v89 import service as service89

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
    for mode in (["live"], ["external"], ["external", "--events", "x", "--out", "y"]):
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
