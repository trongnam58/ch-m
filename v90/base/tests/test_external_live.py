"""The external cohort and the live measurement. No network, no dev data."""

import json

import pandas as pd
import pytest

from v90.base.llm import ServiceError

from .. import ask, explain, external, facts, live, llm, rights, service
from .conftest import flat_gate, raw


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
