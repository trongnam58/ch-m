"""Opt-in adversarial probes on v3.1. No reserved inputs or real participants.

Run explicitly with python -m pytest qa/audit_loan_v31_postlock.py -q -s --tb=short.
A failed assertion is a reproduced issue or an unmet study-design criterion.
"""

import runpy
from collections import Counter
from copy import deepcopy
from decimal import Decimal
from itertools import product

import pandas as pd
import pytest

from scripts.run_loan_v31 import main
from src.loan_v3 import common, d4
from src.loan_v31 import acquisition, benchmark, dataset, evidence, release, study

core = runpy.run_path(str(common.ROOT / "tests/test_loan_v3_core.py"))
table, stamp = core["table"], core["stamp"]
edit = runpy.run_path(str(common.ROOT / "tests/test_loan_v3_human.py"))["edit"]
RANKS = {"create": {d4.CREATE: 1.0}, "support": {d4.RETURN: 1.0}}


def test_dev_reproduces_its_signals():
    rows = common.lines(release.BASE / "sample/review/queue.jsonl")
    assert len(rows) == 125
    assert all(evidence.assess(c["events"]) == c["assistance"] for c in rows)
    print(
        "Dev activity and lifecycle counts",
        Counter(
            (e["activity"], e["lifecycle"])
            for c in rows
            for e in c["events"]
            if e["activity"] in (d4.CREATE, d4.ACCEPT)
        ),
    )
    print(
        "Create rows with distinct nonempty OfferID and EventID",
        sum(
            e["activity"] == d4.CREATE
            and bool(e["offer_id"])
            and e["offer_id"] != e["event_id"]
            for c in rows
            for e in c["events"]
        ),
    )


def test_dev_design_has_exposure_to_alternative_decisions():
    rows = common.lines(release.BASE / "dev/results/predictions.jsonl")
    names = ("adaptive_sql", "checklist", "fixed_return", "fixed")
    same = {
        m: sum(r["policies"][m] == r["policies"]["adaptive"] for r in rows)
        for m in names
    }
    print("Full histories equal to adaptive", same, "n", len(rows))
    print(
        "Adaptive cost and stop",
        Counter(
            (p["cost"], p["stop"]) for r in rows for p in [r["policies"]["adaptive"]]
        ),
    )
    assert same["checklist"] < len(rows), (
        "No contrast between the two strategies on development cases"
    )


def layout(events):
    """Deliberately exploit row order alone to match creations to the accepted offer."""
    anchor = next(i for i, r in enumerate(events) if r["activity"] == d4.ACCEPT)
    first_state = next(r for r in events if r["activity"] == "O_Created")
    is_first = events[anchor]["offer_id"] == first_state["offer_id"]
    created = [i for i, r in enumerate(events) if r["activity"] == d4.CREATE]
    second = max(i for i in created if events[i]["time"] is not None)
    indices = [i for i in created if (i != second) == is_first]
    if len(indices) > 1:
        status = "CONFLICT"
    else:
        r = events[indices[0]]
        if r["time"] is None or r["score"] is None:
            status = "INSUFFICIENT"
        else:
            status = "POSITIVE" if Decimal(r["score"]) > 0 else "ZERO"
    return status, {f"row:{i}" for i in indices + [anchor]}


def cross(events):
    """Interleave both offers, keeping create before created before sent for each."""
    out = deepcopy(events)
    for e in out:
        if not e["time"]:
            continue
        minute = int(e["time"][14:16])
        minute = {1: 3, 2: 4, 3: 1, 4: 2}.get(minute, minute)
        e["time"] = f"2016-01-01T00:{minute:02d}:00Z"
    return sorted(out, key=lambda e: (e["time"] is None, e["time"]))


def verify_panels():
    ranks = common.read(common.BASE / "dev/results/rankings.json")
    total = Counter()
    for x, y, first, flaw, owner in product(
        (0, 700), (0, 700), "xy", ("clean", "time", "score", "both", "conflict"), "xy"
    ):
        es = benchmark._synthetic(x, y, first, owner, flaw)
        expected = "POSITIVE" if (x if owner == "x" else y) else "ZERO"
        if owner == "x" and flaw != "clean":
            expected = "CONFLICT" if flaw == "conflict" else "INSUFFICIENT"
        for mode, rows in (("orig", es), ("cross", cross(es))):
            anchor = next(e for e in rows if e["activity"] == d4.ACCEPT)
            oid = anchor["offer_id"]
            required = {
                f"row:{i}"
                for i, e in enumerate(rows)
                if e["activity"] == d4.ACCEPT
                or (e["activity"] == d4.CREATE and e["event_id"] == oid)
            }
            s, refs = layout(rows)
            total[mode, "order_status"] += s == expected
            total[mode, "order_exact"] += s == expected and refs == required
            p = benchmark.predict_one(rows, ranks)
            for name in ("B5", "B6", "sql_guard"):
                total[mode, name] += (
                    p[name]["confirmed"] == oid
                    and p[name]["status"] == expected
                    and (name == "sql_guard" or set(p[name]["witnesses"]) == required)
                )
    return total


@pytest.fixture(scope="module")
def panels():
    counts = verify_panels()
    print("Order diagnostic", dict(counts))
    return counts


def test_current_panel_discriminates_order_heuristic(panels):
    assert panels["orig", "order_exact"] < 80


def test_crossed_timing_discriminates_order_heuristic(panels):
    assert panels["cross", "order_exact"] == 0
    for name in ("B5", "B6", "sql_guard"):
        assert panels["orig", name] == panels["cross", name] == 80


def _started(index):
    frame = table()
    extra = frame.iloc[[index]].copy()
    extra[d4.LIFE] = "start"
    extra[d4.TIME] -= pd.Timedelta(seconds=30)
    return pd.concat([frame, extra])


def test_mask_all_lifecycle_rows_of_acceptance():
    frame = _started(6)
    if isinstance(dataset.extract(frame), str):
        return
    items, _ = dataset.build(frame)
    (item,) = items
    rows = dataset.blind(item["events"])
    (a,) = [
        e for e in rows if e["activity"] == d4.ACCEPT and e["lifecycle"] == "complete"
    ]
    revealed = [
        e["offer_id"] for e in rows if e["event_id"] == a["event_id"] and e["offer_id"]
    ]
    assert item["owner"] not in revealed, (
        "A start event discloses the masked acceptance owner"
    )


@pytest.mark.parametrize("index", [0, 6], ids=["creation", "acceptance"])
def test_recovery_respects_lifecycle(index):
    frame = _started(index)
    if isinstance(dataset.extract(frame), str):
        return
    items, _ = dataset.build(frame)
    (row,) = benchmark.predictions(items, RANKS)
    assert row["natural"]["B5"]["status"] == "ZERO"
    recovered = {k: row["policies"][k]["status"] for k in ("adaptive", "adaptive_sql")}
    assert recovered == {"adaptive": "ZERO", "adaptive_sql": "ZERO"}


def _records():
    return [
        d4.record(d4.CREATE, stamp(1), "e", "x", "700"),
        d4.record(d4.ACCEPT, stamp(3), "a", "x"),
    ]


def test_manual_one_read_is_possible_when_event_id_differs():
    source = _records()
    docs = acquisition.vault(source)
    view = deepcopy(source)
    view[0]["score"] = None
    manual = acquisition.session(
        view, [{"request": "creation/e", "document": docs["creation/e"]}], 1, "manual"
    )
    assert manual["stop"] == "resolved" and manual["proof"]["status"] == "POSITIVE"
    adaptive = acquisition.session(view, docs, 1)
    assert (adaptive["stop"], acquisition.minimum_reads(view, docs, 1)) == (
        "resolved",
        1,
    )


def test_explain_conflict_caused_by_start():
    source = _records()
    assert evidence.assess(source)[0]["status"] == "POSITIVE"
    source.append(d4.record("O_Created", stamp(2), "extra", "e", lifecycle="start"))
    value = evidence.assess(source)[0]
    assert value["status"] == "POSITIVE" or "row:2" in value["witnesses"]


def test_shared_id_in_two_activity_types():
    frame = table().iloc[[0, 6]].copy()
    source, _, _ = dataset.extract(frame)
    assert evidence.assess(source)[0]["status"] == "ZERO"
    # Keep all other fields identical and change only the acceptance EventID.
    frame.loc[6, "EventID"] = source[-1]["event_id"] = source[0]["event_id"]
    assert dataset.extract(frame) == "ambiguous_creation"
    assert evidence.assess(source)[0]["status"] not in ("POSITIVE", "ZERO")


def cli(*args):
    return main(list(map(str, args)))


@pytest.mark.parametrize(
    "left,right", [("tx", "tx"), ("tx", "other"), ([], []), (True, 1)]
)
def test_bridge_has_two_valid_transaction_ids(tmp_path, left, right, capsys):
    rows = [
        d4.record(d4.CREATE, stamp(1), "x", None, "700"),
        d4.record(d4.ACCEPT, stamp(3), "a", None),
    ]
    uid = common.key("query", rows)
    q = tmp_path / "q.json"
    a = tmp_path / "answers.json"
    out = tmp_path / "step.json"
    common.dump(q, {"events": rows, "uid": uid})
    common.dump(
        a,
        {
            "uid": uid,
            "answers": [
                {"request": "acceptance_record", "document": None},
                {
                    "request": "transaction_bridge",
                    "document": {"event_id": "a", "transaction_id": left},
                },
                {
                    "request": "signed_offer",
                    "document": {"offer_id": "x", "transaction_id": right},
                },
            ],
        },
    )
    status = cli(
        "review-step",
        "--query",
        q,
        "--answers",
        a,
        "--out",
        out,
        "--budget",
        3,
        "--alternatives",
    )
    capsys.readouterr()
    if status == 0:
        result = common.read(out)
        print("transaction ids", left, right, result["stop"], result["proof"]["status"])
        assert (result["stop"] == "resolved") == (left == right == "tx")
    else:
        assert not isinstance(left, str)


def test_scorer_cannot_count_an_empty_referral_as_solved():
    items, _ = dataset.build(table())
    (row,) = benchmark.predictions(items, RANKS)
    row["policies"]["adaptive"].update(cost=0, history=[], stop="refer")
    try:
        stats = benchmark.score(items, [row])["simulated_opening"]["adaptive"]
    except ValueError:
        return
    assert not stats["solved"] and stats["excess_on_solved"] >= 0, stats


def test_extreme_score_has_consistent_sign():
    f = table()
    f.loc[0, "CreditScore"] = "1e-500"
    if isinstance(dataset.extract(f), str):
        return
    items, _ = dataset.build(f)
    (row,) = benchmark.predictions(items, RANKS)
    assert row["natural"]["B5"]["status"] == row["natural"]["sql_guard"]["status"]


def test_missing_anchor_id_does_not_make_conflict_self_evident():
    events = [dict(e, raw_offer_id=e["offer_id"]) for e in _records()]
    events[-1]["event_id"] = None
    answer = {"answer": "conflict", "supports": [[1]], "basis": "trigger only"}
    assert study.problems({"events": events}, 1, answer), (
        "No second piece of conflicting evidence cited"
    )


@pytest.mark.parametrize(
    "mode", ["valid", "uncertain", "duration", "basis", "duplicate"]
)
def test_human_scoring(tmp_path, mode, capsys):
    frames = []
    for case in ("app_A", "app_B"):
        f = table(case).iloc[[0, 0 if mode == "duplicate" else 2, 6]].copy()
        f["CreditScore"] = ["700", "700" if mode == "duplicate" else "0", None]
        f["OfferID"] = ["x", "x" if mode == "duplicate" else "y", "x"]
        f["case:ApplicationType"] = "New credit"
        frames.append(f)
    p = tmp_path / "test.parquet"
    pd.concat(frames).to_parquet(p, index=False)
    assert cli("workflow", "--events", p, "--out", tmp_path / "run") == 0
    root = tmp_path / "study"
    assert (
        cli(
            "human-prepare",
            "--queue",
            tmp_path / "run/review/queue.jsonl",
            "--reviewers",
            "r1",
            "r2",
            "--references",
            "g1",
            "g2",
            "--adjudicator",
            "g3",
            "--out",
            root,
            "--budget-seconds",
            30,
        )
        == 0
    )
    args = ["--study", root, "--design-sha256", common.read(root / "design.sha256")]

    def fill(row, _):
        reader = "seconds" in row
        row.update(
            answer="positive", evidence_rows="0 2", basis="checked against original"
        )
        if reader:
            row.update(seconds="1__0__" if mode == "duration" else "10")
            if mode == "basis":
                row.update(basis="unknown")
            if mode == "duplicate":
                row.update(evidence_rows="1 2")
        elif mode == "uncertain":
            row.update(
                answer="uncertain", evidence_rows="2", basis="no creation located"
            )

    for key in ("reference_1", "reference_2"):
        edit(root / key, fill)
    assert cli("human-adjudicate", *args) == 0
    disputes = len(
        common.read(root / "adjudication/disputes.json")["packet"]["questions"]
    )
    if mode == "uncertain" and disputes == 2:
        return
    assert cli("human-seal", *args) == 0
    for key in common.read(root / "design.json")["packets"]:
        edit(root / key, fill)
    out = tmp_path / "result.json"
    result = cli(
        "human-score",
        *args,
        "--gold-sha256",
        common.read(root / "gold.sha256"),
        "--out",
        out,
    )
    capsys.readouterr()
    if mode in ("basis", "duration"):
        if result == 0:
            print(
                mode,
                "resolved",
                common.read(out)["arms"]["assisted"]["resolved_applications"],
            )
        assert result != 0, "Invalid reader data counted as a complete review"
        return
    assert result == 0
    stats = common.read(out)["arms"]["assisted"]
    print(
        mode,
        disputes,
        "disputes",
        stats["resolved_applications"],
        "resolved",
        "unsafe",
        stats["unsafe_per_assigned"],
    )
    assert stats["unsafe_per_assigned"] == 0
    if mode == "valid":
        assert stats["resolved_applications"] == 2
