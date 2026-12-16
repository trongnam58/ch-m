"""Release tests independent of external gold or a local BPIC installation."""

from collections import Counter, defaultdict
from copy import deepcopy
from pathlib import Path

import pytest

from scripts import loan_benchmark as cli
from src.evaluation import loan_counterfactual as cf
from src.kg import loan_workflow as wf


def test_no_family_or_item_leakage_and_negative_controls():
    graph = wf.compile_catalog()
    design = cli.read(cli.PROTOCOL)["counterfactual"]
    ids = set()
    groups = set()
    for split, blind, gold in cf.generate(graph, design):
        assert len(blind) == len(gold) == 880
        assert all(
            set(r) == {"uid", "predicate", "events", "complete_history"} for r in blind
        )
        current = {r["uid"] for r in blind}
        families = Counter(r["family"] for r in gold)
        assert len(current) == len(blind) and current.isdisjoint(ids)
        assert (
            len(families) == 176
            and set(families.values()) == {5}
            and groups.isdisjoint(families)
        )
        ids.update(current)
        groups.update(families)
        classes = defaultdict(set)
        for r in gold:
            classes[r["rule_id"]].add(r["workflow_label"])
        assert all(c == set(wf.LABELS) for c in classes.values())
        if split == "dev":
            preds = list(cf.predict(blind, graph))
            summary = cf.score(gold, preds)
            assert (
                summary["counterfactual_consistency"]
                == summary["irrelevant_invariance"]
                == 1
            )
            assert summary["finite_trace_ablation"]["unsupported_decision_rate"] > 0
            assert summary["always_refuse_incomplete"]["accuracy"] < 1
            assert {
                r["workflow_label"] for r in gold if not r["complete_history"]
            } == set(wf.LABELS)
            invalid = deepcopy(preds)
            invalid[0]["finite_trace"] = "bogus"
            with pytest.raises(ValueError, match="Invalid matched"):
                cf.score(gold, invalid)
            damaged = deepcopy(preds)
            damaged[0]["label"] = (
                "BASELESS" if preds[0]["label"] != "BASELESS" else "ENTAILED"
            )
            assert cf.score(gold, damaged)["counterfactual_consistency"] == 175 / 176
            with pytest.raises(ValueError):
                cf.score(gold, preds[1:])


def test_open_world_incomplete_history_and_not_activated():
    r = wf.plans(wf.compile_catalog())["R05"]
    v = wf.decision(1, 1, [0])
    assert wf.assess(r, v) == "BASELESS"
    assert wf.assess(r, v, complete_history=True) == "CONTRADICTED"
    assert wf.assess(r, v, in_scope=False) == "OUT_OF_SCOPE"
    assert wf.assess(r, wf.decision(0, 0, [])) == "NOT_ACTIVATED"
    with pytest.raises(ValueError):
        wf.assess(r, v, complete_history="false")


def test_strict_preflight_fails_for_incomplete_bundle(tmp_path, monkeypatch):
    def fail():
        raise ValueError("Broken lock")

    monkeypatch.setattr(cli, "check_lock", fail)
    from scripts.run_loan_compliance import main

    assert main(["preflight", "--strict", "--bundle", str(tmp_path)]) == 1


def test_counterfactual_oracle_independent_of_interpreter(monkeypatch):
    def fail(*args):
        raise AssertionError("Gold cannot call evaluator")

    monkeypatch.setattr(wf, "evaluate", fail)
    assert (
        len(
            list(
                cf.generate(
                    wf.compile_catalog(),
                    {"seed": "test", "families_per_rule_per_split": 1},
                )
            )
        )
        == 2
    )


def test_peer_identifier_preflight_excludes_public_prefix(tmp_path):
    path = tmp_path / "peer.jsonl"
    cli.write_rows(path, [{"benchmark_id": "ENT-1", "label": "ENTAILED"}])
    with pytest.raises(ValueError, match="uid"):
        cli.rescore(Path(tmp_path), Path(tmp_path), "dev", cli.lines(path))


def test_integrity_recomputes_metrics_even_when_rehashed(tmp_path, monkeypatch):
    from scripts.fetch_loan_benchmark import CACHE, FILES

    if not all((CACHE / Path(name).name).exists() for name in FILES):
        pytest.skip("Requires public benchmark in download cache")
    monkeypatch.setattr(cli, "LOCK", tmp_path / "lock.json")
    cli.freeze(cli.LOCK)
    folder = tmp_path / "bundle"
    folder.mkdir()
    cli.prepare(folder)
    cli.replay(folder, "dev", None)
    run = folder / "dev"
    (run / "metrics.json").write_text("{}", encoding="utf8")
    m = cli.read(run / "manifest.json")
    m["files_sha256"]["metrics.json"] = cli.digest(run / "metrics.json")
    (run / "manifest.json").write_text(cf.encode(m), encoding="utf8")
    with pytest.raises(ValueError, match="metrics differ"):
        cli.verify_run(folder, "dev")


def test_invalid_row_checksum_or_forged_screen(tmp_path, monkeypatch):
    import pandas as pd

    monkeypatch.setattr(cli, "LOCK", tmp_path / "test.json")
    cli.dump(cli.LOCK, {"test": True})
    log = tmp_path / "demo.parquet"
    pd.DataFrame(
        [{wf.CASE: "c", wf.ACT: "A_Concept", wf.TIME: "2016-01-01T00:00:00Z"}]
    ).to_parquet(log)
    out = tmp_path / "run"
    cli.screen(log, out, True)
    cli.verify_screen(out)
    meta = cli.read(out / "manifest.json")
    meta["exploratory"] = "false"
    (out / "manifest.json").write_text(cf.encode(meta))
    with pytest.raises(ValueError):
        cli.verify_screen(out)
    meta["exploratory"] = True
    (out / "coverage.json").write_text("{}")
    meta["files_sha256"]["coverage.json"] = cli.digest(out / "coverage.json")
    (out / "manifest.json").write_text(cf.encode(meta))
    with pytest.raises(ValueError, match="totals"):
        cli.verify_screen(out)


def test_retrieval_top_k_does_not_authorize_wrong_offer():
    from qa.test_loan_preflight import single_offer_graph
    from src.evaluation.loan_retrieval import SCENARIOS, study

    graph = single_offer_graph()
    nodes = graph["nodes"]
    for i in range(1, 4):
        owner = f"d{i}"
        nodes[f"offer:{owner}"] = {"label": "Offer", "offer_id": owner}
        nodes[f"event:{owner}"] = dict(
            nodes["event:e1"],
            raw_offer_id=owner,
            event_id=owner,
            timestamp=f"2016-01-01T00:00:0{i}+00:00",
        )
    result = study([graph], 12, True, [{"activity": "O_Create Offer", "cosine": 0.8}])
    scenarios = result["scenarios"]
    assert set(scenarios) == set(SCENARIOS) == {f"E{i}" for i in range(12)}
    base = scenarios["E0"]["all"]
    assert set(base) == {"application", "sql", "graph", "neural_graph"}
    assert scenarios["E11"]["all"] == base
    assert base["graph"]["correct"] == base["sql"]["correct"] == 1
    assert base["neural_graph"]["retrieved"] == 0
    assert base["neural_graph"]["abstained"] == 1
    assert base["application"]["cross_offer"] == 3
    assert scenarios["E9"]["all"]["application"]["cross_offer"] == 7
    assert all(
        not m["retrieved"] and m["abstained"] == 1
        for m in scenarios["E8"]["all"].values()
    )


def test_missing_id_and_lifecycle_quality():
    import pandas as pd

    from src.evaluation import loan_compliance as loan

    frame = pd.DataFrame(
        [
            [
                "c",
                "x",
                "O_Create Offer",
                pd.Timestamp("2016-04-01T01:00:00.000000001Z"),
                "   ",
                " COMPLETE ",
            ],
            [
                "c",
                "x",
                "O_Accepted",
                pd.Timestamp("2016-04-01T01:01:00Z"),
                "a",
                " N/A ",
            ],
        ],
        columns=loan.COLUMNS,
    )
    graph = next(loan.iter_evidence_graphs(frame, {}, {}))
    first = graph["nodes"]["event-row:0"]
    assert first["event_id"] is None and first["lifecycle"] == "complete"
    assert not graph["nodes"]["event:a"]["quality"]["lifecycle_known"]
    window = graph["nodes"]["case"]["observation_window"]
    assert (
        window["first_record"] == first["timestamp"]
        and not window["complete_history_inferred"]
    )
    with pytest.raises(ValueError):
        list(
            loan.iter_evidence_graphs(
                frame, {}, {("c", "None"): {"offer": "x", "basis": "bad link"}}
            )
        )


def test_pilot_without_integrity_file_cannot_downgrade(tmp_path):
    import pandas as pd

    from qa.test_loan_preflight import invoke, legal_sample
    from src.evaluation import loan_compliance as loan

    log, _ = legal_sample(tmp_path)
    data = pd.read_parquet(log)
    more = data.copy()
    more[loan.CASE] = "another"
    pd.concat([data, more], ignore_index=True).to_parquet(log)
    base = [
        "annotation",
        "--kg",
        wf.POLICY,
        "--events",
        log,
        "--size",
        1,
        "--clauses",
        "Art8(1)",
    ]
    pilot = tmp_path / "pilot"
    invoke(*base, "--out", pilot)
    args = [*base, "--exclude-protocol", pilot / "protocol.json"]
    invoke(*args, "--out", tmp_path / "second")
    assert (
        cli.read(pilot / "protocol.json")["selected_case_ids"]
        != cli.read(tmp_path / "second/protocol.json")["selected_case_ids"]
    )
    (pilot / "integrity.json").unlink()
    with pytest.raises(ValueError, match="protocol changed"):
        invoke(*args, "--out", tmp_path / "third")


def test_retrieval_rejects_rehashed_invalid_encoder_ranking(tmp_path):
    from qa.test_loan_preflight import invoke, legal_sample
    from src.kg import loan_encoder

    _, candidate = legal_sample(tmp_path)
    path = candidate.parent / "knowledge.json"
    knowledge = cli.read(path)
    knowledge["encoder"] = {
        "model": loan_encoder.MODEL,
        "revision": loan_encoder.REVISION,
        "sha256": loan_encoder.FILES,
    }
    knowledge["creation_ranking"] = [
        {"activity": a, "cosine": 0.5} for a in cli.read(wf.POLICY)["activities"]
    ]
    knowledge["creation_ranking"][0].pop("cosine")
    path.write_text(cf.encode(knowledge), encoding="utf8")
    manifest = path.with_suffix(".json.manifest.json")
    manifest.write_text(
        cf.encode({**cli.read(manifest), "output_sha256": cli.digest(path)}),
        encoding="utf8",
    )
    with pytest.raises(ValueError, match="MiniLM"):
        invoke(
            "retrieval",
            "--context-graph",
            candidate.parent / "context.jsonl",
            "--knowledge",
            path,
            "--out",
            tmp_path / "result.json",
        )


def test_d3_separates_finite_and_open_decisions(tmp_path):
    import pandas as pd

    graph = wf.compile_catalog()
    frame = pd.DataFrame(
        [{wf.CASE: "demo", wf.ACT: "O_Created", wf.TIME: "2016-01-01T12:00:00Z"}]
    )
    path = tmp_path / "rows.jsonl"
    cli.write_rows(path, cli.screen_rows(frame, graph))
    coverage = cli.summarize_screen(path, graph)
    for channel in wf.CHANNELS:
        assert coverage["active_applications"][channel] == 1
        assert coverage["open_world_decided_applications"][channel] == 0
        assert coverage["open_world_applications_with_alert"][channel] == 0
