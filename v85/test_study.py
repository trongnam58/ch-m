"""Synthetic regression tests. No API traffic or non-development selectors."""

import json
from dataclasses import replace
from types import SimpleNamespace

import pytest

from v5.graph import key
from v60.policy import Grant
from v82.samples import fixture
from v83 import integration
from v84.service import Audience

from . import api, controls, metrics, patterns, review
from .__main__ import run


@pytest.fixture(autouse=True)
def no_credentials(monkeypatch):
    def blocked():
        raise AssertionError("Unexpected credential access")

    monkeypatch.setattr(api, "api_key", blocked)


@pytest.mark.parametrize(
    "argv",
    [
        ["heldout"],
        ["dev", "--confirm-api"],
        ["prepare"],
        ["prepare", "--confirm-api"],
        ["prepare", "--max-calls", "1"],
        ["check", "--grant", "unknown"],
        ["review"],
        ["offline", "--max-calls", "2"],
        ["prepare", "--confirm-api", "--max-calls", "999"],
    ],
)
def test_invalid_modes(argv):
    with pytest.raises(SystemExit):
        run(argv)


def test_lifecycle_is_local_to_call():
    rows = [
        {"concept:name": a, "lifecycle:transition": l}
        for a, l in (
            ("W_Call after offers", "start"),
            ("A_Validating", "start"),
            ("W_Call after offers", "COMPLETE"),
            ("W_Call after offers", "ate_abort"),
        )
    ]
    assert controls.normalized(rows) == rows[1:3]
    assert len(rows) == 4


def proposal(**kw):
    return {
        "source": "coverage",
        "link": "none",
        "status": "UNKNOWN",
        "priority": "normal",
    } | kw


def test_public_finite_catalog_only():
    grid = patterns.patterns()
    assert len(grid) == len(set(grid)) == 30
    for pair in grid:
        body = patterns.body(api.MODEL, *pair)
        assert body["response_format"]["json_schema"]["strict"] is True
        assert all(
            word not in json.dumps(body)
            for word in (
                "EventID",
                "org:resource",
                "time:timestamp",
                "Bearer",
                "case_key",
            )
        )
    with pytest.raises(ValueError):
        patterns.body(api.MODEL, "R12", "paste private input")
    assert "Art7" in str(patterns.public_query("R12", "no_prior_call")["links"])


@pytest.mark.parametrize(
    "bad",
    [
        proposal(priority="private"),
        proposal(extra="raw"),
        proposal(status="approved"),
        proposal(link=[]),
        proposal(source="other"),
        None,
        ["coverage"],
    ],
)
def test_untrusted_model_data(bad):
    with pytest.raises(ValueError):
        patterns.checked(bad)


def test_api_redacts_error():
    class Client:
        def post(self, *a, **kw):
            raise RuntimeError("do not log this")

    with pytest.raises(api.ServiceError) as err:
        api.request(Client(), *patterns.patterns()[0])
    assert "do not log" not in str(err.value)


def test_http_error_and_model_drift():
    class Client:
        def post(self, *a, **kw):
            return SimpleNamespace(status_code=429)

    with pytest.raises(api.ServiceError, match="429"):
        api.request(Client(), *patterns.patterns()[0])

    class Bad:
        def post(self, *a, **kw):
            return SimpleNamespace(
                status_code=200,
                json=lambda: {"choices": [{"finish_reason": "stop"}], "model": "other"},
            )

    with pytest.raises(api.ServiceError, match="Invalid"):
        api.request(Bad(), *patterns.patterns()[0])


def test_cache_replay_and_tamper(tmp_path, monkeypatch):
    class Client:
        def post(self, url, json):
            assert url == api.ENDPOINT
            return SimpleNamespace(
                status_code=200,
                json=lambda: {
                    "model": api.MODEL,
                    "choices": [
                        {
                            "finish_reason": "stop",
                            "message": {
                                "content": __import__("json").dumps(proposal())
                            },
                        }
                    ],
                    "usage": {"prompt_tokens": 43, "completion_tokens": 12},
                },
            )

    root = tmp_path.resolve()
    pair = patterns.patterns()[0]
    record = api.request(Client(), *pair)
    api.save(root, pair, record)
    assert api.read_cache(root)[pair] == record
    monkeypatch.setattr(api, "location", lambda: root)
    monkeypatch.setattr(api, "patterns", lambda: (pair,))
    assert api.populate(confirmed=True, limit=1)["new_calls"] == 0
    file = next(root.glob("*.json"))
    file.write_text("{}", encoding="utf8")
    with pytest.raises(ValueError):
        api.read_cache(root)


def test_api_requires_separate_opt_in():
    with pytest.raises(ValueError):
        api.populate(limit=1)
    with pytest.raises(ValueError):
        api.populate(confirmed=True, limit=0)


def sample():
    rows = fixture()
    c = review.Case(rows)
    cid = c.graph.case
    op = {"case_key": key(cid), **integration.evaluate_case(rows)}
    g = Grant(cid, "auditor", "audit", True, False, False, frozenset(c.graph.ids))
    codes = frozenset(c.graph.rules)
    return rows, c, op, Audience("P000", g, "permitted", codes, codes)


def test_unverified_binary_answer_never_accepted():
    _, case, _, _ = sample()
    code = next(iter(case.record["pending"]))
    answer = review.verify_proposal(
        case, code, proposal(status="SATISFIED", link="recorded_acceptance")
    )
    assert answer["decision"] not in metrics.BINARY and answer["blocked_claim"]
    assert not answer["link_for_review"] and answer["source"] is None


def test_worklist_access_and_grouping():
    rows, c, op, viewer = sample()
    entries = review.tasks(c, op)
    cards = review.cards(rows, op, viewer, now=1)
    assert cards and sum(len(m["steps"]) for m in cards) == len(entries)
    for change in (
        {"acted": True},
        {"assigned": False},
        {"revoked": True},
        {"case": "wrong"},
        {"purpose": "status"},
        {"events": frozenset()},
    ):
        limited = replace(viewer, grant=replace(viewer.grant, **change))
        assert not review.cards(rows, op, limited, now=1)
    for args in (
        {"valid_until": 1},
        {"fields": frozenset()},
        {"evidence": frozenset()},
        {"mode": "history"},
        {"actor_ids": frozenset({"worked"})},
    ):
        if "actor_ids" in args:
            altered = [dict(x, **{"org:resource": "worked"}) for x in rows]
        else:
            altered = rows
        assert not review.cards(altered, op, replace(viewer, **args), now=1)
    with pytest.raises(ValueError, match="Mismatched"):
        review.validate_case(rows, dict(op, revision="different"))


def test_group_preserves_obligations():
    row = {"task": "k", "source": "link_register", "action": "verify", "target": "x"}
    assert len(review.group_tasks([row, row])["k"]) == 2
    with pytest.raises(ValueError):
        review.group_tasks([row, dict(row, target="another")])


def test_attestations_are_case_and_scope_bound():
    rows, c, _, _ = sample()
    code = next(
        k
        for k, p in c.record["pending"].items()
        if any(t["source"] == "coverage" for t in p["tasks"])
    )
    claim = review.Attestation(
        c.graph.case, c.graph.revision, "coverage", "document", code
    )
    assert review.recheck(rows, [], trusted=lambda _: False) == c.record["decisions"]
    with pytest.raises(ValueError):
        review.recheck(rows, [claim], trusted=lambda _: False)
    for bad in (
        replace(claim, revision="stale"),
        replace(claim, case="another"),
        replace(claim, register="model"),
        replace(claim, document=""),
        proposal(),
    ):
        with pytest.raises(ValueError):
            review.recheck(rows, [bad], trusted=lambda _: True)
    assert c.record["decisions"][code] == "CONFLICT"
    assert (
        review.recheck(rows, [claim], trusted=lambda doc: doc == claim)[code]
        == "CONFLICT"
    )


def test_only_independently_certified_scope_can_close_a_gap():
    rows = [r for r in fixture() if r["EventID"] not in {"end", "cancel"}]
    c = review.Case(rows)
    assert c.record["decisions"]["R04"] == "UNKNOWN"
    record = review.Attestation(
        c.graph.case, c.graph.revision, "coverage", "register/04", "R04"
    )
    result = review.recheck(rows, [record], trusted=lambda x: x == record)
    assert result["R04"] == "SATISFIED"
    assert result["R03"] == "UNKNOWN"
    assert c.record["decisions"]["R04"] == "UNKNOWN"


def test_unscored_abstention_and_wrong_answer():
    rows = {
        n: {"claims": {"m": s}}
        for n, s in enumerate(("SATISFIED", "UNKNOWN", "VIOLATION"))
    }
    t = metrics.selective(rows, {0: "VIOLATION", 1: "SATISFIED", 2: "UNKNOWN"}, "m")
    assert (
        t["coverage"] == 0.5 and t["selective_risk"] == 1 and t["unscored_claims"] == 1
    )
    assert t["false_compliance"] == 1 and t["fn"] == 1
    assert metrics.selective({}, {}, "m")["selective_risk"] is None
