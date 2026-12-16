import csv
import json
import subprocess
import sys
from pathlib import Path

import pandas as pd
import pytest

from scripts.run_loan_compliance import main, read_log
from src.evaluation import loan_compliance as loan
from src.kg import loan_reasoner

ROOT = Path(__file__).resolve().parents[1]
SCOPE = {"applicable": True, "basis": "synthetic test case"}


def sample():
    chunks = [
        {
            "article_id": "Article 8(1)",
            "article_title": "Credit",
            "text": "Check credit before conclusion.",
        },
        {
            "article_id": "Article 14(1)",
            "article_title": "Withdrawal",
            "text": "Withdrawal is a right. See Article 10.",
        },
        {
            "article_id": "Article 10",
            "article_title": "Terms",
            "text": "Terms and conditions.",
        },
    ]
    activities = ["W_Validate application", "O_Accepted", "Terms delivered"]
    raw = json.loads((ROOT / "configs/loan_evidence.json").read_text(encoding="utf8"))
    raw["terms_received"]["activity"] = "Terms delivered"
    for m in raw.values():
        if m["activity"]:
            m.update(approved=True, source="fixture", complete_history=True)
    maps = loan.load_mapping(raw)
    graph = loan.policy_graph(chunks)
    rules = loan.expert_rules(graph, maps, activities)
    return chunks, activities, maps, graph, rules


def event(offer, activity, day, number):
    return [
        "app",
        offer,
        activity,
        pd.Timestamp(f"2017-01-{day:02d}T10:00:00Z"),
        str(number),
        "complete",
    ]


def test_engine_order_and_evidence():
    _, v, m, _, rules = sample()
    f = pd.DataFrame(
        [
            event("x", v[0], 4, 1),
            event("x", v[1], 2, 2),
            event("y", v[0], 1, 3),
            event("y", v[1], 2, 4),
        ],
        columns=loan.COLUMNS,
    )
    case, offers, facts = next(loan.iter_contexts(f, m))
    assert offers == ["x", "y"]
    graph = loan.context_graph(case, offers, facts, m)
    assert ["offer:x", "HAS_EVENT", "event:1"] in graph["edges"]
    assert (
        loan.evidence_result(rules[0], facts["x"], [], m, SCOPE)["status"]
        == "ORDER_ALERT"
    )
    assert (
        loan.evidence_result(rules[0], facts["y"], [], m, SCOPE)["status"]
        == "ORDER_SATISFIED"
    )
    assert loan.evidence_result(rules[0], facts["x"], [], m)["status"] == "REVIEW"
    assert loan.evidence_result(rules[0], facts["x"], facts["y"], m, SCOPE)[
        "reason"
    ].startswith("relevant_evidence")
    m["assessment_completed"].complete_history = False
    assert (
        loan.evidence_result(rules[0], facts["x"], [], m, SCOPE)["reason"]
        == "incomplete_event_coverage"
    )


def test_symbolic_join_depends_on_offer_edge():
    _, v, mappings, _, rules = sample()
    frame = pd.DataFrame(
        [event("x", v[0], 1, 1), event("x", v[1], 2, 2), event("y", v[1], 2, 3)],
        columns=loan.COLUMNS,
    )
    graph = next(loan.iter_evidence_graphs(frame, mappings, {}))
    profiles = loan.mapping_profiles(rules, mappings)

    def verdict(offer):
        _, _, contexts = loan_reasoner.query_context(graph, profiles)
        return loan.assess_offer(rules[0], offer, profiles, contexts, SCOPE, None)

    assert verdict("x")["status"] == "ORDER_SATISFIED"
    assert verdict("y")["status"] == "ORDER_ALERT"
    edge = next(e for e in graph["edges"] if e[1:] == ["HAS_EVENT", "event:1"])
    edge[0] = "offer:y"
    assert verdict("x")["status"] == "ORDER_ALERT"
    row = verdict("y")
    assert row["status"] == "ORDER_SATISFIED"
    assert edge in row["order_witness"]["events"][0]["graph_path"]


def test_ties_and_right_censoring():
    _, v, m, _, r = sample()
    frame = pd.DataFrame(
        [event("x", v[0], 2, 1), event("x", v[1], 2, 2), event("x", v[2], 3, 3)],
        columns=loan.COLUMNS,
    )
    _, _, facts = next(loan.iter_contexts(frame, m))
    assert (
        loan.evidence_result(r[0], facts["x"], [], m, SCOPE)["reason"]
        == "ordering_ambiguous_equal_timestamps"
    )
    right = loan.evidence_result(
        r[1], facts["x"], [], m, SCOPE, pd.Timestamp("2017-01-15T10:00:00Z")
    )
    assert (right["status"], right["nominal_window_end"], right["window_censored"]) == (
        "REVIEW",
        "2017-01-17",
        True,
    )


def test_proposal_repair_and_retrieval():
    _, v, _, g, r = sample()
    assert "Art10" in loan.context(g, "Art14(1)")["references"]
    assert not loan.context(g, "Art14(1)", False)["references"]
    responses = iter([dict(r[0], quote="invented"), *r])
    calls = []

    def chat(messages):
        calls.append(len(messages))
        return json.dumps(next(responses))

    assert loan.propose(g, v, chat) == r
    assert calls == [2, 4, 2]
    with pytest.raises(ValueError, match="Unknown evidence role"):
        loan.validate_rule(
            dict(r[0], roles=["invented"]), loan.context(g, "Art8(1)"), v
        )
    with pytest.raises(ValueError, match="span"):
        loan.validate_rule(
            dict(r[0], source_span=[0, 1]), loan.context(g, "Art8(1)"), v
        )


def test_absent_assessment_points_to_trigger_for_review():
    _, vocab, mapping, _, rules = sample()
    frame = pd.DataFrame([event("x", vocab[1], 2, 42)], columns=loan.COLUMNS)
    _, _, facts = next(loan.iter_contexts(frame, mapping))
    row = loan.evidence_result(rules[0], facts["x"], [], mapping, SCOPE)
    assert row["status"] == "ORDER_ALERT"
    assert row["order_witness"]["relation"] == "prerequisite_not_observed"
    assert loan.review_tasks(row, rules[0], mapping)[0]["event_nodes"] == ["event:42"]
    mapping["assessment_completed"].complete_history = False
    row = loan.evidence_result(rules[0], facts["x"], [], mapping, SCOPE)
    assert row["status"] == "REVIEW"
    assert row["order_witness"]["events"] == facts["x"]


def test_cli(tmp_path):
    chunks, v, m, _, _ = sample()

    def put(name, obj):
        p = tmp_path / name
        p.write_text(json.dumps(obj), encoding="utf8")
        return str(p)

    kg = str(tmp_path / "kg.json")
    schema = put("schema.json", {"valid_activities": v})
    mapping = put("map.json", {k: m[k].model_dump() for k in m})
    main(
        [
            "prepare",
            "--chunks",
            put("chunks.json", chunks),
            "--schema",
            schema,
            "--out",
            kg,
        ]
    )
    rules = str(tmp_path / "rules.json")
    main(
        ["rules", "--kg", kg, "--mapping", mapping, "--mode", "expert", "--out", rules]
    )
    path = tmp_path / "log.parquet"
    pd.DataFrame(
        [event("x", v[0], 1, 1), event("x", v[1], 2, 2), event(None, v[0], 1, 3)],
        columns=loan.COLUMNS,
    ).to_parquet(path)
    args = ["--mapping", mapping, "--events", str(path)]
    main(["context", *args, "--out", str(tmp_path / "ctx.jsonl")])
    out = tmp_path / "results.jsonl"
    main(["check", "--rules", rules, "--kg", kg, *args, "--out", str(out)])
    rows = [json.loads(s) for s in out.read_text(encoding="utf8").splitlines()]
    assert rows[0]["reason"] == "relevant_evidence_without_offer_id"
    assert rows[1]["status"] == "REVIEW"
    # Replay the materialized evidence KG without reading any event log.
    path.rename(tmp_path / "moved.parquet")
    replay = tmp_path / "graph-only.jsonl"
    graph_args = [
        "check",
        "--rules",
        rules,
        "--kg",
        kg,
        "--mapping",
        mapping,
        "--context-graph",
        str(tmp_path / "ctx.jsonl"),
    ]
    main([*graph_args, "--out", str(replay)])
    assert replay.read_bytes() == out.read_bytes()
    assert rows[0]["engine"] == loan_reasoner.ENGINE
    assert rows[0]["rule_grounding"] == ["rule:Art8(1)", "GROUNDED_IN", "Art8(1)"]
    current = json.loads(Path(rules).read_text(encoding="utf8"))
    current["rule_graph"]["edges"][0][2] = "Art14(1)"
    Path(rules).write_text(json.dumps(current))
    with pytest.raises(ValueError, match="rule graph"):
        main([*graph_args, "--out", str(replay)])
    main(
        [
            "compare",
            "--reference",
            str(out),
            "--candidate",
            str(out),
            "--out",
            str(tmp_path / "diff.json"),
        ]
    )
    assert (
        json.loads((tmp_path / "diff.json").read_text(encoding="utf8"))[
            "evaluated_units"
        ]
        == 2
    )
    labels = tmp_path / "labels.csv"
    labels.write_text("case_id,offer_id,clause,verdict\napp,x,Art8(1),ORDER_ALERT\n")
    score = tmp_path / "score.json"
    main(
        ["score", "--candidate", str(out), "--labels", str(labels), "--out", str(score)]
    )
    assert (
        json.loads(score.read_text(encoding="utf8"))[
            "alert_recall_including_abstentions"
        ]
        == 0
    )
    assert json.loads(score.read_text(encoding="utf8"))["unlabelled"] == 1
    assert (
        json.loads(score.read_text(encoding="utf8"))["gold_domain"]
        == "reviewed_offer_clause_component"
    )
    wrong_gold = tmp_path / "workflow.csv"
    wrong_gold.write_text("benchmark_id,workflow_label\nENT-001,ENTAILED\n")
    with pytest.raises(ValueError, match="independent component gold"):
        main(
            [
                "score",
                "--candidate",
                str(out),
                "--labels",
                str(wrong_gold),
                "--out",
                str(score),
            ]
        )
    by_clause = json.loads(score.read_text(encoding="utf8"))["by_clause"]
    assert by_clause["Art8(1)"]["decidable_reference"] == 1
    assert by_clause["Art14(1)"]["coverage_on_decidable"] is None
    # A manually labelled right is still outside the automatic order benchmark.
    with labels.open("a") as stream:
        stream.write("app,x,Art14(1),ORDER_ALERT\n")
    main(
        ["score", "--candidate", str(out), "--labels", str(labels), "--out", str(score)]
    )
    report = json.loads(score.read_text(encoding="utf8"))
    assert report["labelled"] == 2 and report["eligible_component_units"] == 1
    assert (
        report["excluded_component_units"] == 1 and report["referred_to_reviewer"] == 2
    )
    assert (
        report["decidable_reference"] == 1 and report["accuracy_on_decisions"] is None
    )
    assert report["alert_recall_including_abstentions"] == 0
    assert report["by_clause"]["Art14(1)"]["confusion"] == []
    assert (
        rows[1]["review_route"] == "notify_reviewer"
        and "ngày nhận điều khoản" in rows[1]["review_notice"]
    )
    assert rows[1]["checked_component"] is None


def test_xes_input_preserves_identifiers(tmp_path):
    path = tmp_path / "sample.xes"
    path.write_text(
        """<?xml version="1.0" encoding="UTF-8"?>
<log xes.version="1.0" xmlns="http://www.xes-standard.org/"><trace>
<string key="concept:name" value="app"/>
<event><string key="concept:name" value="O_Accepted"/><string key="OfferID" value="x"/>
<string key="EventID" value="E1"/><string key="lifecycle:transition" value="complete"/>
<date key="time:timestamp" value="2017-01-02T10:00:00.000+00:00"/></event></trace></log>""",
        encoding="utf8",
    )
    row = read_log(path).iloc[0]
    assert (row[loan.CASE], row[loan.OFFER], row[loan.ID]) == ("app", "x", "E1")


def test_experiment_all_modes_offline(tmp_path, monkeypatch):
    from src.evaluation.real_llm_client import RealLLMClient

    chunks, vocab, mappings, _, rules = sample()
    kg, law, schema, mapping, log, labels, run = [
        tmp_path / name
        for name in (
            "kg",
            "law",
            "schema",
            "mapping",
            "log.parquet",
            "labels.csv",
            "trial",
        )
    ]
    law.write_text(json.dumps(chunks))
    schema.write_text(json.dumps({"valid_activities": vocab}))
    mapping.write_text(json.dumps({r: m.model_dump() for r, m in mappings.items()}))
    main(["prepare", "--chunks", str(law), "--schema", str(schema), "--out", str(kg)])
    pd.DataFrame(
        [event("x", vocab[0], 1, 1), event("x", vocab[1], 2, 2)], columns=loan.COLUMNS
    ).to_parquet(log)
    labels.write_text(
        "case_id,offer_id,clause,verdict\napp,x,Art8(1),ORDER_SATISFIED\n"
    )
    calls = []

    def fake_chat(self, messages):
        ctx = json.loads(messages[-1]["content"])["policy"]
        calls.append(ctx)
        return json.dumps(next(r for r in rules if r["clause"] == ctx["clause"]))

    monkeypatch.setattr(RealLLMClient, "__init__", lambda self, **kwargs: None)
    monkeypatch.setattr(RealLLMClient, "chat_json", fake_chat)
    cmd = [
        "experiment",
        "--kg",
        str(kg),
        "--mapping",
        str(mapping),
        "--events",
        str(log),
        "--labels",
        str(labels),
        "--out",
        str(run),
    ]
    offline = tmp_path / "local-default"
    with monkeypatch.context() as no_llm:
        no_llm.delenv("GROQ_API_KEY", raising=False)
        no_llm.setitem(sys.modules, "src.evaluation.real_llm_client", None)
        main([*cmd[:-1], str(offline), "--cache", str(offline / "unused-cache")])
        standalone = tmp_path / "default.rules.json"
        main(
            [
                "rules",
                "--kg",
                str(kg),
                "--mapping",
                str(mapping),
                "--out",
                str(standalone),
            ]
        )
    local_manifest = json.loads(
        (offline / "experiment.json").read_text(encoding="utf8")
    )
    assert local_manifest["modes"] == ["expert"] and local_manifest["model"] is None
    assert (offline / "expert.rules.json").read_bytes() == standalone.read_bytes()
    assert (offline / "expert.jsonl").is_file() and not (
        offline / "unused-cache"
    ).exists()
    assert calls == []

    cmd.extend(["--modes", "expert", "text", "graph"])
    main(cmd)
    manifest = json.loads((run / "experiment.json").read_text(encoding="utf8"))
    assert manifest["modes"] == ["expert", "text", "graph"]
    assert (
        len(calls) == 4
        and not calls[1]["references"]
        and "Art10" in calls[-1]["references"]
    )
    for mode in manifest["modes"]:
        assert f"{mode}.review.csv" in manifest["outputs_sha256"]
        assert (
            json.loads((run / f"{mode}.score.json").read_text(encoding="utf8"))[
                "labelled"
            ]
            == 1
        )
    for pair in ("expert_vs_text", "expert_vs_graph", "text_vs_graph"):
        assert (
            json.loads((run / f"{pair}.json").read_text(encoding="utf8"))[
                "evaluated_units"
            ]
            == 2
        )
    with pytest.raises(ValueError, match="new experiment output directory"):
        main(cmd)


@pytest.mark.parametrize("prefix", [[], ["loan"]])
def test_default_entrypoint_and_loan_alias(prefix):
    result = subprocess.run(
        [sys.executable, str(ROOT / "scripts/run_pipeline.py"), *prefix, "--help"],
        capture_output=True,
        encoding="utf8",
        check=True,
    )
    assert "experiment" in result.stdout and "pre,post,replay" not in result.stdout


def test_active_pipeline_does_not_load_mde_or_legacy_verification():
    script = """
import sys
from scripts.run_loan_compliance import main
from src.evaluation.real_llm_client import RealLLMClient
from src.preprocessing.parse_directive import parse_eu_directive
blocked = ('src.mde', 'src.symbolic.declare4py_verifier', 'src.symbolic.verbalizer_roundtrip', 'src.evaluation.legacy_rule_generation')
assert not any(m.startswith(blocked) for m in sys.modules)
"""
    subprocess.run([sys.executable, "-c", script], cwd=ROOT, check=True)


def test_reviewed_link_does_not_leak_across_offers():
    _, v, m, _, _ = sample()
    frame = pd.DataFrame(
        [event(None, v[0], 1, 1), event("x", v[1], 2, 2), event("y", v[1], 2, 3)],
        columns=loan.COLUMNS,
    )
    links = {("app", "1"): {"offer": "x", "basis": "document 7"}}
    _, _, facts = next(loan.iter_contexts(frame, m, links))
    assert facts["x"][0]["link_basis"] == "document 7"
    assert {f["role"] for f in facts["y"]} == {"agreement_concluded"}
    with pytest.raises(ValueError, match="conflicting reviewed link"):
        list(
            loan.iter_contexts(
                frame, m, {("app", "2"): {"offer": "y", "basis": "conflict"}}
            )
        )


def test_clause_scope_and_disputed_mapping_in_normal_cli(tmp_path):
    chunks, vocab, mappings, _, _ = sample()

    def save(name, value):
        path = tmp_path / name
        path.write_text(json.dumps(value), encoding="utf8")
        return str(path)

    proxy = "Another assessment"
    kg = str(tmp_path / "kg.json")
    config = save("mappings.json", {r: m.model_dump() for r, m in mappings.items()})
    main(
        [
            "prepare",
            "--chunks",
            save("chunks.json", chunks),
            "--schema",
            save("schema.json", {"valid_activities": [*vocab, proxy]}),
            "--out",
            kg,
        ]
    )
    bundle = tmp_path / "model.json"
    main(
        [
            "rules",
            "--kg",
            kg,
            "--mapping",
            config,
            "--mode",
            "expert",
            "--out",
            str(bundle),
        ]
    )
    fixture = json.loads(bundle.read_text(encoding="utf8"))
    fixture["mode"] = "graph"
    policy = json.loads(Path(kg).read_text(encoding="utf8"))["policy"]
    for candidate in fixture["rules"]:
        candidate["retrieved_clause_ids"] = list(
            loan.context(policy, candidate["clause"])["references"]
        )
    fixture["rules"][0]["mappings"]["assessment_completed"] = proxy
    fixture["rule_graph"] = loan_reasoner.rule_graph(fixture["rules"])
    bundle.write_text(json.dumps(fixture), encoding="utf8")
    log = tmp_path / "events.parquet"
    pd.DataFrame(
        [
            event("x", vocab[0], 1, 1),
            event("x", vocab[1], 2, 2),
            event("x", proxy, 3, 3),
            event("y", proxy, 1, 4),
        ],
        columns=loan.COLUMNS,
    ).to_parquet(log)
    scope = tmp_path / "scope.csv"
    scope.write_text(
        "case_id,offer_id,clause,applicable,basis\napp,x,*,yes,test general\napp,x,Art14(1),no,test exclusion\n"
    )
    out = tmp_path / "out.jsonl"
    cmd = [
        "check",
        "--kg",
        kg,
        "--mapping",
        config,
        "--rules",
        str(bundle),
        "--scope",
        str(scope),
        "--events",
        str(log),
        "--out",
        str(out),
    ]
    main(cmd)
    rows = [json.loads(line) for line in out.read_text(encoding="utf8").splitlines()]
    credit, right = rows[:2]
    assert (
        right["status"] == "OUT_OF_SCOPE"
        and right["scope"]["basis"] == "test exclusion"
    )
    assert credit["scope"]["basis"] == "test general" and credit["status"] == "REVIEW"
    diff = credit["mapping_comparison"]
    assert diff["order_flipped"] is True
    cfg, proposed = [diff["interpretations"][k] for k in ("configured", "proposed")]
    assert (cfg["rule_state"], proposed["rule_state"]) == ("Satisfied", "Violated")
    assert proposed["order_witness"]["relation"] == "prerequisite_after_trigger"
    assert {f["event_id"] for f in proposed["evidence"]} == {"2", "3"}
    assert not proposed["mappings"]["assessment_completed"]["approved"]
    assert {
        "action": "verify_activity_mapping",
        "role": "assessment_completed",
    } in credit["review_tasks"]
    assert rows[2]["mapping_comparison"]["order_flipped"] is None
    review = tmp_path / "review.csv"
    main(
        ["review", "--candidate", str(out), "--clause", "Art8(1)", "--out", str(review)]
    )
    with review.open(encoding="utf8", newline="") as f:
        records = list(csv.DictReader(f))
    assert len(records) == 2 and json.loads(records[0]["mapping_comparison"]) == diff
    previous = out.read_bytes()
    with scope.open("a") as f:
        f.write("app,unknown,Art14(1),yes,typo\n")
    with pytest.raises(ValueError, match="unknown case or offer"):
        main(cmd)
    assert out.read_bytes() == previous


def test_repeated_event_ids_keep_distinct_graph_nodes():
    _, v, m, _, _ = sample()
    frame = pd.DataFrame(
        [event("x", v[0], 1, 7), event("y", v[1], 3, 7)], columns=loan.COLUMNS
    )
    case, offers, facts = next(loan.iter_contexts(frame, m))
    graph = loan.context_graph(case, offers, facts, m)
    event_nodes = [n for n in graph["nodes"].values() if n["label"] == "Event"]
    assert len(event_nodes) == 2
    assert all(n["event_id"] == "7" for n in event_nodes)
    with pytest.raises(ValueError, match="Duplicate event"):
        list(
            loan.iter_contexts(
                frame, m, {("app", "7"): {"offer": "x", "basis": "ambiguous"}}
            )
        )


def test_dispatch_timing_is_diagnostic_and_offer_specific():
    _, v, m, g, _ = sample()
    m["withdrawal_dispatched"] = m["agreement_concluded"].model_copy(
        update={"activity": "Notice"}
    )
    rule = loan.expert_rules(g, m, [*v, "Notice"])[1]
    frame = pd.DataFrame(
        [
            event("x", v[1], 1, 1),
            event("x", v[2], 2, 2),
            event("x", "Notice", 16, 3),
            event("x", "Notice", 17, 4),
        ],
        columns=loan.COLUMNS,
    )
    _, _, facts = next(loan.iter_contexts(frame, m))
    row = loan.evidence_result(rule, facts["x"], [], m, SCOPE)
    assert row["status"] == "REVIEW"
    assert [n["position"] for n in row["dispatch_timing"]] == [
        "within_window",
        "after_end",
    ]
    unlinked = [dict(facts["x"][-1], offer=None)]
    unresolved = loan.evidence_result(rule, facts["x"], unlinked, m, SCOPE)
    assert (
        unresolved["nominal_window_end"] == "2017-01-16"
        and unresolved["dispatch_timing"] is None
    )


def test_same_lifecycle_different_capitalization_cannot_prove_order():
    _, v, m, g, _ = sample()
    m["agreement_concluded"] = m["assessment_completed"].model_copy(
        update={"lifecycle": "COMPLETE"}
    )
    rule = loan.expert_rules(g, m, v)[0]
    frame = pd.DataFrame([event("x", v[0], 1, 1)], columns=loan.COLUMNS)
    _, _, facts = next(loan.iter_contexts(frame, m))
    assert (
        loan.evidence_result(rule, facts["x"], [], m, SCOPE)["reason"]
        == "indistinguishable_evidence"
    )


def test_documentary_supplement_runs_through_context_and_check(tmp_path):
    chunks, v, mapping, _, _ = sample()
    kg, bundle, raw, config, schema, law, supplement, out, graph = [
        tmp_path / n
        for n in (
            "kg",
            "rules",
            "events.parquet",
            "config",
            "schema",
            "law",
            "supplement.csv",
            "out",
            "context",
        )
    ]
    mapping["withdrawal_dispatched"] = mapping["agreement_concluded"].model_copy(
        update={"activity": "Notice"}
    )
    config.write_text(json.dumps({r: m.model_dump() for r, m in mapping.items()}))
    schema.write_text(json.dumps({"valid_activities": v[:2]}))
    law.write_text(json.dumps(chunks))
    main(
        [
            "prepare",
            "--chunks",
            str(law),
            "--schema",
            str(schema),
            "--extra-activity",
            v[2],
            "--extra-activity",
            "Notice",
            "--out",
            str(kg),
        ]
    )
    main(
        [
            "rules",
            "--mode",
            "expert",
            "--kg",
            str(kg),
            "--mapping",
            str(config),
            "--out",
            str(bundle),
        ]
    )
    pd.DataFrame([event("x", v[1], 2, 3)], columns=loan.COLUMNS).to_parquet(raw)
    header = "case_id,offer_id,event_id,activity,lifecycle,time,basis\n"
    body = "app,x,t,Terms delivered,complete,2017-01-03T13:00:00+01:00,delivery receipt\napp,x,w,Notice,complete,2017-01-17T13:00:00+01:00,dispatch receipt\n"
    supplement.write_text(header + body)
    args = [
        "--mapping",
        str(config),
        "--events",
        str(raw),
        "--supplement",
        str(supplement),
    ]
    main(["context", *args, "--out", str(graph)])
    assert (
        json.loads(graph.read_text(encoding="utf8"))["nodes"]["event:w"][
            "document_basis"
        ]
        == "dispatch receipt"
    )
    check = ["check", *args, "--kg", str(kg), "--rules", str(bundle), "--out", str(out)]
    main(check)
    right = json.loads(out.read_text(encoding="utf8").splitlines()[1])
    assert right["status"] == "REVIEW" and right["nominal_window_end"] == "2017-01-17"
    assert right["dispatch_timing"][0]["position"] == "within_window"
    assert json.loads((tmp_path / "out.manifest.json").read_text(encoding="utf8"))[
        "inputs_sha256"
    ]["supplement"]
    for invalid, error in [
        (body.replace("app,x,t", "app,y,t"), "unknown case or offer"),
        (body.replace("app,x,t", "app,x,3"), "reuses an event ID"),
        (
            body.replace("Terms delivered", "unknown channel"),
            "Declare each supplemental",
        ),
    ]:
        supplement.write_text(header + invalid)
        with pytest.raises(ValueError, match=error):
            main(check)
