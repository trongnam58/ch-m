"""Opt-in diagnostics of frozen v3.3. Development and synthetic records only.

Run python -m pytest qa/audit_loan_v33_postlock.py -q -s --tb=short.
A red diagnostic can be a design limitation, not necessarily a production failure.
The default suite, sealed source, model and releases are left untouched.
"""

import csv
import runpy
from argparse import Namespace
from collections import Counter
from contextlib import redirect_stdout
from io import StringIO
from itertools import combinations_with_replacement, product

import pandas as pd
import pytest

from src.loan_v3 import common, d4
from src.loan_v32 import limits as lim
from src.loan_v33 import acquisition as acq
from src.loan_v33 import benchmark, dataset, evidence, human, release, study, workflow

helpers = runpy.run_path(str(common.ROOT / "tests/test_v33_integration.py"))
A, X, frame, fill, record = (helpers[k] for k in ("A", "X", "frame", "fill", "record"))
R, B, S, CX, CY = lim.ACTIONS
ranks = {"create": {d4.CREATE: 1.0}, "support": {d4.RETURN: 1.0}}


def documents():
    world = lim.World("x", "700", "0", frozenset(lim.ACTIONS))
    return {k: world.reply(k) for k in lim.ACTIONS}


def replies(docs, *actions):
    return [{"request": k, "document": docs[k]} for k in actions]


@pytest.mark.parametrize("price", [None, 2])
def test_ledger_survives_cutoff_change(price):
    rows = [dict(lim.VIEW[0], time=None, score="700"), dict(lim.VIEW[-1], offer_id="x")]
    docs = {CX: dict(documents()[CX], time="2016-01-04T00:00:00Z")}
    errors = {}
    for policy in ("manual", "adaptive", "fixed", "fixed_return", "checklist"):
        try:
            result = acq.session(
                rows,
                replies(docs, CX) if policy == "manual" else docs,
                4,
                policy,
                costs={CX: price} if price else None,
            )
        except (KeyError, ValueError) as exc:
            errors[policy] = repr(exc)
            continue
        assert result["stop"] != "resolved"
        assert (
            result["cost"] == sum(t["cost"] for t in result["history"]) == (price or 1)
        )
    print("Ledger", price, errors)
    assert not errors


@pytest.mark.parametrize("missing_receipt", [True, False])
def test_any_provable_crosscheck_conflict(missing_receipt):
    docs = documents()
    rows = [dict(lim.VIEW[0], score="700"), dict(lim.VIEW[-1], offer_id="x")]
    if missing_receipt:
        docs[R] = None
        docs[S]["offer_id"] = "y"
        actions = (R, B, S)
    else:
        docs[R]["offer_id"] = "y"
        actions = (R,)
    manual = acq.session(
        rows, replies(docs, *actions), len(actions), "manual", require_crosscheck=True
    )
    auto = acq.session(rows, docs, len(actions), require_crosscheck=True)
    print(
        "crosscheck",
        missing_receipt,
        auto["stop"],
        auto["cost"],
        manual["stop"],
        manual["cost"],
    )
    assert manual["stop"] == "conflict"
    assert auto["stop"] == manual["stop"]


def test_minimax_cannot_see_future():
    docs = documents()
    docs[S] = None
    future = d4.record(d4.CREATE, "2016-01-05T00:00:00Z", "1")
    results = [
        acq.session(rows, docs, 3, alternatives=True, model="independent", seed="trial")
        for rows in (lim.VIEW, [*lim.VIEW, future])
    ]
    print(
        "Future row",
        [(r["allocation"]["first"], r["stop"], r["cost"]) for r in results],
    )
    assert results[0]["available"] == results[1]["available"]
    assert (
        results[0]["allocation"] == results[1]["allocation"]
        and results[0]["stop"] == results[1]["stop"]
    )


def test_pending_bridge_time_is_not_ignored():
    docs = documents()
    docs[B]["time"] = "2016-01-04T00:00:00Z"
    rows = [dict(lim.VIEW[0], score="700"), lim.VIEW[-1]]
    a, b = [
        acq.session(rows, replies(docs, B, k), 2, "manual", alternatives=True)
        for k in (R, S)
    ]
    print("Bridge changing time", a["stop"], b["stop"], a["proof"]["gaps"])
    assert b["stop"] == "conflict"
    assert a["stop"] != "resolved" or "unverified_bridge_time" in a["proof"]["gaps"]


def test_unscoped_creation_is_not_counterevidence():
    rows = [
        dict(lim.VIEW[0], event_id="e", source="A", version="1", offer_id="x"),
        dict(
            lim.VIEW[1], event_id="e", source="B", version="1", offer_id="y", score="0"
        ),
        dict(lim.VIEW[-1], source="A", version="1", offer_id="x"),
    ]
    key = "creation/e"
    docs = {key: dict(documents()[CX], event_id="e")}
    auto = acq.session(rows, docs, 1)
    if key not in auto["available"]:
        return
    try:
        out = acq.session(rows, replies(docs, key), 1, "manual")
    except ValueError as err:
        assert "scope" in str(err).lower()
        return
    print("Shared ID", auto["stop"], out["stop"], out["proof"]["gaps"])
    assert out["stop"] not in ("conflict", "resolved")


def test_ordinary_review_control():
    docs = documents()
    run = acq.session(lim.VIEW, docs, 2)
    assert (
        run["cost"] == 2
        and run["stop"] == "resolved"
        and run["proof"]["confirmed"] == "x"
    )


def raw_case(events):
    return human.project({"events": events, "case_id": "demo"})[0]


@pytest.mark.parametrize(
    "change",
    [
        {"source": "B", "offer_id": "y"},
        {"version": "2", "offer_id": "y"},
        {"offer_id": None},
    ],
)
def test_scoped_acceptance_alignment(change):
    create = dict(X, source="A", version="1")
    accept = dict(A, source="A", version="1")
    raw = raw_case([create, accept, dict(accept, **change)])
    (i,) = raw["triggers"]
    proof = human.assisted(raw)["assistance"][0]
    flags = study.problems(
        raw,
        i,
        {"answer": "conflict", "basis": "conflicting_owner", "supports": [[1, 2]]},
    )
    print("Acceptance", change, proof["status"], flags)
    assert proof["status"] != "CONFLICT" or not flags


def test_two_first_anchors_do_not_depend_on_lexical_order():
    def task(i, j):
        raw = raw_case(
            [
                X,
                record(d4.CREATE, 1, "c", "y", "0"),
                dict(A, event_id=i),
                dict(A, event_id=j, offer_id="y"),
            ]
        )
        return human.assisted(raw)["assistance"][0]["status"] if raw else "excluded"

    left, right = task("p", "q"), task("q", "p")
    print("Anchor tie", left, right)
    assert left == right


def test_implicit_link_must_be_cited():
    rows = [X, dict(X, offer_id=None, score="0"), dict(X, offer_id=None), A]
    issues = study.problems(
        {"events": rows},
        3,
        {"answer": "conflict", "basis": "conflicting_score", "supports": [[1, 2, 3]]},
    )
    cited = evidence.assess(rows[1:])[0]
    print("Removed sole link", issues, cited["status"], cited["gaps"])
    assert cited["status"] == "INSUFFICIENT"
    assert issues


def test_reference_consistency_grid():
    records = [
        dict(record(d4.CREATE, t, e, o, s), lifecycle=life, source=src, version="1")
        for e, o, s, (src, t, life) in product(
            ("x", "b", "a", None),
            ("x", "y", None),
            ("700", "0", None),
            (
                ("A", 1, "complete"),
                ("A", 2, "complete"),
                ("B", 1, "complete"),
                ("A", 1, ""),
            ),
        )
    ]
    accept = dict(A, source="A", version="1")
    tally = Counter()
    mismatch = Counter()
    for one, two in combinations_with_replacement(records, 2):
        rows = [one, two, accept]
        kg = evidence.assess(rows)[0]
        db = evidence.relational(rows)
        raw = raw_case(rows)
        projected = human.assisted(raw)["assistance"][0]
        assert kg["status"] == db["status"] == projected["status"]
        visible = [
            evidence.normalize(dict(r, offer_id=r["raw_offer_id"]))
            for r in raw["events"]
        ]
        _, gaps, contradictions, valid, _, _ = study._facts(visible, 2)
        ref = (
            "CONFLICT"
            if contradictions
            else "INSUFFICIENT"
            if gaps or not valid
            else next(iter(valid.values())).upper()
        )
        tally[kg["status"], ref] += 1
        if kg["status"] != ref:
            assert kg["status"] == "CONFLICT" and ref == "INSUFFICIENT"
            mismatch.update(g for g in kg["gaps"] if g.startswith("conflicting_"))
            assert gaps["missing_lifecycle"]
            assert not study.problems(
                raw,
                2,
                {
                    "answer": "uncertain",
                    "basis": "missing_lifecycle",
                    "supports": [sorted(gaps["missing_lifecycle"] | {2})],
                },
            )
    print("KG vs reference", tally, mismatch)
    assert tally.total() == 10440
    assert not any(k != v for k, v in tally)


def setup_review(tmp_path, rows):
    path = tmp_path / "cases.parquet"
    pd.concat([frame(str(i), rows) for i in range(4)]).to_parquet(path, index=False)
    root = tmp_path / "study"
    args = Namespace(
        queue=tmp_path / "run/review/queue.jsonl",
        out=root,
        study=root,
        reviewers=["r1", "r2"],
        references=["ref1", "ref2"],
        adjudicator="judge",
        budget_seconds=30,
        baseline="raw",
        seed="qa",
    )
    with redirect_stdout(StringIO()):
        workflow.workflow(Namespace(events=path, out=tmp_path / "run"))
        study.prepare(args)
    args.design_sha256 = common.read(root / "design.sha256")
    args.out = tmp_path / "score.json"
    return args, common.read(root / "design.json")


def reveal(args, design, gold, initial):
    root = args.study
    for key in design["reference_packets"]:
        fill(root / key, gold)
    with redirect_stdout(StringIO()):
        study.adjudicate(args)
        study.seal(args)
        args.gold_sha256 = common.read(root / "gold.sha256")
        for key in design["packets"]:
            fill(root / key, initial)
        study.reveal(args)
    args.allocation_sha256 = common.read(root / "second/allocation.sha256")


def test_duplicate_keeps_offer_stratum(tmp_path):
    _, design = setup_review(tmp_path, [X, dict(X, offer_id=None), A])
    print("Claimed multi-offer applications", len(design["multiple_offers"]))
    assert not design["multiple_offers"]


def test_second_pass_refuses_first_form(tmp_path):
    args, design = setup_review(tmp_path, [X, A])
    gold = ("positive", "verified_creation", "0 1")
    reveal(args, design, gold, gold)
    for key in design["packets"]:
        (args.study / "second" / key / "answers.csv").write_bytes(
            (args.study / key / "answers.csv").read_bytes()
        )
    try:
        study.score(args)
    except ValueError:
        return
    out = common.read(args.out)
    print("Reused first pass", out["arms"]["assisted"]["resolved_applications"])
    pytest.fail("The first-pass CSV is accepted as the second pass")


def test_separate_timeouts_from_reliance(tmp_path):
    args, design = setup_review(tmp_path, [X, A])
    gold = ("positive", "verified_creation", "0 1")
    reveal(args, design, gold, ("zero", "verified_creation", "0 1"))
    for key in design["packets"]:
        folder = args.study / "second" / key
        fill(folder, gold, "15")
        p = folder / "answers.csv"
        with p.open(encoding="utf-8-sig", newline="") as f:
            reader = csv.DictReader(f)
            values = list(reader)
            fields = reader.fieldnames
        for k in ("answer", "basis", "evidence_rows", "seconds"):
            values[1][k] = ""
        with p.open("w", encoding="utf-8-sig", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=fields)
            writer.writeheader()
            writer.writerows(values)
    study.score(args)
    out = common.read(args.out)
    advice = out["label_reliance"]
    answered = [
        p["assisted"]["results"][0]
        for p in out["cases"].values()
        if p["assisted"]["results"][0]["answer"] != "timeout"
    ]
    print(
        "Reported vs answered",
        advice,
        len(answered),
        sum(r["correct"] for r in answered),
    )
    assert len(answered) == 2 and all(r["correct"] for r in answered)
    assert (
        advice["correct_advice_opportunities"] == 2
        or advice.get("answered_correct_advice_opportunities") == 2
    )


def test_accept_independent_alternative_after_adjudication(tmp_path):
    args, design = setup_review(tmp_path, [X, dict(X, event_id="c"), A])
    gold = ("positive", "verified_creation", "0 2")
    alternative = ("positive", "verified_creation", "1 2")
    reveal(args, design, gold, gold)
    for key in design["packets"]:
        fill(args.study / "second" / key, alternative)
    study.score(args)
    result = common.read(args.out)
    if result["pending_blind_review"]:
        fill(args.out.parent / result["pending_blind_review"]["directory"], alternative)
        args.out = tmp_path / "again.json"
        study.score(args)
        result = common.read(args.out)
    arm = result["arms"]["assisted"]
    print(
        "After pending review",
        arm["pending_evidence_reviews"],
        arm["resolved_applications"],
    )
    assert arm["pending_evidence_reviews"] == 0 and arm["resolved_applications"] == 4


def test_incomplete_citation_through_score(tmp_path):
    args, design = setup_review(
        tmp_path, [X, dict(X, offer_id=None, score="0"), dict(X, offer_id=None), A]
    )
    raw = common.lines(args.study / "reference_1/evidence.jsonl")[0]
    ids = [str(i) for i, e in enumerate(raw["events"]) if not e["raw_offer_id"]]
    submitted = ("conflict", "conflicting_score", " ".join(ids + ["3"]))
    gold = ("conflict", "conflicting_score", "0 1 2 3")
    reveal(args, design, gold, gold)
    for key in design["packets"]:
        fill(args.study / "second" / key, submitted)
    study.score(args)
    arm = common.read(args.out)["arms"]["assisted"]
    print("Missing linkage credited", arm["correct_referral_applications"])
    assert not arm["correct_referral_applications"]


def ranking_trial(i, j):
    rows = [
        record(d4.CREATE, 1, "x", None, "700"),
        record(d4.CREATE, 1, "y", None, "0"),
        record(d4.RETURN, 2, i, "x"),
        record(d4.RETURN, 2, j, "y"),
        A,
    ]
    items, _ = dataset.build(frame("one", rows))
    p = next(benchmark.predictions(items, ranks))
    item = items[0]
    stats = benchmark.score(items, [p], ranks=ranks)
    return (
        item,
        {
            k: (v["top1"], v["tied"])
            for k, v in stats["ranking"]["all"].items()
            if k in ("B5", "B6", "last_return", "B1", "latest")
        },
        {n: r["stop"] for n, r in p["policies"].items()},
    )


def test_order_baselines_respect_same_time_return():
    x, r, p = ranking_trial("p", "q")
    y, s, q = ranking_trial("q", "p")
    assert dataset.equivalent(
        dataset.view_graph(x["events"]), dataset.view_graph(y["events"])
    )
    print("Renaming returns", r, s, p["fixed_return"], q["fixed_return"])
    assert (
        r["last_return"] == s["last_return"] and p["fixed_return"] == q["fixed_return"]
    )


def test_order_baselines_respect_same_time_creation():
    outcomes = []
    for m, n in (("x", "y"), ("y", "x")):
        rows = [
            record(d4.CREATE, 1, m, None, "700"),
            record(d4.CREATE, 1, n, None, "0"),
            dict(A, offer_id=m),
        ]
        items, _ = dataset.build(frame("one", rows))
        entry = next(benchmark.predictions(items, ranks))
        stats = benchmark.score(items, [entry], ranks=ranks)
        outcomes.append(
            [stats["ranking"]["all"][k]["top1"] for k in ("B1", "B5", "B6", "latest")]
        )
    print("Renaming creates B1 B5 B6 latest", outcomes)
    assert outcomes[0] == outcomes[1]


def test_dev_controls_and_return_ablation():
    items, _ = dataset.cohort(d4.DEV_LOG, "dev", [])
    frozen = common.read(release.BASE / "dev/results/rankings.json")
    queue = common.lines(release.BASE / "sample/review/queue.jsonl")
    tally = Counter()
    for case in queue:
        events = case["events"]
        tally["multi_accept"] += sum(e["activity"] == d4.ACCEPT for e in events) > 1
        tally["missing_time"] += any(not e["time"] for e in events)
        raw, _ = human.project(case)
        if not raw:
            continue
        tally["raw"] += 1
        for activity in (d4.CREATE, d4.RETURN, d4.ACCEPT):
            related = [e for e in raw["events"] if e["activity"] == activity]
            tally["same_activity_time"] += len({e["time"] for e in related}) < len(
                related
            )
            tally["missing_lifecycle"] += sum(not e["lifecycle"] for e in related)
            tally["reused_event_id"] += len({e["event_id"] for e in related}) < len(
                related
            )
        p = human.assisted(raw)["assistance"][0]
        answer = {
            "answer": p["status"].lower(),
            "basis": "verified_creation",
            "supports": [[int(x.split(":")[1]) for x in p["witnesses"]]],
        }
        tally["reference_issues"] += bool(
            study.problems(raw, raw["triggers"][0], answer)
        )
    print("Queue", len(queue), tally)
    assert tally["raw"] == len(items) == 64 and not tally["reference_issues"]
    for mode in ("all", "no_return", "no_offer_links"):
        hits = Counter()
        for item in items:
            v = dataset.blind(item["events"])
            if sum(e["activity"] == d4.CREATE for e in v) <= 1:
                continue
            if mode == "no_return":
                v = [e for e in v if e["activity"] != d4.RETURN]
            if mode == "no_offer_links":
                v = [dict(e, offer_id=None) for e in v]
            pred = benchmark.predict_one(v, frozen)
            hits["n"] += 1
            top = {}
            for m in ("B1", "B5", "B6", "latest", "last_return"):
                p = pred[m]
                top[m] = benchmark.ranking_hit(
                    p["candidates"], item["owner"], p.get("top_tied", False)
                )["top1"]
                hits[m] += top[m]
                hits[m + "_proposed"] += bool(p["candidates"])
            hits["B6_wins"] += int(top["B6"] and not top["B5"])
            hits["B5_wins"] += int(top["B5"] and not top["B6"])
        print(mode, hits)
        assert hits["n"] == 14
