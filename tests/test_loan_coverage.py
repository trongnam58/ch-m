import csv
import json
from pathlib import Path

import pandas as pd
import pytest

from scripts.run_loan_compliance import main
from src.evaluation import loan_compliance as loan
from src.evaluation.loan_inventory import inventory

ROOT = Path(__file__).resolve().parents[1]
KG = ROOT / "data/processed/loan_policy_2008_48.json"


def read(path):
    return json.loads(path.read_text(encoding="utf8"))


def test_published_source_coverage_and_boundaries():
    kg = read(KG)
    report = inventory(kg, loan.load_mapping(read(ROOT / "configs/loan_evidence.json")))
    assert report["article_numbers"] == list(range(1, 33))
    assert report["missing_annexes"] == [] and all(kg["annexes"].values())
    units = {u["clause"]: u for u in report["units"]}
    assert len(units) == report["source_units"] == 89
    assert units["Art29"]["text"].endswith("12 May 2010.")
    assert units["Art32"]["text"] == "This Directive is addressed to the Member States."
    assert list(units["Art14(1)"]["point_offsets"]) == ["a", "b"]
    assert list(units["Art10(2)"]["point_offsets"])[-1] == "v"
    assert units["Art10(2)"]["executable_component"] is None
    assert len(kg["rule_catalog"]) == report["units_with_executable_component"]
    assert report["components_with_all_role_mappings_approved"] == 0
    assert report["source_units_with_exhaustive_component_review"] == 0
    assert report["historical_rule_reference"]["counts_by_kind"] == {
        "positive": 3,
        "trap": 18,
    }
    positive = next(
        r for r in units["Art8(2)"]["historical_rule_items"] if r["kind"] == "positive"
    )
    assert "Limit raise" in positive["constraint"]
    drafts = read(ROOT / "configs/loan_components.json")
    assert sum(len(row["components"]) for row in units.values()) == len(drafts)
    for row in units.values():
        for entry in row["components"]:
            lo, hi = entry["span"]
            assert row["text"][lo:hi] == entry["quote"]
    for clause, number in (("Art5(1)", "II"), ("Art6(1)", "III")):
        node = kg["annexes"][number]
        assert loan.context(kg["policy"], clause)["references"][node]
        assert not loan.context(kg["policy"], clause, with_refs=False)["references"]


def test_review_register_requires_source_and_quote_and_respects_partial_review():
    kg = read(KG)
    mapping = loan.load_mapping(read(ROOT / "configs/loan_evidence.json"))
    source = loan.context(kg["policy"], "Art10(1)")["text"]
    quote = "All the contracting parties shall receive a copy of the credit agreement."
    start = source.index(quote)
    item = {
        "id": "copies",
        "kind": "document_review",
        "span": [start, start + len(quote)],
        "quote": quote,
        "description": "Check delivery to each identified party.",
    }
    record = {
        "clause": "Art10(1)",
        "reviewer": "fixture",
        "basis": "synthetic annotation",
        "exhaustive": False,
        "components": [item],
    }
    reviews = {"source_sha256": kg["source_sha256"], "reviews": [record]}

    def row():
        return next(
            r
            for r in inventory(kg, mapping, reviews)["units"]
            if r["clause"] == record["clause"]
        )

    assert {c["provenance"] for c in row()["components"]} == {
        "project_draft",
        "reviewed",
    }
    record["exhaustive"] = True
    assert [c["id"] for c in row()["components"]] == ["copies"]
    item["span"][0] += 1
    with pytest.raises(ValueError, match="span"):
        row()
    reviews["source_sha256"] = "different edition"
    with pytest.raises(ValueError, match="exact legal source"):
        row()


def test_new_temporal_component_requires_specific_scope_and_documented_channels(
    tmp_path,
):
    kg = read(KG)
    # Use synthetic events and supplemental activity names in a local KG copy.
    kg["activities"].extend(["Delivered precontract form", "Binding commitment"])
    kg_path = tmp_path / "kg.json"
    kg_path.write_text(json.dumps(kg), encoding="utf8")
    raw = read(ROOT / "configs/loan_evidence.json")
    for role, name in zip(
        kg["rule_catalog"]["Art5(1)"]["roles"], kg["activities"][-2:]
    ):
        raw[role].update(
            activity=name, approved=True, complete_history=True, source="fixture"
        )
    mapping = tmp_path / "map"
    mapping.write_text(json.dumps(raw))
    rules, log, scope, result = [
        tmp_path / s for s in ("rules", "events.parquet", "scope.csv", "result.jsonl")
    ]
    common = ["--kg", str(kg_path), "--mapping", str(mapping)]
    main(
        [
            "rules",
            *common,
            "--mode",
            "expert",
            "--clauses",
            "Art5(1)",
            "--out",
            str(rules),
        ]
    )
    assert read(rules)["selected_clauses"] == ["Art5(1)"]
    pd.DataFrame(
        [
            [
                "app",
                "offer",
                "Binding commitment",
                pd.Timestamp("2017-01-01T10:00Z"),
                "1",
                "complete",
            ],
            [
                "app",
                "offer",
                "Delivered precontract form",
                pd.Timestamp("2017-01-02T10:00Z"),
                "2",
                "complete",
            ],
        ],
        columns=loan.COLUMNS,
    ).to_parquet(log)
    cmd = [
        "check",
        *common,
        "--events",
        str(log),
        "--scope",
        str(scope),
        "--rules",
        str(rules),
        "--out",
        str(result),
    ]
    header = "case_id,offer_id,clause,applicable,basis\n"
    scope.write_text(header + "app,offer,*,yes,general scope\n")
    main(cmd)
    assert read(result)["status"] == "REVIEW"
    scope.write_text(header + "app,offer,Art5(1),no,distance derogation reviewed\n")
    main(cmd)
    assert read(result)["status"] == "OUT_OF_SCOPE"
    scope.write_text(header + "app,offer,Art5(1),yes,product and derogations checked\n")
    main(cmd)
    assert read(result)["status"] == "ORDER_ALERT"
    assert "lead time" in read(result)["checked_component"]


def test_multiple_amendments_do_not_share_one_assessment():
    kg = read(KG)
    mappings = loan.load_mapping(read(ROOT / "configs/loan_evidence.json"))
    spec = kg["rule_catalog"]["Art8(2)"]
    first, second = spec["roles"]
    for role in (first, second):
        mappings[role] = loan.MappingEntry(
            activity=role,
            lifecycle="complete",
            approved=True,
            complete_history=True,
            source="fixture",
        )
    rule = loan.expert_rules(
        kg["policy"], mappings, [first, second], {"Art8(2)": spec}
    )[0]
    frame = pd.DataFrame(
        [
            ["a", "x", act, pd.Timestamp(f"2017-01-0{i}T00:00Z"), str(i), "complete"]
            for i, act in enumerate((first, second, second), 1)
        ],
        columns=loan.COLUMNS,
    )
    _, _, facts = next(loan.iter_contexts(frame, mappings))
    row = loan.evidence_result(
        dict(rule, single_trigger=True), facts["x"], [], mappings, {"applicable": True}
    )
    assert (
        row["reason"] == "match_evidence_to_individual_change"
        and row["rule_state"] is None
    )
    with pytest.raises(ValueError, match="selected clause"):
        loan.rule_catalog(kg["policy"], kg["rule_catalog"], ["Art10(2)"])


def test_annotation_packet_is_case_sampled_blind_and_scoreable(tmp_path):
    log = tmp_path / "events.parquet"
    frame = pd.DataFrame(
        [
            [
                "a",
                "x",
                "Other activity",
                pd.Timestamp("2017-01-03T10:00Z"),
                "1",
                "complete",
                1450,
            ],
            [
                "a",
                "y",
                "O_Accepted",
                pd.Timestamp("2017-01-05T10:00Z"),
                "2",
                "complete",
                1700,
            ],
            [
                "b",
                None,
                "Unmapped",
                pd.Timestamp("2017-02-03T10:00Z"),
                "3",
                "complete",
                250,
            ],
        ],
        columns=[*loan.COLUMNS, "RequestedAmount"],
    )
    frame.to_parquet(log)
    packet = tmp_path / "packet"
    cmd = [
        "annotation",
        "--kg",
        str(KG),
        "--events",
        str(log),
        "--seed",
        "fixed",
        "--clauses",
        "Art8(1)",
    ]
    main([*cmd, "--size", "4", "--out", str(packet)])
    protocol = read(packet / "protocol.json")
    assert protocol["sampled"] == protocol["population"] == 2
    dossiers = {
        r["case_id"]: r
        for r in map(json.loads, (packet / "evidence.jsonl").read_text().splitlines())
    }
    assert "status" not in dossiers["a"] and "role" not in dossiers["a"]["events"][0]
    assert dossiers["a"]["events"][0]["RequestedAmount"] == 1450
    assert dossiers["a"]["offers"] == ["x", "y"]
    labels = packet / "labels.csv"
    with labels.open(newline="") as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 3 and all(r["verdict"] == "" for r in rows)
    rules, results, score = [tmp_path / name for name in ("rules", "results", "score")]
    main(
        [
            "rules",
            "--kg",
            str(KG),
            "--mode",
            "expert",
            "--clauses",
            "Art8(1)",
            "--out",
            str(rules),
        ]
    )
    main(
        [
            "check",
            "--kg",
            str(KG),
            "--events",
            str(log),
            "--rules",
            str(rules),
            "--out",
            str(results),
        ]
    )
    rows[0].update(verdict="REVIEW", basis="synthetic")
    with labels.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)
    sc = [
        "score",
        "--labels",
        str(labels),
        "--candidate",
        str(results),
        "--out",
        str(score),
    ]
    main(sc)
    assert read(score)["labelled"] == 1 and read(score)["unlabelled"] == 2
    subset = tmp_path / "subset"
    main([*cmd, "--size", "1", "--out", str(subset)])
    with (subset / "labels.csv").open(newline="") as f:
        sampled_rows = list(csv.DictReader(f))
    sampled_rows[0].update(verdict="REVIEW", basis="synthetic sampled case")
    with (subset / "labels.csv").open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=sampled_rows[0])
        writer.writeheader()
        writer.writerows(sampled_rows)
    main(
        [
            "score",
            "--candidate",
            str(results),
            "--labels",
            str(subset / "labels.csv"),
            "--out",
            str(score),
        ]
    )
    assert read(score)["unlabelled"] == len(sampled_rows) - 1
    protocol["events_sha256"] = "different"
    (packet / "protocol.json").write_text(json.dumps(protocol))
    with pytest.raises(ValueError, match="inputs differ"):
        main(sc)
    frame.iloc[::-1].to_parquet(log)
    other = tmp_path / "another"
    main([*cmd, "--size", "1", "--out", str(other)])
    assert (
        read(other / "protocol.json")["selected_case_ids"]
        == protocol["selected_case_ids"][:1]
    )
    holdout = tmp_path / "holdout"
    exclusion = ["--exclude-protocol", str(other / "protocol.json")]
    with pytest.raises(ValueError, match="Insufficient eligible"):
        main([*cmd, *exclusion, "--size", "2", "--out", str(holdout)])
    main([*cmd, *exclusion, "--size", "1", "--out", str(holdout)])
    frozen = read(holdout / "protocol.json")
    assert frozen["selected_case_ids"] == protocol["selected_case_ids"][1:]
    assert frozen["excluded_applications"] == frozen["eligible_applications"] == 1
    with pytest.raises(ValueError, match="same event log"):
        main(
            [
                *cmd,
                "--exclude-protocol",
                str(packet / "protocol.json"),
                "--size",
                "1",
                "--out",
                str(tmp_path / "bad"),
            ]
        )
