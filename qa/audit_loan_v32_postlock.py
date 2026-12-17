"""Opt-in audit of the frozen v3.2 workflow. No official data or participants.

Run python -m pytest qa/audit_loan_v32_postlock.py -q -s --tb=short.
A failed criterion can be an observed defect or a limitation of study design.
Uses synthetic records and the existing development queue and results only.
"""

import runpy
from argparse import Namespace
from collections import Counter
from contextlib import redirect_stdout
from io import StringIO
from itertools import combinations_with_replacement, product
from pathlib import Path
from tempfile import TemporaryDirectory

import pandas as pd
import pytest

from src.loan_v3 import common, d4
from src.loan_v32 import acquisition as acq
from src.loan_v32 import (
    benchmark,
    dataset,
    evidence,
    human,
    release,
    sql,
    study,
    workflow,
)
from src.loan_v32 import limits as lim


def record(act, minute, eid, owner=None, score=None, life="complete"):
    return d4.record(
        act,
        f"2016-01-01T00:{minute:02d}:00Z" if minute is not None else None,
        eid,
        owner,
        score,
        life,
    )


def frame(name, rows):
    return pd.DataFrame(
        [
            {
                d4.CASE: name,
                d4.ACT: e["activity"],
                d4.LIFE: e["lifecycle"],
                d4.TIME: pd.Timestamp(e["time"]),
                "EventID": e["event_id"],
                "OfferID": e["offer_id"],
                "CreditScore": e["score"],
                "case:ApplicationType": "New credit",
                "source": e.get("source", "base"),
                "version": e.get("version", "1"),
            }
            for e in rows
        ]
    )


def run(tests):
    with TemporaryDirectory() as tmp:
        p = Path(tmp) / "test.parquet"
        pd.concat([frame(name, rows) for name, rows in tests.items()]).to_parquet(
            p, index=False
        )
        with redirect_stdout(StringIO()):
            workflow.workflow(Namespace(events=p, out=Path(tmp) / "run"))
        return {
            r["case_id"]: r for r in common.lines(Path(tmp) / "run/review/queue.jsonl")
        }


C = d4.CREATE
A = d4.ACCEPT
x = record(C, 1, "x", "x", "700")
a = record(A, 3, "a", "x")

fill = runpy.run_path(str(common.ROOT / "tests/test_v32_study.py"))["_fill"]


@pytest.mark.parametrize(
    "scenario,changed", tuple(product(("copy", "disagreement"), (False, True)))
)
def test_consistency_through_human_scoring(tmp_path, scenario, changed):
    """Preserve positive support despite a partial copy, and require counterevidence."""
    first = dict(x, event_id="b")
    if scenario == "copy":
        second = dict(first, offer_id=None if changed else "x")
    else:
        second = dict(first, event_id="c" if changed else "b", score="0")
    df = pd.concat([frame(k, [first, second, a]) for k in ("app1", "app2")])
    src = tmp_path / "fiction.parquet"
    df.to_parquet(src, index=False)
    root = tmp_path / "study"
    args = Namespace(
        queue=tmp_path / "run/review/queue.jsonl",
        out=root,
        reviewers=["r1", "r2"],
        references=["g1", "g2"],
        adjudicator="judge",
        budget_seconds=30,
        baseline="raw",
        seed="qa",
    )
    reader = (
        ("positive", "0 2", "verified_creation")
        if scenario == "copy"
        else ("conflict", "0 1 2", "conflicting_score")
    )
    gold = reader if scenario == "copy" else ("uncertain", "0 2", "ambiguous_identity")
    with redirect_stdout(StringIO()):
        workflow.workflow(Namespace(events=src, out=tmp_path / "run"))
        study.prepare(args)
        args.study = root
        args.out = tmp_path / "result.json"
        args.design_sha256 = common.read(root / "design.sha256")
        assistant = {
            case["assistance"][0]["status"] for case in common.lines(args.queue)
        }
        assert assistant == {reader[0].upper()}
        for group in ("reference_1", "reference_2"):
            fill(root / group, *gold)
        study.adjudicate(args)
        judge = root / "adjudication"
        disputes = len(common.read(judge / "disputes.json")["packet"]["questions"])
        if disputes:
            fill(judge, *reader)
        try:
            study.seal(args)
        except ValueError as exc:
            if (
                scenario != "copy"
                or not changed
                or "unresolved_evidence_gap" not in str(exc)
            ):
                raise
            fill(judge, "uncertain", "1 2", "ambiguous_identity")
            study.seal(args)
        args.gold_sha256 = common.read(root / "gold.sha256")
        for key in common.read(root / "design.json")["packets"]:
            fill(root / key, *reader)
        study.score(args)
        stats = common.read(args.out)["arms"]["assisted"]
    metric = (
        "resolved_applications"
        if scenario == "copy"
        else "correct_referral_applications"
    )
    print(
        scenario,
        changed,
        "disputes",
        disputes,
        metric,
        stats[metric],
        "unsafe",
        stats["unsafe_per_assigned"],
    )
    assert (stats[metric], stats["unsafe_per_assigned"]) == (2, 0)


@pytest.mark.parametrize("reuse", [False, True])
def test_independent_sources_in_parquet(reuse):
    left = dict(x, event_id="e", source="first")
    right = dict(
        x, event_id="e" if reuse else "f", source="second", offer_id="y", score="0"
    )
    rows = [left, right, dict(a, source="first")]
    assert evidence.assess(rows)[0]["status"] == "POSITIVE"
    q = run({"one": rows})["one"]
    print(
        "sources after workflow",
        [r.get("source") for r in q["events"]],
        q["assistance"][0]["status"],
    )
    assert q["assistance"][0]["status"] == "POSITIVE"


def test_scoped_reference():
    case, _ = human.project(
        {
            "case_id": "one",
            "events": [
                dict(x, event_id="e", source="first"),
                dict(x, event_id="e", offer_id="y", score="0", source="second"),
                dict(a, source="first"),
            ],
        }
    )
    assert human.assisted(case)["assistance"][0]["status"] == "POSITIVE"
    first = next(
        i
        for i, e in enumerate(case["events"])
        if e["source"] == "first" and e["activity"] == C
    )
    (anchor,) = case["triggers"]
    assert not study.problems(
        case,
        anchor,
        {
            "answer": "positive",
            "supports": [[first, anchor]],
            "basis": "verified_creation",
        },
    )


def test_undated_counterevidence_is_explicit():
    q = run({"one": [x, dict(x, score="0", time=None), a]})["one"]
    assert q["assistance"][0]["status"] == "CONFLICT"
    projected, _ = human.project(q)
    proof = human.assisted(projected)["assistance"][0]
    # Visibility may differ legitimately. A warning or an explicit out-of-scope flag
    # would distinguish this case from one in which there is no competing record.
    assert proof["status"] != "POSITIVE" or projected.get("undated_evidence_excluded")


def test_status_agreement_small_single_source():
    records = [
        record(C, 1, e, o, s)
        for e, o, s in product(
            ("x", "e", "a", None), (None, "x", "y"), ("700", "0", None)
        )
    ]
    variants = [
        a,
        dict(a, offer_id=None),
        dict(a, event_id=None),
        dict(a, time=None),
        dict(a, lifecycle=""),
    ]
    diff = Counter()
    for (one, two), accept in product(
        combinations_with_replacement(records, 2), variants
    ):
        rows = [one, two, accept]
        kg = evidence.assess(rows)[0]
        db = sql.check(rows)
        solved = kg["status"] in ("ZERO", "POSITIVE")
        diff.update(
            n=1,
            status=kg["status"] != db["status"],
            reachability=solved != (acq.minimum_reads(rows, {}, 0) == 0),
            witnesses=set(kg["witnesses"]) != set(db["witnesses"]),
        )
    print("Exhaustive slice", dict(diff))
    assert diff["n"] == 3330 and not diff["status"] and not diff["reachability"]


def test_same_contract_for_explanations():
    rows = [dict(x, offer_id=None), dict(x, offer_id="y"), a]
    k = evidence.assess(rows)[0]
    s = sql.check(rows)
    assert k["status"] == s["status"] == "CONFLICT"
    assert set(k["witnesses"]) == set(s["witnesses"])


@pytest.mark.parametrize("owner,other", [("x", "y"), ("y", "x")])
def test_crosscheck_reserves_reads_for_conflict(owner, other):
    rows = [dict(lim.VIEW[0], score="700"), lim.VIEW[-1]]
    w = lim.World("x", "700", "0", frozenset(lim.ACTIONS))
    docs = {k: w.reply(k) for k in (lim.R, lim.B, lim.S)}
    docs[lim.R]["offer_id"] = owner
    docs[lim.S]["offer_id"] = other
    auto = acq.session(rows, docs, 3, require_crosscheck=True)
    manual = acq.session(
        rows,
        [{"request": k, "document": v} for k, v in docs.items()],
        3,
        "manual",
        require_crosscheck=True,
    )
    assert manual["stop"] == "conflict"
    print(
        "Receipt",
        owner,
        "signed",
        other,
        auto["stop"],
        auto["cost"],
        auto["proof"]["requests"],
    )
    assert auto["stop"] == manual["stop"]


@pytest.mark.parametrize("later", [False, True])
def test_receipt_can_shrink_prefix(later):
    rows = [x, dict(a, time=None)]
    if later:
        rows.insert(1, record(C, 4, "z", "x", None))
    docs = {lim.R: {"event_id": "a", "offer_id": "x", "time": a["time"]}}
    manual = acq.session(
        rows, [{"request": lim.R, "document": docs[lim.R]}], 1, "manual"
    )
    assert manual["stop"] == "resolved" and acq.minimum_reads(rows, docs, 1) == 1
    auto = acq.session(rows, docs, 1)
    print(
        "Later event",
        later,
        "auto",
        auto["stop"],
        auto["minimum_planned_cost"],
        "reads",
        auto["cost"],
    )
    assert auto["stop"] == "resolved"


@pytest.mark.parametrize("ids", [("v", "w"), ("y", "x")])
def test_dedup_invariant_under_alias_renaming(ids):
    def df(case, i, j):
        return frame(
            case,
            [
                record(C, 1, i, None, "700"),
                record(C, 1, j, None, "0"),
                record(d4.RETURN, 2, "r", i),
                record(A, 3, "a", i),
            ],
        )

    source = df("first", "x", "y")
    items, _ = dataset.build(pd.concat([source, df("second", *ids)]))
    assert len(items) == 1


def test_public_profiles_report_deployed_policy():
    results = lim.source_groups()
    observed = [
        lim.compare(lim.special_cases((lim.R, k)), 3)["v32"] for k in (lim.B, lim.S)
    ]
    actual = {
        "solved": sum(v.solved for v in observed),
        "reads": sum(v.reads for v in observed),
    }
    print("Profile results", results, "deployed v3.2", actual)
    assert results.get("v32") == actual


def via_bridge(w):
    """Alternative B first. Fallback to R on failure. Uses only actual replies."""
    reader = lim.Reader(w, 3)
    bridge = reader.get(lim.B)
    reply = reader.get(lim.S if bridge else lim.R)
    if reply:
        reader.get("creation/" + reply["offer_id"])
    replay = acq.session(
        lim.VIEW,
        [{"request": k, "document": v} for k, v in reader.history.items()],
        3,
        "manual",
        alternatives=True,
    )
    solved = replay["stop"] == "resolved"
    assert solved == w.proved(reader.history)
    if solved:
        assert replay["proof"]["confirmed"] == w.owner
        assert replay["proof"]["status"] == ("POSITIVE" if w.owner == "x" else "ZERO")
    return int(solved), replay["cost"]


def test_availability_sensitivity():
    # 16 distinct cases, reweighted by 4^3 availability draws and two owners.
    # X and Y are always present. Receipt and each alternative have independent availability.
    lost = 0
    for r, b in product((1, 2, 3), repeat=2):
        worlds = tuple(
            lim.World(
                owner,
                "700",
                "0",
                frozenset(
                    [lim.X, lim.Y]
                    + [
                        k
                        for k, available in [
                            (lim.R, i < r),
                            (lim.B, j < b),
                            (lim.S, h < b),
                        ]
                        if available
                    ]
                ),
            )
            for owner in "xy"
            for i, j, h in product(range(4), repeat=3)
        )
        out = lim.panel_metrics(worlds, 3)
        policy = out["methods"]["v32"]
        alternative = tuple(
            sum(col) for col in zip(*(via_bridge(w) for w in worlds), strict=True)
        )
        optimum = out["online_optimum"]
        print(
            "Rates",
            r / 4,
            b / 4,
            "deployment",
            policy["solved"],
            policy["reads"],
            "bridge first",
            alternative,
            "DP",
            optimum,
        )
        assert max(policy["solved"], alternative[0]) == optimum["solved"]
        lost += alternative[0] > policy["solved"]
    assert not lost, "Receipt-first is suboptimal in some availability models"


def test_local_score_requires_rank_replay():
    f = frame("scoring", [x, a])
    items, _ = dataset.build(f)
    ranks = {"create": {C: 1.0}, "support": {d4.RETURN: 1.0}}
    rows = list(benchmark.predictions(items, ranks))
    assert not rows[0]["masked"]["B2"]["candidates"]
    rows[0]["masked"]["B2"]["candidates"] = [items[0]["owner"]]
    with pytest.raises(ValueError):
        benchmark.score(items, rows, ranks=ranks)
    try:
        result = benchmark.score(items, rows)
    except ValueError:
        return
    print(
        "Partial replay", result["full_replay_verified"], result["ranking"]["all"]["B2"]
    )
    assert not result["ranking"]["all"]["B2"]["top1"]


def test_dev_applicability_of_rank_methods():
    rows = common.lines(release.BASE / "dev/results/predictions.jsonl")
    coverage = {
        k: sum(bool(r["masked"][k]["candidates"]) for r in rows)
        for k in rows[0]["masked"]
    }
    print("Ranking coverage", coverage, "of", len(rows))
    print(
        "Different top1 B5/B6",
        sum(
            r["masked"]["B5"]["candidates"][:1] != r["masked"]["B6"]["candidates"][:1]
            for r in rows
        ),
    )
    assert all(coverage.values()), "Some ranking baselines never propose any candidate"


def test_dev_projection_control():
    q = common.lines(release.BASE / "sample/review/queue.jsonl")
    tally = Counter()
    for c in q:
        raw, _ = human.project(c)
        if not raw:
            continue
        p = human.assisted(raw)["assistance"][0]
        if p["status"] not in ("POSITIVE", "ZERO"):
            tally[p["status"]] += 1
            continue
        answer = {
            "answer": p["status"].lower(),
            "basis": "verified_creation",
            "supports": [[int(x.split(":")[1]) for x in p["witnesses"]]],
        }
        assert not study.problems(raw, raw["triggers"][0], answer)
        tally[p["status"]] += 1
    print("Assisted suggestions passing structural check", tally)
    print("Undated events", sum(not e["time"] for c in q for e in c["events"]))
    print(
        "Duplicate event IDs per case",
        sum(
            count > 1
            for c in q
            for count in Counter(
                e["event_id"] for e in c["events"] if e["event_id"]
            ).values()
        ),
    )
    assert len(q) == 125 and sum(tally.values()) == 64
