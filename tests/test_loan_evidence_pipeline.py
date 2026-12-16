import json
from pathlib import Path

import pandas as pd
import pytest

from scripts.run_loan_compliance import main, read, score_counts
from src.evaluation import loan_compliance as loan
from src.evaluation.loan_retrieval import reviewed_evidence, study
from src.kg import loan_encoder, loan_knowledge, loan_reasoner
from src.kg.loan_observations import controls, screen

ROOT = Path(__file__).resolve().parents[1]
KG = ROOT / "data/processed/loan_policy_2008_48.json"
MAPPING = ROOT / "configs/loan_evidence.json"


def data():
    frame = pd.DataFrame(
        [
            ["app", "x", "O_Created", 1, "state-x", "complete", None],
            ["app", None, "O_Create Offer", 1, "x", "complete", 600],
            ["app", None, "O_Create Offer", 2, "y", "complete", 0],
            ["app", "y", "O_Sent (online only)", 2, "sent", "complete", None],
            ["app", "y", "O_Accepted", 3, "accepted", "complete", None],
            ["app", None, "W_Validate application", 2, "v", "complete", None],
        ],
        columns=[*loan.COLUMNS, "CreditScore"],
    )
    frame[loan.TIME] = pd.to_datetime(frame[loan.TIME], unit="D", utc=True)
    return frame


def build(frame=None):
    mappings = loan.load_mapping(read(MAPPING))
    return next(
        loan.iter_evidence_graphs(data() if frame is None else frame, mappings, {})
    )


def test_graph_and_neural_boundaries(monkeypatch):
    kg = read(KG)
    mapping = loan.load_mapping(read(MAPPING))

    def fake(path, queries, vocab):
        return {
            r: [
                {"activity": "A_Denied", "cosine": 0.99},
                {"activity": "O_Returned", "cosine": 0.1},
            ]
            for r in queries
        }

    monkeypatch.setattr(loan_encoder, "rank", fake)
    graph = loan_knowledge.build_knowledge(
        kg, kg["rule_catalog"], mapping, Path("test")
    )
    assert all(
        a in graph["nodes"] and b in graph["nodes"] for a, _, b in graph["edges"]
    )
    assert {
        "RIGHT",
        "DUTY",
        "PROHIBITED",
        "CHECK_EXCEPTION",
        "WITHIN",
        "BEFORE",
        "EVIDENCED_BY",
    } <= {e[1] for e in graph["edges"]}
    role = graph["nodes"]["role:agreement_concluded"]
    assert role["semantic_top3"][0]["activity"] == "A_Denied"
    assert role["filtered_ranking"] == [{"activity": "O_Returned", "cosine": 0.1}]
    assert not role["channel"]["approved"]
    roles, index = loan_knowledge.candidate_index(graph)
    assert "terms_received" in roles["Art14(1)"]
    assert ("A_Denied", "complete") not in index
    hints = loan_knowledge.candidates(build(), ["x", "y"], index)
    assert not hints["x", "consumer_bound"]
    assert hints["y", "consumer_bound"][0]["event_node"] == "event:accepted"


def test_controls_are_offer_specific():
    rules = controls(
        [
            {
                "kind": "within",
                "id": "day",
                "trigger": "O_Sent (online only)",
                "activity": "O_Accepted",
                "seconds": 86400,
            },
            {
                "kind": "absence",
                "id": "missing",
                "activity": "O_Accepted",
                "unless": "O_Created",
            },
            {
                "kind": "positive_score",
                "id": "score",
                "activity": "O_Create Offer",
                "when": "O_Accepted",
            },
            {
                "kind": "existence",
                "id": "unlinked",
                "activity": "W_Validate application",
            },
        ]
    )
    observed = screen(build(), ["x", "y"], rules)
    assert observed["x"]["day"]["state"] == "no_trigger"
    assert observed["x"]["missing"]["state"] == "exception_observed"
    assert observed["y"]["missing"]["state"] == "counterexample"
    assert observed["y"]["unlinked"]["state"] == "unresolved"
    assert observed["y"]["day"]["state"] == "observed"
    assert observed["y"]["score"]["state"] == "counterexample"
    with pytest.raises(ValueError):
        controls(
            [
                {
                    "id": "bad",
                    "kind": "within",
                    "activity": "O_Refused",
                    "trigger": "O_Accepted",
                }
            ]
        )


def test_missing_timestamp_and_source_conflict():
    frame = data()
    frame.loc[5, loan.OFFER] = "y"
    frame.loc[5, loan.TIME] = pd.NaT
    graph = build(frame)
    mapping = loan.load_mapping(read(MAPPING))
    _, _, facts = loan_reasoner.query_context(graph, {"configured": mapping})
    rule = loan.expert_rules(read(KG)["policy"], mapping, read(KG)["activities"])[2]
    result = loan.evidence_result(
        rule, facts["configured"]["y"], [], mapping, {"applicable": True}
    )
    assert (
        result["status"] == "REVIEW"
        and result["reason"] == "missing_event_identity_or_time"
    )
    edge = next(e for e in graph["edges"] if e[2] == "event:accepted")
    edge[0] = "offer:x"
    with pytest.raises(ValueError, match="source"):
        loan_knowledge.verify_projection(graph, mapping)
    graph["credit_edges"].pop()
    with pytest.raises(ValueError, match="Credit links"):
        loan_reasoner.credit_screening(graph, ["x", "y"])


def test_paired_study_and_perturbations():
    graph = build()
    snapshot = json.dumps(graph)
    results = study([graph], "seed", True)["scenarios"]
    assert snapshot == json.dumps(graph)
    assert results == study([graph], "seed", True)["scenarios"]
    base = results["E0"]["multi_offer"]
    assert base["application"]["cross_offer"] == 1
    assert base["application"]["evidence_precision"] == 0.5
    assert base["graph"] == base["sql"]
    assert base["graph"]["evidence_recall"] == 1
    assert base["graph"]["wrong_signal"] == 0
    assert results["E3"]["all"]["graph"]["evidence_precision"] is None
    assert results["E4"]["all"]["graph"]["evidence_recall"] == 1
    assert results["E6"]["all"]["graph"]["missing_anchor"] == 1
    for scenario in ("E3", "E4", "E5", "E6", "E7"):
        assert results[scenario]["all"]["graph"]["signal_coverage"] == 0


def test_optional_encoder_integrity(tmp_path):
    (tmp_path / "tokenizer.json").write_text("{}", encoding="utf8")
    with pytest.raises(ValueError, match="Unexpected encoder"):
        loan_encoder.validate(tmp_path)


def test_reviewed_knowledge_is_bound_to_input_before_export(tmp_path):
    kb = tmp_path / "kg.json"
    main(["knowledge", "--out", str(kb)])
    events = tmp_path / "in.parquet"
    frame = data()
    frame["case:ApplicationType"] = "Limit raise"
    frame.to_parquet(events)
    target = tmp_path / "run"
    arguments = [
        "experiment",
        "--events",
        str(events),
        "--knowledge",
        str(kb),
        "--out",
        str(target),
    ]
    with pytest.raises(ValueError, match="Knowledge inputs differ"):
        main([*arguments, "--clauses", "Art8(2)"])
    assert not target.exists()
    main(arguments)
    rows = [
        json.loads(line)
        for line in (target / "expert.jsonl").read_text(encoding="utf8").splitlines()
    ]
    row = next(r for r in rows if r["clause"] == "Art8(2)")
    assert row["diagnostics"]["application_types"] == ["Limit raise"]
    assert row["status"] == "REVIEW" and row["scope"] is None
    assert {"action": "verify_significant_increase_on_existing_agreement"} in row[
        "review_tasks"
    ]


def test_ambiguous_orders_and_conflicting_scores_are_not_positive():
    frame = data()
    frame.loc[3, loan.TIME] = frame.loc[4, loan.TIME]
    duplicate = frame.iloc[[2]].copy()
    duplicate["CreditScore"] = 700
    graph = build(pd.concat([frame, duplicate], ignore_index=True))
    result = screen(
        graph, ["x", "y"], controls(read(ROOT / "configs/loan_observations.json"))
    )
    assert result["y"]["sent_before_acceptance"]["state"] == "unresolved"
    assert result["y"]["positive_score_on_creation"]["state"] == "unresolved"
    hit = loan_reasoner.credit_screening(graph, ["x", "y"])["accepted_offers"]["y"][0]
    assert hit["offer_screen"]["pattern"] == "other_or_unresolved_score"


def test_unverified_role_edges_cannot_be_deleted():
    mapping = loan.load_mapping(read(MAPPING))
    graph = build()
    graph["edges"] = [e for e in graph["edges"] if e[1] != "CANDIDATE_FOR"]
    with pytest.raises(ValueError, match="bindings"):
        loan_knowledge.verify_projection(graph, mapping)


def test_case_report_and_reference_scoring(tmp_path):
    frame = data()
    frame[loan.CASE] = "<app>"
    frame.to_parquet(tmp_path / "events.parquet")
    folder = tmp_path / "run"
    kb = tmp_path / "kb.json"
    main(["knowledge", "--out", str(kb)])
    main(
        [
            "experiment",
            "--events",
            str(tmp_path / "events.parquet"),
            "--knowledge",
            str(kb),
            "--out",
            str(folder),
            "--stress",
        ]
    )
    candidate = folder / "expert.jsonl"
    manifest = read(folder / "expert.jsonl.manifest.json")
    assert manifest["counts"] == {"REVIEW": 12}
    assert manifest["review_blockers_by_unit"]["unconfirmed_scope"] == 12
    html = tmp_path / "review.html"
    main(
        [
            "case",
            "--case-id",
            "<app>",
            "--candidate",
            str(candidate),
            "--out",
            str(html),
        ]
    )
    rendered = html.read_text(encoding="utf8")
    assert (
        "&lt;app&gt;" in rendered
        and "<app>" not in rendered
        and "event:accepted" in rendered
    )
    label = {
        "case_id": "<app>",
        "offer_id": "y",
        "clause": "Art8(1)",
        "role": "agreement_concluded",
        "event_nodes": ["event:accepted"],
        "basis": "synthetic",
        "reviewer": "fixture",
    }
    gold = tmp_path / "reference.jsonl"
    gold.write_text(json.dumps(label), encoding="utf8")
    scores = tmp_path / "scores.json"
    main(
        [
            "score-evidence",
            "--candidate",
            str(candidate),
            "--evidence-labels",
            str(gold),
            "--out",
            str(scores),
        ]
    )
    assert read(scores)["metrics"]["candidate_pool"]["recall"] == 1
    assert read(scores)["metrics"]["approved"]["precision"] is None
    with pytest.raises(ValueError, match="Invalid evidence"):
        reviewed_evidence([], [label, label], manifest["knowledge"])
    (folder / "expert.cases.jsonl").write_text("{}", encoding="utf8")
    with pytest.raises(ValueError, match="dossiers"):
        main(
            [
                "case",
                "--case-id",
                "<app>",
                "--candidate",
                str(candidate),
                "--out",
                str(html),
            ]
        )
    kb.write_text("{}", encoding="utf8")
    with pytest.raises(ValueError, match="manifest"):
        main(
            [
                "check",
                "--rules",
                str(folder / "expert.rules.json"),
                "--kg",
                str(KG),
                "--knowledge",
                str(kb),
                "--out",
                str(tmp_path / "result"),
            ]
        )


def test_unsupported_verdict_denominator():
    from collections import Counter

    assert score_counts(Counter(), 0)["unsupported_verdict_rate"] is None
    assert (
        score_counts(
            Counter(
                {("REVIEW", "ORDER_SATISFIED"): 1, ("ORDER_ALERT", "ORDER_ALERT"): 1}
            ),
            2,
        )["unsupported_verdict_rate"]
        == 0.5
    )
