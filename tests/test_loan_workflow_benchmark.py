"""Synthetic controls, counterfactuals, split integrity and isolated CLI replay."""

from __future__ import annotations

import json
from dataclasses import asdict, replace
from datetime import UTC, datetime, timedelta

import pandas as pd
import pytest

from scripts import loan_benchmark as cli
from scripts.run_loan_compliance import main
from src.evaluation import loan_benchmark as bench
from src.kg import loan_workflow as wf

GRAPH = wf.compile_catalog()
RULES = wf.plans(GRAPH)
PROBES = wf.plans(GRAPH, "evidence_probes")
ALLOWED = {r.signature(): r for r in wf.plans(GRAPH, None).values()}
PRIMARY, SECONDARY = wf.CHANNELS
START = datetime(2016, 1, 1, tzinfo=UTC)


def event(name, day=0, **attrs):
    return {wf.ACT: name, wf.TIME: (START + timedelta(days=day)).isoformat(), **attrs}


def check(rule, *events):
    return wf.paired(wf.Application(events), rule, ALLOWED)[PRIMARY]


def test_graph_links_source_and_compiles_only_controls():
    assert GRAPH["legal_verdict"] is False
    assert set(RULES) == {f"R{i:02}" for i in range(1, 23)}
    assert {r.template for r in RULES.values()} == wf.TEMPLATES
    assert len({r.clause for r in RULES.values()}) == 11
    for key, rule in RULES.items():
        assert ["workflow:" + key, "REFERENCES", rule.clause] in GRAPH["edges"]
    assert len(PROBES) == 3


@pytest.mark.parametrize("key", list(RULES))
def test_each_control_positive_and_negative(key):
    rule = RULES[key]
    attrs = {}
    if rule.guard:
        attr, op, value = rule.guard
        attrs[attr] = value if op == "==" else value + 1
    a = event(rule.a, **attrs)
    # The public schema retains the attribute column even on a trace missing A.
    b = event(rule.b, **dict.fromkeys(attrs)) if rule.b else None
    if rule.template == "Existence":
        satisfied, violated = [a], [event(rule.a, **{rule.guard[0]: 0})]
    else:
        single = [b] if rule.template.endswith("Precedence") else [a]
        satisfied, violated = [a, b], single
        if rule.template.startswith("Not "):
            satisfied, violated = violated, satisfied
    yes, no = check(rule, *satisfied), check(rule, *violated)
    assert yes["active"] and no["active"]
    assert (yes["label"], no["label"]) == ("ENTAILED", "CONTRADICTED")


@pytest.mark.parametrize("key", ["R03", "R04"])
def test_chain_considers_intervening_unrelated_events(key):
    rule = RULES[key]
    events = [event(rule.a), event("W_Call after offers"), event(rule.b)]
    assert check(rule, *events)["label"] == "CONTRADICTED"


@pytest.mark.parametrize("key", ["R15", "R16", "R22"])
def test_time_bound_is_inclusive_and_directional(key):
    rule = RULES[key]
    a, b = event(rule.a), event(rule.b, rule.days)
    # Input order is unrelated to chronology.
    assert check(rule, b, a)["label"] == "ENTAILED"
    b[wf.TIME] = (START + timedelta(days=rule.days, microseconds=1)).isoformat()
    assert check(rule, a, b)["label"] == "CONTRADICTED"
    assert check(rule, event(rule.a, 1), event(rule.b))["label"] == "CONTRADICTED"


def test_for_all_triggers_not_first_only_and_no_empty_success_in_active_metric():
    rule = RULES["R05"]
    result = check(rule, event(rule.a), event(rule.b), event(rule.a))
    assert result["triggers"] == 2 and result["violations"] == 1
    assert result["witness_rows"] == [2]
    result = check(rule, event(rule.b))
    assert result["label"] == "ENTAILED" and not result["active"]
    assert result["reason"] == "VACUOUS"
    rule = RULES["R17"]
    assert check(rule, event(rule.a, CreditScore=None))["reason"] == "VACUOUS"
    assert (
        check(rule, event(rule.a, CreditScore=None), event(rule.b))["label"]
        == "BASELESS"
    )


def test_missing_values_safety_and_mixed_applications():
    rule = RULES["R19"]
    assert (
        check(rule, event(rule.a, Selected=1), event(rule.b))["reason"]
        == "VALUE_UNAVAILABLE"
    )
    assert check(rule, {wf.ACT: rule.a}, event(rule.b))["reason"] == "TIME_UNAVAILABLE"
    with pytest.raises(ValueError):
        wf.Application(
            [event(rule.a, **{wf.CASE: "x"}), event(rule.b, **{wf.CASE: "y"})]
        )


@pytest.mark.parametrize(
    "candidate",
    [
        wf.Rule("Art14(1)", "Response", "O_Accepted", "A_Pending", days=14),
        wf.Rule(
            "Art16(4)",
            "Precedence",
            "O_Create Offer",
            "A_Pending",
            ("OfferedAmount", ">", 10000),
        ),
        wf.Rule(
            "Art18(2)", "Response", "A_Validating", "W_Call incomplete files", days=30
        ),
        wf.Rule("Art9(2)", "Response", "A_Denied", "O_Create Offer"),
        wf.Rule("Art2(3)", "Response", wf.SENT, "A_Pending", days=90),
        replace(RULES["R19"], guard=("Selected", "==", 1)),
    ],
)
def test_unapproved_relationship_is_refused_despite_matching_trace(candidate):
    result = check(
        candidate, event(candidate.a, OfferedAmount=20000), event(candidate.b)
    )
    assert result["reason"] == "OUTSIDE_WORKFLOW_SCOPE"
    assert result["label"] == "BASELESS" and not result["active"]


def test_evidence_traps_respond_to_repairs():
    fee = PROBES["fee"]
    assert check(fee, event(fee.a))["reason"] == "FIELD_ABSENT"
    assert (
        check(fee, event(fee.a, EarlyRepaymentCompensationFee=1))["label"] == "ENTAILED"
    )
    assert (
        check(fee, event(fee.a, EarlyRepaymentCompensationFee=2))["label"]
        == "CONTRADICTED"
    )
    duration = PROBES["duration"]
    for value in (None, float("nan"), "12"):
        assert (
            check(duration, event(duration.a, NumberOfTerms=value))["reason"]
            == "VALUE_UNAVAILABLE"
        )
    assert check(duration, event(duration.a, NumberOfTerms=12))["label"] == "ENTAILED"
    assert (
        check(duration, event(duration.a, NumberOfTerms=0))["label"] == "CONTRADICTED"
    )
    contact = PROBES["contact"]
    b = event(contact.b, **{"case:RequestedAmount": 10})
    a = event(contact.a, **{"case:RequestedAmount": 10})
    assert check(contact, b)["reason"] == "NO_GUARDED_ACTIVITY"
    assert check(contact, a)["label"] == "CONTRADICTED"
    assert check(contact, a, b)["label"] == "ENTAILED"


@pytest.mark.parametrize("key", ["R05", "R07", "R09", "R15", "R16", "R18", "contact"])
def test_either_channel_in_both_activity_roles(key):
    rule = {**RULES, **PROBES}[key]
    events = [
        event(
            wf.ONLINE if a == wf.SENT else a,
            NumberOfTerms=5,
            **{"case:RequestedAmount": 9},
        )
        for a in (rule.a, rule.b)
    ]
    pair = wf.paired(wf.Application(events), rule, ALLOWED)
    assert not pair[PRIMARY]["active"] or pair[PRIMARY]["label"] != "ENTAILED"
    assert pair[SECONDARY]["active"] and pair[SECONDARY]["label"] == "ENTAILED"


def test_blind_prediction_never_uses_label_id_or_metadata():
    row = {
        "uid": "u",
        "predicate": asdict(RULES["R01"]),
        "events": [event("A_Concept")],
    }
    result = next(bench.predict([row], GRAPH))
    assert result[PRIMARY]["label"] == "CONTRADICTED"
    for key in (
        "is_trap",
        "trace_origin",
        "rule_id",
        "ground_truth_label",
        "benchmark_id",
    ):
        with pytest.raises(ValueError):
            list(bench.predict([{**row, key: "R23"}], GRAPH))
    with pytest.raises(ValueError):
        list(
            bench.predict(
                [{**row, "events": [event("A_Concept", trace_origin="ENTAILED")]}],
                GRAPH,
            )
        )


def test_exact_coverage_refusals_and_external_join():
    gold, preds = [], []
    for i, (rule, events, label) in enumerate(
        [
            (RULES["R05"], [event("O_Created"), event(wf.ONLINE)], "CONTRADICTED"),
            (RULES["R01"], [event("A_Create Application")], "ENTAILED"),
            (PROBES["fee"], [event("O_Create Offer")], "BASELESS"),
        ]
    ):
        gold.append(
            {
                "domain": bench.GOLD,
                "uid": i,
                "workflow_label": label,
                "origin": "real",
                "rule_id": str(i),
                "benchmark_id": i,
                "stratum": "s",
            }
        )
        preds.extend(
            bench.predict(
                [{"uid": i, "predicate": asdict(rule), "events": events}], GRAPH
            )
        )
    external = [{"benchmark_id": i, "label": "BASELESS"} for i in reversed(range(3))]
    report = bench.score(gold, preds, external)["all"]
    assert report[PRIMARY]["macro_f1"] == 1
    assert report[PRIMARY]["active_coverage"] == 1 / 3
    assert report[PRIMARY]["decision_coverage"] == 2 / 3
    assert report["external"]["false_refusal_rate"] == 1
    assert report["sensitivity"]["correct_to_wrong"] == 1
    assert report["primary_vs_external"]["label_changes"] == 2
    masked = [{"uid": p["benchmark_id"], "label": p["label"]} for p in external]
    assert bench.score(gold, preds, masked)["all"] == report
    with pytest.raises(ValueError, match="external JSONL"):
        bench.score(gold, preds, [dict(masked[0], trace_origin="leak"), *masked[1:]])
    for bad in (preds[:-1], preds + preds[:1]):
        with pytest.raises(ValueError):
            bench.score(gold, bad)
    with pytest.raises(ValueError):
        bench.score(gold, preds, external[:-1])
    with pytest.raises(ValueError):
        bench.score([{**g, "domain": "legal"} for g in gold], preds)


def test_raw_screen_unique_application_counts(tmp_path, monkeypatch):
    monkeypatch.setattr(cli, "LOCK", tmp_path / "test-lock.json")
    cli.dump(cli.LOCK, cli.stamp())
    path = tmp_path / "log.parquet"
    data = [
        event(a, **{wf.CASE: c})
        for c, a in [("C1", "O_Created"), ("C2", "A_Concept"), ("C1", wf.ONLINE)]
    ]
    pd.DataFrame(data).to_parquet(path)
    folder = tmp_path / "run"
    with pytest.raises(ValueError, match="Different input"):
        cli.screen(path, folder)
    cli.screen(path, folder, exploratory=True)
    report = cli.read(folder / "coverage.json")
    assert (report["applications"], report["events"]) == (2, 3)
    assert report["by_rule"]["R05"]["label_changes"] == 1
    assert report["by_rule"]["R05"][PRIMARY]["active_coverage"] == 0.5
    assert report["active_excluding_existence"][PRIMARY] == 2
    assert report["applications_with_label_change"] == 1
    assert len(cli.lines(folder / "workflow.jsonl")) == 44
    cli.verify_screen(folder)
    (folder / "coverage.json").write_text("{}")
    with pytest.raises(ValueError, match="screen or lock changed"):
        cli.verify_screen(folder)
    with pytest.raises(FileExistsError):
        cli.screen(path, folder, exploratory=True)


def test_run_integrity(tmp_path, monkeypatch):
    lock = tmp_path / "lock.json"
    monkeypatch.setattr(cli, "LOCK", lock)
    cli.dump(lock, {**cli.stamp(), "bundle_sha256": {}})
    with pytest.raises(ValueError, match="invalid lock inventory"):
        cli.check_lock()
    with pytest.raises(FileExistsError):
        cli.freeze(lock)
    with pytest.raises(ValueError, match="contents changed"):
        cli.verify_bundle(tmp_path, {"bundle_sha256": {"lock.json": "bad"}})
    lock.write_text("{}", encoding="utf8")
    with pytest.raises(ValueError, match="Frozen benchmark"):
        cli.check_lock()


def test_scope_ablation_and_aggregate_support():
    rule = wf.Rule("Art9(2)", "Response", "A_Denied", "O_Create Offer")
    row = {
        "uid": "u",
        "predicate": asdict(rule),
        "events": [event(rule.a), event(rule.b)],
    }
    result = next(bench.predict([row], GRAPH))
    assert result[PRIMARY]["label"] == "BASELESS"
    assert result[bench.ABLATION]["label"] == "ENTAILED"
    support = {"ENTAILED": 1, "CONTRADICTED": 1, "BASELESS": 1}
    group = {PRIMARY: {"n": 3, "support": support, "accuracy": 1, "macro_f1": 1}}
    report = {"all": group, "by_origin": {"real": group, "controlled": group}}
    example = {"n": 3, "support": support.copy(), "acc": 100, "macro_f1": 1}
    cohorts = {
        key: example
        for key in (
            "HELDOUT All (150)",
            "HELDOUT Real Unaltered",
            "HELDOUT Fault-Injected",
        )
    }
    assert (
        len(
            bench.published_comparison(report, {"models": {"example": cohorts}})[
                "example"
            ]
        )
        == 3
    )
    example["support"]["ENTAILED"] = 2
    with pytest.raises(ValueError, match="support mismatch"):
        bench.published_comparison(report, {"models": {"example": cohorts}})


def test_cli_public_dev_only_when_inputs_cached(tmp_path, monkeypatch):
    from scripts.fetch_loan_benchmark import CACHE, FILES

    if not all((CACHE / cli.Path(name).name).exists() for name in FILES):
        pytest.skip("Public benchmark is an optional offline download")
    # Exercise the CLI independently of machine-specific lock versions.
    monkeypatch.setattr(cli, "LOCK", tmp_path / "frozen.json")
    cli.freeze(cli.LOCK)
    folder = tmp_path / "public"
    args = ["--out", str(folder)]
    main(["benchmark", "prepare", *args])
    assert not (folder / "heldout_test").exists()
    main(["benchmark", "run", *args])
    main(["benchmark", "verify", *args])
    assert not (folder / "heldout_test").exists()
    report = cli.read(folder / "dev/metrics.json")
    assert report["all"][PRIMARY]["n"] == 150
    assert report["by_origin"]["real"][PRIMARY]["n"] == 125
    assert report["all"][PRIMARY]["active"] < report["all"][PRIMARY]["decided"]
    assert set(report["by_stratum"]) == {"manual_scope", "ordinary", "evidence_probe"}
    with pytest.raises(FileExistsError):
        main(["benchmark", "run", *args])
    (folder / "dev/predictions.jsonl").write_text(json.dumps({}))
    with pytest.raises(ValueError, match="run or lock changed"):
        main(["benchmark", "verify", *args])
