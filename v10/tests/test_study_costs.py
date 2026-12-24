"""Budgets and omitted evidence must not turn guesses into facts."""

import json
from argparse import Namespace

import pytest

from lawkg.tests.test_join import drafted
from v10 import __main__ as cli
from v10 import study
from v10.tests.test_find import Model
from v90.base import llm

UNIT = "Art5(1)"
E1, E2 = [f"{UNIT}.N1.E{i}" for i in (1, 2)]


def test_missing_proofs_do_not_count_as_full_support():
    clauses = drafted()
    d = clauses[UNIT]
    d["claims"] = {E1: None, E2: None}
    rule = study.compiled(clauses)[UNIT][0]
    evidence = study._evidence(d, rule)
    assert evidence["document"] and evidence["always"]
    assert set(evidence["disputed"]) == set(rule.activities)
    assert not study.ask_readings(d, rule)


def test_a_trigger_without_support_is_not_ignored():
    clauses = drafted()
    d = clauses[UNIT]
    rule = study.compiled(clauses)[UNIT][0]
    d["claims"] = {
        E1: {
            "links": [{"activity": a, "support": "direct"} for a in rule.needed[0]],
            "claims": ["đã gửi"],
            "unseen": [],
        },
        E2: None,
    }
    assert set(study._evidence(d, rule)["disputed"]) == set(rule.trigger)
    assert not study.ask_readings(d, rule)


def test_no_reading_call_if_there_is_no_symbolic_alternative(monkeypatch):
    rule = study.compiled(drafted())[UNIT][0]
    monkeypatch.setattr(study.assume, "variants", lambda _: [])
    assert study.assume.propose(Model(), "the creditor shall inform", rule) == []


def test_no_proof_call_when_even_the_trigger_is_unmapped(monkeypatch):
    clause = drafted()[UNIT]
    clause["links"][E2] = {"options": [], "missing": "Hợp đồng"}
    monkeypatch.setattr(study.extract, "draft", lambda *_: clause)
    out = study.draft(Model(), [UNIT])[UNIT]
    assert not out["claims"] and not study.compiled({UNIT: out})[UNIT]


def test_offline_replay_never_sends_on_cache_miss(tmp_path, monkeypatch):
    cache = tmp_path / "saved"
    cache.mkdir()
    monkeypatch.setattr(llm, "_http", lambda *_: pytest.fail("network"))
    client = cli._client(Namespace(replay_cache=cache))
    with pytest.raises(llm.ServiceError, match="limit"):
        client.ask({})
    assert not client.used and not list(cache.iterdir())
    with pytest.raises(SystemExit, match="cache|bộ nhớ|phát lại"):
        cli.main(["study", "--replay-cache", str(cache), "--clause", UNIT])
    with pytest.raises(SystemExit):
        cli.main(
            [
                "study",
                "--replay-cache",
                str(cache),
                "--confirm-external",
                "--clause",
                UNIT,
            ]
        )
    assert not list(cache.iterdir())
    for broken in ("{", "null", "{}"):
        (cache / f"{llm.digest({})}.json").write_text(broken, encoding="utf8")
        with pytest.raises(llm.ServiceError, match="đã lưu"):
            client.ask({})
    assert not client.used


def test_replay_protects_existing_results(tmp_path):
    (tmp_path / "law.json").write_text(
        json.dumps({"document": {"sha256": "old"}, "nodes": [], "edges": []}),
        encoding="utf8",
    )
    previous = tmp_path / "review.json"
    previous.write_text("signed", encoding="utf8")
    with pytest.raises(SystemExit, match="bảo toàn"):
        cli.main(
            [
                "study",
                "--replay-cache",
                str(tmp_path),
                "--law",
                str(tmp_path),
                "--clause",
                UNIT,
            ]
        )
    assert previous.read_text(encoding="utf8") == "signed"


def test_all_clauses_before_optional_readings_and_no_duplicate_spending(tmp_path, monkeypatch):
    calls = []
    fake = Model()
    fake.used = 0
    monkeypatch.setattr(cli, "_client", lambda _: fake)
    monkeypatch.setattr(cli, "DRAFT", tmp_path / "draft.json")
    monkeypatch.setattr(cli, "law", lambda _args: 0)

    def draft_one(client, names):
        calls.append(names[0])
        return {names[0]: drafted()[UNIT] if names[0] == UNIT else {"norms": {}, "links": {}}}

    monkeypatch.setattr(study, "draft", draft_one)
    monkeypatch.setattr(study.assume, "propose", lambda *_: calls.append("reading") or [])
    args = ["study", "--clause", UNIT, "--clause", UNIT, "--clause", "Art8(1)"]
    assert cli.main(args) == 0
    assert calls == [UNIT, "Art8(1)", "reading"]
    calls.clear()
    assert cli.main(args + ["--symbolic-readings"]) == 0
    assert calls == [UNIT, "Art8(1)"]
    assert json.loads(cli.DRAFT.read_text(encoding="utf8"))["open"] == {}
