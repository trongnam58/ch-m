"""Fourteen counterexamples reproduced against bf265ba and ported to v3.7."""

import json
import runpy
import threading
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace
from unittest.mock import Mock

import pandas as pd
import pytest

from src.kg import loan_workflow as wf
from src.loan_v3 import common, d4
from src.loan_v35 import dataset
from v37 import cache as llm
from v37 import cache as parquet
from v37 import cli, policy, release, screen

PIN = "24c97758d3c806d26408950d2abe2a558b1a2ad9ade966589a8724d250f184f0"


def event(name, minute=0, state="complete", **fields):
    return {
        wf.CASE: "case-a",
        wf.ACT: name,
        d4.LIFE: state,
        wf.TIME: f"2025-01-01T00:{minute:02}:00Z",
        **fields,
    }


def decision(rows, key):
    return next(
        r[wf.CHANNELS[0]]
        for r in screen.rows(pd.DataFrame(rows))
        if r["rule_id"] == key
    )


def test_missing_field_cannot_activate_r17():
    result = decision([event("O_Create Offer")], "R17")
    assert result["open_world"] == "NOT_ACTIVATED"


@pytest.mark.parametrize(
    ("key", "attribute", "target"),
    [
        ("R17", "CreditScore", "A_Pending"),
        ("R18", "NumberOfTerms", "O_Sent (mail and online)"),
    ],
)
def test_irrelevant_missing_value(key, attribute, target):
    rows = [event("O_Create Offer", **{attribute: 10}), event(target, 1)]
    assert decision(rows, key)["reason"] == "SATISFIED"
    rows.append(event("O_Create Offer", 2, **{attribute: None}))
    assert decision(rows, key)["reason"] == "SATISFIED"


def test_forbidden_order_witness_is_strict():
    rows = [event("A_Denied"), event("A_Pending"), event("A_Pending", 1)]
    result = decision(rows, "R02")
    assert result["open_world"] == "CONTRADICTED"
    left, right = result["witness_rows"]
    assert rows[left][wf.TIME] < rows[right][wf.TIME]


def test_one_pair_per_case_and_rule():
    frame = pd.DataFrame(
        [event("A_Concept"), {**event("A_Concept"), wf.CASE: "case-b"}]
    )
    rows = list(screen.rows(frame))
    i, j = [i for i, r in enumerate(rows) if r["rule_id"] == "R01"]
    rows[j] = rows[i]
    with pytest.raises(ValueError):
        screen.summary(rows)


@pytest.mark.parametrize(
    ("key", "rows"),
    [
        (
            "R12",
            [event("W_Call after offers", state="schedule"), event("A_Validating", 1)],
        ),
        (
            "R13",
            [
                event("A_Create Application", **{"case:ApplicationType": "New credit"}),
                event("A_Accepted", 1),
            ],
        ),
        (
            "R03",
            [
                event("O_Accepted"),
                {**event("Other"), wf.TIME: "2025-01-01T01:01:00+01:00"},
                event("A_Pending", 2),
            ],
        ),
    ],
)
def test_oracle_scope_before_expansion(key, rows):
    """If an oracle accepts a rule, the complete-trace label should agree."""
    rule = wf.plans(wf.compile_catalog())[key]
    result = decision(rows, key)
    assert policy.reference(rule, rows, True) == result["label"]


@pytest.fixture
def helpers():
    return runpy.run_path(str(common.ROOT / "tests/test_v35_regression.py"))


def test_named_return_control_is_unambiguous(helpers):
    make = helpers["record"]
    rows = [
        make(d4.CREATE, 1, "x", None, "700"),
        make(d4.CREATE, 2, "y", None, "0"),
        make(d4.RETURN, 3, "r1", "x"),
        make(d4.RETURN, 4, "r2", None),
        make(d4.ACCEPT, 5, "a", "x"),
    ]
    items, design = dataset.build(helpers["frame"]("mock", rows))
    # An in-memory split label suppresses dev-only panels. No cohort loader is called.
    report = release.evaluate(items, dict(design, split="synthetic"), helpers["ranks"])[
        "metrics.json"
    ]
    methods = report["neural_study"]["paired_panels"]["natural"]["methods"]
    value = report["return_controls"]["competing"]
    assert value["proposed"] == 0
    assert methods["last_return_v37"]["proposed"] == value["proposed"]
    assert methods["last_return_v35"]["proposed"] == 1
    assert "last_return" not in methods


def test_study_must_reject_missing_lineage(tmp_path, helpers, monkeypatch):
    monkeypatch.setattr(release, "check", lambda pin: pin)
    args, _ = helpers["setup_review"](tmp_path, [helpers["X"], helpers["A"]])
    queue = args.queue
    manifest = queue.parent / "manifest.json"
    changed = common.lines(queue)
    changed[0]["events"][0]["score"] = "0"
    queue.write_text(
        "".join(common.encode(row) + "\n" for row in changed), encoding="utf8"
    )

    def prepare(name):
        return cli.main(
            [
                "human-prepare",
                "--queue",
                str(queue),
                "--out",
                str(tmp_path / name),
                "--reviewers",
                "A1",
                "A2",
                "--references",
                "B1",
                "B2",
                "--adjudicator",
                "C1",
                "--lock-sha256",
                PIN,
            ]
        )

    assert prepare("without_update") != 0
    meta = common.read(manifest)
    meta["inputs"] = {}
    meta["files"][queue.name] = common.digest(queue)
    manifest.write_text(common.encode(meta), encoding="utf8")
    rc = prepare("after_update")
    assert (
        rc != 0
        or not common.read(tmp_path / "after_update" / "design.json")["verified_queue"]
    )


def test_xes_replacement_is_detected(tmp_path, monkeypatch):
    source = tmp_path / "sample.xes"
    cache = tmp_path / "sample.parquet"
    monkeypatch.setattr(
        parquet.pm4py,
        "read_xes",
        lambda path: pd.DataFrame({"data": [source.read_text(encoding="utf8")]}),
    )
    source.write_text("first", encoding="utf8")
    parquet.load_bpic2017_dataframe(source, cache)
    source.write_text("changed", encoding="utf8")
    result = parquet.load_bpic2017_dataframe(source, cache)
    assert result["data"].iloc[0] == "changed"


@pytest.fixture
def offline(tmp_path, monkeypatch):
    monkeypatch.setattr("openai.OpenAI", Mock())
    monkeypatch.setattr(llm.time, "sleep", lambda *_: None)

    def build(name, reason="stop"):
        client = llm.RealLLMClient(
            api_key="mock",
            model_name="same-model",
            base_url=f"https://{name}.invalid",
            cache_file=tmp_path / "local.json",
        )
        body = json.dumps({"provider": name}) if reason == "stop" else '{"unfinished":'
        response = SimpleNamespace(
            choices=[
                SimpleNamespace(
                    finish_reason=reason, message=SimpleNamespace(content=body)
                )
            ]
        )
        client.client = SimpleNamespace(
            chat=SimpleNamespace(
                completions=SimpleNamespace(create=Mock(return_value=response))
            )
        )
        return client

    return build


def test_clients_do_not_share_different_provider_results(offline):
    prompt = [{"role": "user", "content": "mock"}]
    offline("first").chat_json(prompt)
    assert json.loads(offline("second").chat_json(prompt))["provider"] == "second"


def test_no_cache_when_length_without_limit(offline):
    client = offline("third", "length")
    with pytest.raises(llm.TruncatedResponseError):
        client.chat_json([{"role": "user", "content": "mock"}])
    assert not client.cache


def test_simultaneous_llm_cache_merge(offline):
    a, b = offline("a"), offline("b")
    barrier = threading.Barrier(2)

    def save(client, key):
        barrier.wait(timeout=5)
        return client.chat_json([{"role": "user", "content": key}])

    with ThreadPoolExecutor(max_workers=2) as pool:
        list(pool.map(save, [a, b], ["first", "second"]))
    assert len(offline("c").cache) == 2
