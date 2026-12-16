"""Independent pre-experiment checks for the frozen loan checker.

Run explicitly with python -m pytest qa/test_loan_preflight.py -q --tb=short.
The assertions describe desired behavior. No xfails or access to private holdout.
Tests using the development fixture need the locally prepared public bundle.
"""

import csv
import json
from collections import Counter
from pathlib import Path

import pandas as pd
import pytest

from scripts import loan_benchmark as cli
from scripts import study_loan_offer_review as review
from scripts.run_loan_compliance import DEFAULT_MAP, main
from src.evaluation import loan_benchmark as bench
from src.evaluation import loan_compliance as loan
from src.evaluation import loan_retrieval
from src.kg import loan_workflow as wf

DEV = cli.DEFAULT_BUNDLE
GRAPH = wf.compile_catalog()
CONTROLS = wf.plans(GRAPH)
PRIMARY = wf.CHANNELS[0]


def invoke(*args):
    main(list(map(str, args)))


def event(name, time="2016-01-01T00:00:00Z", **fields):
    return {wf.ACT: name, wf.TIME: time, **fields}


def verdict(key, *events):
    return wf.evaluate(wf.Application(events), CONTROLS[key], PRIMARY)


@pytest.fixture(scope="module")
def development():
    if not DEV.is_dir():
        pytest.skip("Prepare the public dev bundle first")
    cli.verify_bundle(DEV, cli.check_lock())
    cli.verify_run(DEV, "dev")
    return cli.lines(DEV / "dev.blind.jsonl"), cli.lines(
        DEV / "dev.workflow_gold.jsonl"
    )


def test_dev_replay_from_permuted_anonymous_inputs(development):
    blind, gold = development
    assert len(blind) == len(gold) == 150
    assert all(set(row) == {"uid", "events", "predicate"} for row in blind)
    replay = list(bench.predict(reversed(blind), GRAPH))
    assert replay[::-1] == cli.lines(DEV / "dev/predictions.jsonl")
    scores = bench.score(gold, replay)
    assert scores["all"] == cli.read(DEV / "dev/metrics.json")["all"]


def test_change_in_git_line_endings_preserves_identity(
    development, tmp_path, monkeypatch
):
    alternate = tmp_path / "lock.json"
    alternate.write_bytes(
        cli.LOCK.read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")
    )
    if cli.digest(alternate) == cli.digest(cli.LOCK):
        alternate.write_bytes(alternate.read_bytes().replace(b"\r\n", b"\n"))
    monkeypatch.setattr(cli, "LOCK", alternate)
    cli.check_lock()
    cli.verify_run(DEV, "dev")


def test_local_neural_ranking_does_not_authorize_legal_decisions(development, tmp_path):
    encoder = cli.ROOT / "results/loan/encoder"
    if not cli.ARCHIVE_LOG.exists() or not encoder.exists():
        pytest.skip("Optional local Parquet and MiniLM resources required")
    _, gold = development
    ids = sorted(r["case_id"] for r in gold if r["origin"] == "real")
    df = pd.read_parquet(cli.ARCHIVE_LOG, filters=[(wf.CASE, "in", ids)])
    assert set(df[wf.CASE]) == set(ids)
    log = tmp_path / "dev.parquet"
    df.to_parquet(log, index=False)
    runs = []
    for mode, options in (("offline", []), ("neural", ["--encoder", encoder])):
        folder = tmp_path / mode
        invoke("experiment", "--events", log, "--stress", *options, "--out", folder)
        candidate = folder / "expert.jsonl"
        invoke(
            "case",
            "--case-id",
            ids[0],
            "--candidate",
            candidate,
            "--out",
            tmp_path / (mode + ".html"),
        )
        rows = cli.lines(candidate)
        runs.append(
            {
                (r["case_id"], r["offer_id"], r["clause"]): (r["status"], r["reason"])
                for r in rows
            }
        )
        assert len(runs[-1]) == len(rows) == 1008
        assert {v[0] for v in runs[-1].values()} == {"REVIEW"}
        assert Counter(r["reason"] for r in rows) == {
            "missing_evidence_channel": 672,
            "unconfirmed_evidence_semantics": 168,
            "right_requires_documentary_review": 168,
        }
        scenarios = cli.read(folder / "retrieval.json")["scenarios"]
        assert set(scenarios) == {f"E{i}" for i in range(12)}
        if mode == "neural":
            assert "neural_graph" in scenarios["E0"]["all"]
            hybrid = scenarios["E0"]["all"]["neural_graph"]
            assert (
                hybrid["queries"] == 64
                and 0 < hybrid["correct"] <= 64
                and hybrid["cross_offer"] == 0
            )
        assert scenarios["E0"]["all"]["graph"]["correct"] == 64
    assert runs[0] == runs[1]


def test_public_ids_are_not_a_valid_blind_comparator(development):
    # A negative control: these "predictions" use no trace and no predicate.
    _, gold = development
    by_prefix = {"BAS": "BASELESS", "CON": "CONTRADICTED", "ENT": "ENTAILED"}
    peer = [
        {"benchmark_id": r["benchmark_id"], "label": by_prefix[r["benchmark_id"][:3]]}
        for r in gold
    ]
    local = cli.lines(DEV / "dev/predictions.jsonl")
    try:
        result = bench.score(gold, local, peer)
    except ValueError:
        return
    assert result.get("peer_blinding") == "nonblind", (
        f"Public ID prefix alone reaches {result['all']['external']['accuracy']:.1%}. "
        "Reserve uid for blind comparison or mark this import nonblind."
    )


def test_refusal_cannot_be_inferred_from_catalog_membership_alone(development):
    blind, gold = development
    approved = {r.signature() for r in CONTROLS.values()}
    outside = {
        r["uid"] for r in blind if wf.Rule(**r["predicate"]).signature() not in approved
    }
    refusals = {r["uid"] for r in gold if r["workflow_label"] == "BASELESS"}
    # D1 is an immutable negative control. Its confound must remain visible.
    assert outside == refusals and len(refusals) == 50
    # The new claim is tested on D2, never by changing D1 labels.
    blind = cli.lines(DEV / "dev.d2_blind.jsonl")
    targets = {
        r["uid"]: r["workflow_label"] for r in cli.lines(DEV / "dev.d2_gold.jsonl")
    }
    observed = {k: set() for k in approved}
    for item in blind:
        observed[wf.Rule(**item["predicate"]).signature()].add(targets[item["uid"]])
    assert len(observed) == 22 and all(
        labels == set(wf.LABELS) for labels in observed.values()
    )


def test_repaired_evidence_changes_answer_for_same_predicate():
    rule = wf.plans(GRAPH, "evidence_probes")["duration"]
    allowed = {rule.signature(): rule}
    labels = [
        wf.paired(wf.Application([event(rule.a, NumberOfTerms=value)]), rule, allowed)[
            PRIMARY
        ]["label"]
        for value in (None, 0, 12)
    ]
    assert labels == ["BASELESS", "CONTRADICTED", "ENTAILED"]


def test_bundle_with_empty_file_list_cannot_pass(tmp_path, monkeypatch):
    lock = tmp_path / "broken-lock.json"
    cli.dump(lock, {**cli.stamp(), "bundle_sha256": {}})
    monkeypatch.setattr(cli, "LOCK", lock)
    with pytest.raises((ValueError, FileNotFoundError)):
        cli.verify_bundle(tmp_path / "not-created", cli.check_lock())


def test_impossible_active_refusal_not_counted():
    refusal = {**wf.refusal("VALUE_UNAVAILABLE"), "active": True}
    prediction = {"uid": "u", **{k: refusal for k in (*wf.CHANNELS, bench.ABLATION)}}
    label = {
        "uid": "u",
        "domain": bench.GOLD,
        "workflow_label": "BASELESS",
        "origin": "controlled",
        "stratum": "test",
        "rule_id": "fake",
    }
    try:
        result = bench.score([label], [prediction])["all"][PRIMARY]
    except ValueError:
        return
    assert result["active_coverage"] <= result["decision_coverage"]


def test_boundary_rejects_one_nanosecond_late():
    rule = CONTROLS["R15"]
    actual = verdict(
        "R15", event(rule.a), event(rule.b, "2016-01-15T00:00:00.000000001Z")
    )
    assert actual["label"] == "CONTRADICTED"


def test_chronology_precedes_row_order_within_microsecond():
    rule = CONTROLS["R01"]
    actual = verdict(
        "R01",
        event(rule.b, "2016-01-01T00:00:00.000000002Z"),
        event(rule.a, "2016-01-01T00:00:00.000000001Z"),
    )
    assert actual["label"] == "ENTAILED"


def test_blank_application_cannot_join_events(tmp_path):
    log = tmp_path / "missing.parquet"
    pd.DataFrame(
        [event(a, **{wf.CASE: "  "}) for a in ("A_Create Application", "A_Concept")]
    ).to_parquet(log)
    with pytest.raises(ValueError):
        cli.screen(log, tmp_path / "run", exploratory=True)


def test_blank_guard_not_vacuously_satisfied():
    result = verdict(
        "R13", event("A_Create Application", **{"case:ApplicationType": " "})
    )
    assert result["label"] == "BASELESS"


def test_untimed_existence_independent_of_unrelated_missing_time():
    result = verdict(
        "R21", event("O_Create Offer", MonthlyCost=12), event("W_Handle leads", None)
    )
    assert result["label"] == "ENTAILED"


def test_failed_observed_amount_has_witness():
    result = verdict("R21", event("O_Create Offer", MonthlyCost=0))
    assert result["label"] == "CONTRADICTED"
    assert result["witness_rows"] == [0]


def legal_sample(directory: Path, *, conflict=False, missing_lifecycle=False):
    # These approved roles are synthetic test inputs, never compliance mappings.
    mapping = cli.read(DEFAULT_MAP)
    activity = "O_Create Offer" if conflict else "W_Validate application"
    for role, name in (
        ("assessment_completed", activity),
        ("agreement_concluded", "O_Accepted"),
    ):
        mapping[role].update(
            activity=name, approved=True, complete_history=True, source="synthetic QA"
        )
    cli.dump(directory / "mapping.json", mapping)
    (directory / "scope.csv").write_text(
        "case_id,offer_id,clause,applicable,basis\nc,x,Art8(1),yes,synthetic QA\n",
        encoding="utf8",
    )
    rows = [
        [
            "c",
            "x",
            activity,
            pd.Timestamp("2016-01-01T00:00Z"),
            "y" if conflict else "e1",
            None if missing_lifecycle else "complete",
        ],
        ["c", "x", "O_Accepted", pd.Timestamp("2016-01-01T00:01Z"), "e2", "complete"],
    ]
    if conflict:
        rows.append(
            ["c", "y", "O_Created", pd.Timestamp("2016-01-01T00:02Z"), "e3", "complete"]
        )
    log = directory / "log.parquet"
    pd.DataFrame(rows, columns=loan.COLUMNS).to_parquet(log)
    run = directory / "run"
    invoke(
        "experiment",
        "--events",
        log,
        "--mapping",
        directory / "mapping.json",
        "--scope",
        directory / "scope.csv",
        "--clauses",
        "Art8(1)",
        "--out",
        run,
    )
    return log, run / "expert.jsonl"


@pytest.mark.parametrize("problem", ["conflict", "missing_lifecycle"])
def test_ambiguous_evidence_does_not_trigger_legal_decision(tmp_path, problem):
    _, result = legal_sample(tmp_path, **{problem: True})
    row = next(r for r in cli.lines(result) if r["offer_id"] == "x")
    assert row["status"] == "REVIEW", (problem, row["status"], row["reason"])


@pytest.mark.parametrize("issue", ["changed_evidence", "empty_protocol"])
def test_invalid_annotation_packet_rejected(tmp_path, issue):
    log, result = legal_sample(tmp_path)
    packet = tmp_path / "packet"
    invoke(
        "annotation",
        "--kg",
        wf.POLICY,
        "--events",
        log,
        "--size",
        1,
        "--clauses",
        "Art8(1)",
        "--out",
        packet,
    )
    labels = packet / "labels.csv"
    with labels.open(encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.DictReader(stream))
    rows[0].update(verdict="ORDER_SATISFIED", basis="QA fixture")

    def save_labels():
        with labels.open("w", encoding="utf8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)

    save_labels()
    opts = ["score", "--labels", labels, "--candidate", result]
    invoke(*opts, "--out", tmp_path / "control.json")
    assert cli.read(tmp_path / "control.json")["labelled"] == 1
    if issue == "changed_evidence":
        (packet / "evidence.jsonl").write_text(
            '{"case_id":"altered","events":[]}\n', encoding="utf8"
        )
    else:
        (packet / "protocol.json").write_text("{}", encoding="utf8")
        rows[0]["basis"] = ""
        save_labels()
    with pytest.raises(ValueError):
        invoke(*opts, "--out", tmp_path / "changed.json")


def test_nonexistent_evidence_id_rejected(tmp_path):
    _, result = legal_sample(tmp_path)
    peer = tmp_path / "human.jsonl"
    cli.write_rows(
        peer,
        [
            {
                "case_id": "c",
                "offer_id": "x",
                "clause": "Art8(1)",
                "role": "assessment_completed",
                "event_nodes": ["event:unknown"],
                "reviewer": "tester",
                "basis": "QA fixture",
            }
        ],
    )
    with pytest.raises(ValueError):
        invoke(
            "score-evidence",
            "--candidate",
            result,
            "--evidence-labels",
            peer,
            "--out",
            tmp_path / "metrics.json",
        )


def single_offer_graph():
    def row(activity, timestamp, eid):
        return {
            "label": "Event",
            "activity": activity,
            "lifecycle": "complete",
            "raw_offer_id": "x",
            "event_id": eid,
            "timestamp": timestamp,
            "raw_credit_score": "700",
        }

    return {
        "case_id": "c",
        "credit_screening_source": "raw_event_fields_v1",
        "nodes": {
            "offer:x": {"label": "Offer", "offer_id": "x"},
            "event:e1": row("O_Create Offer", "2016-01-01T00:00:00+00:00", "e1"),
            "event:e2": row("O_Accepted", "2016-01-01T00:01:00+00:00", "e2"),
        },
    }


def test_application_retrieval_survives_hidden_offer_id():
    graph = single_offer_graph()
    seed = next(
        i
        for i in range(1000)
        if loan_retrieval.perturb(
            {k: v for k, v in graph["nodes"].items() if v["label"] == "Event"},
            ["x"],
            "E1",
            i,
            "c",
        )["event:e2"]["raw_offer_id"]
        is None
    )
    studies = loan_retrieval.study([graph], seed, True)["scenarios"]
    assert studies["E0"]["all"]["application"]["evidence_recall"] == 1
    assert studies["E1"]["all"]["application"]["evidence_recall"] == 1


def test_study_counts_serialize_as_numbers():
    result = loan_retrieval.study([single_offer_graph()], 12, False)["scenarios"]["E0"][
        "all"
    ]["graph"]
    parsed = json.loads(json.dumps(result))
    for k in ("abstained", "wrong_signal", "missing_anchor"):
        assert type(parsed[k]) is int, (k, parsed[k])


def test_changed_reviewer_evidence_requires_revalidation(tmp_path):
    source = tmp_path / "audit"
    source.mkdir()
    hit = {
        "trigger": {"event_node": "event:e2"},
        "offer_screen": {"pattern": "positive_recorded"},
        "application_screen": {"pattern": "positive_recorded"},
    }
    review.write_csv(
        source / "credit_screening.csv",
        [
            {
                "case_id": "c",
                "offer_id": "x",
                "offers_in_application": "1",
                "accepted_at": "2016-01-01T00:01:00Z",
                "witnesses": json.dumps(hit),
            }
        ],
    )
    packet = tmp_path / "review"
    review.prepare(source, packet, 42)
    reference = review.read_csv(packet / "reference.csv")
    reference[0].update(reference="positive", basis="fixture")
    review.write_csv(packet / "reference.csv", reference)
    for reviewer in ("reviewer_1.csv", "reviewer_2.csv"):
        answers = review.read_csv(packet / reviewer)
        answers[0].update(answer="positive", basis="fixture", seconds="15")
        review.write_csv(packet / reviewer, answers)
    assert review.summarize(packet)["all"]["offer_screen"]["events"] == 1
    path = packet / "reviewer_1.csv"
    changed = review.read_csv(path)
    changed[0]["screening_evidence"] = "{}"
    review.write_csv(path, changed)
    with pytest.raises(ValueError):
        review.summarize(packet)
