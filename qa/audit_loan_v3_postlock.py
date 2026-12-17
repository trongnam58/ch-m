"""Opt-in QA for BPIC2017 v3. Uses only synthetic inputs and local development data.

Run explicitly with python -m pytest qa/audit_loan_v3_postlock.py -q -s --tb=short.
Failures flag open contracts and dataset diagnostics. No release file is modified.
"""

import runpy
from collections import Counter, defaultdict
from copy import deepcopy

import pandas as pd
import pytest

from scripts.run_loan_v3 import main
from src.evaluation import loan_compliance as loan
from src.loan_v3 import adjudication, common, d4, experiment, metrics, queue, release
from src.loan_v3.reasoning import review_signals

CORE = runpy.run_path(str(common.ROOT / "tests/test_loan_v3_core.py"))
DEV = common.BASE / "dev"


def _split(events):
    accepted = next((e for e in events if e["activity"] == d4.ACCEPT), None)
    created = [e for e in events if e["activity"] == d4.CREATE]
    return accepted, created


def _last_return(events):
    """Deliberately ignore the VALUE of the accepted offer ID."""
    anchor, created = _split(events)
    if not anchor:
        return "NOT_ACTIVATED", None, None
    if not anchor["offer_id"]:
        return "INSUFFICIENT", None, "identity"
    owner = next(
        (e["offer_id"] for e in reversed(events) if e["activity"] == d4.RETURN), None
    )
    found = [e for e in created if owner and e["event_id"] == owner]
    if not found:
        return "INSUFFICIENT", None, "creation"
    if len(found) > 1:
        return "CONFLICT", None, "conflicting_score"
    if found[0]["offer_id"]:
        return "CONFLICT", None, "conflicting_owner"
    if not found[0]["time"]:
        return "INSUFFICIENT", None, "time"
    if found[0]["score"] is None:
        return "INSUFFICIENT", None, "score"
    return ("POSITIVE" if float(found[0]["score"]) else "ZERO"), owner, None


def _target_guess(events):
    """Distinguish synthetic interventions by timing, without joining any IDs."""
    _, created = _split(events)
    stamps = {e["time"] for e in events if e["activity"] == "O_Created"}
    counts = Counter(e["time"] for e in created)
    if None in counts:
        return any(e["time"] in stamps for e in created)
    return any(
        e["time"] not in stamps
        and (e["score"] is None or e["offer_id"] or counts[e["time"]] > 1)
        for e in created
    )


def _cross_query_guesses(blind):
    stamps = defaultdict(set)
    masked = {}
    for row in blind:
        anchor, created = _split(row["events"])
        if not anchor:
            continue
        if not anchor["offer_id"]:
            masked[row["uid"]] = (anchor["time"], created)
        else:
            stamps[anchor["time"]].update(
                e["time"]
                for e in created
                if e["event_id"] == anchor["offer_id"] and e["time"]
            )
    return {
        uid: [e["event_id"] for e in created if e["time"] in stamps[stamp]]
        for uid, (stamp, created) in masked.items()
    }


@pytest.fixture(scope="module")
def dev():
    release.check_release()
    blind, refs, _ = release.inputs(common.BASE, "dev")
    return (
        blind,
        {r["uid"]: r for r in refs},
        common.read(DEV / "results/rankings.json"),
    )


def test_last_return_should_not_solve_status(dev):
    blind, refs, _ = dev
    predictions = []
    for row in blind:
        status, owner, gap = _last_return(row["events"])
        result = {
            "status": status,
            "confirmed": owner,
            "requests": [],
            "candidates": [],
        }
        lookup = common.CONFIG["requirements"].get(gap, [])
        methods = {"shortcut": result, "checklist": {**result, "requests": lookup}}
        predictions.append({"uid": row["uid"], "methods": methods})
    scores = metrics.score(list(refs.values()), predictions, bootstrap=0)["methods"]
    stats = scores["shortcut"]["all"]
    checklist = scores["checklist"]["all"]
    print(
        "return + protocol lookup",
        checklist["minimal_exact_when_needed"],
        checklist["request_units"],
    )
    print(
        "last_return",
        {
            k: stats[k]
            for k in (
                "n",
                "status_accuracy",
                "grounded_accuracy",
                "unsafe_confirmations",
                "minimal_exact_when_needed",
            )
        },
    )
    assert stats["status_accuracy"] < 1, (
        "A rule ignoring the accepted owner's value solves every status"
    )


def test_target_should_not_be_identifiable_from_timing(dev):
    blind, refs, _ = dev
    guesses = {r["uid"]: _target_guess(r["events"]) for r in blind}
    hits = [
        guesses[u] == (not r["off_target"])
        for u, r in refs.items()
        if "off_target" in r
    ]
    print("target timing shortcut", sum(hits), "/", len(hits))
    assert hits and not all(hits), "The generator reveals which offer was altered"


def test_batch_should_not_reveal_masked_owner(dev):
    blind, refs, _ = dev
    guesses = _cross_query_guesses(blind)
    hits = [guess == [refs[u]["owner"]] for u, guess in guesses.items()]
    multi = [u for u in guesses if refs[u]["multi"] and "worlds" not in refs[u]]
    print(
        "batch owner",
        sum(hits),
        "/",
        len(hits),
        "multi rankable",
        len(multi),
        "groups",
        len({refs[u]["group"] for u in multi}),
    )
    for name in ("B5", "B6", "latest"):
        predictions = common.lines(DEV / "results/predictions.jsonl")
        top = {p["uid"]: p["methods"][name] for p in predictions}
        count = sum(
            not top[u].get("top_tied")
            and top[u]["candidates"][:1] == [refs[u]["owner"]]
            for u in multi
        )
        print(name, count, "/", len(multi))
    assert hits and not all(hits), (
        "All masked owners can be recovered across sibling queries"
    )


def test_locked_methods_in_isolation(dev):
    blind, _, ranks = dev
    expected = {p["uid"]: p for p in common.lines(DEV / "results/predictions.jsonl")}
    mismatches = sum(
        next(experiment.predict([r], ranks)) != expected[r["uid"]] for r in blind
    )
    print("fresh database per query", len(blind), "mismatches", mismatches)
    assert mismatches == 0


def test_changing_only_accepted_owner_exposes_shortcut(dev):
    blind, refs, ranks = dev
    changed = []
    for r in blind:
        ref = refs[r["uid"]]
        if ref["scenario"] not in ("G5", "G10") or not ref["off_target"]:
            continue
        events = deepcopy(r["events"])
        anchor, created = _split(events)
        (rival,) = [e for e in created if e["time"] is None or e["score"] is None]
        assert anchor["offer_id"] != rival["event_id"]
        anchor["offer_id"] = rival["event_id"]
        changed.append({"events": events, "uid": common.key("query", events)})
    guesses = Counter(_last_return(r["events"])[0] for r in changed)
    results = list(experiment.predict(changed, ranks))
    print("switched anchor", len(changed), guesses)
    assert changed and set(guesses) <= {"ZERO", "POSITIVE"}
    for name in ("B5", "B6"):
        assert Counter(r["methods"][name]["status"] for r in results) == {
            "INSUFFICIENT": len(changed)
        }


def test_review_population():
    folder = common.BASE / "queue_dev"
    common.verify(folder, "queue", queue.OUTPUTS)
    totals = Counter()
    same = 0
    for case in common.lines(folder / "queue.jsonl"):
        observations = {
            row["offer_id"]: row["observations"] for row in case["observations"]
        }
        events = {row["event_node"]: row for row in case["events"]}
        assert review_signals(case["events"]) == case["assistance"]
        for assist in case["assistance"]:
            totals[assist["status"]] += 1
            if not assist["trigger"]:
                continue
            owner = events[assist["trigger"]]["raw_offer_id"]
            base = observations.get(owner, {}).get("positive_score_on_creation", {})
            label = {"observed": "POSITIVE", "counterexample": "ZERO"}.get(
                base.get("state")
            )
            same += label == assist["status"] and set(base["event_nodes"]) == set(
                assist["witnesses"]
            )
    print("natural dev", totals, "identical v2 label + witness set", same)


def _frame(rows, cases=("app",)):
    return pd.DataFrame(
        [
            [
                case,
                owner,
                activity,
                pd.Timestamp(CORE["stamp"](day)),
                eid,
                "complete",
                score,
                "New credit",
            ]
            for case in cases
            for activity, day, eid, owner, score in rows
        ],
        columns=[*loan.COLUMNS, "CreditScore", "case:ApplicationType"],
    )


def test_partial_duplicate_must_not_produce_a_definite_signal():
    def via_graph(second_owner):
        frame = _frame(
            [
                (d4.CREATE, 1, "e", "x", 700),
                (d4.CREATE, 1, "e", second_owner, 0),
                (d4.ACCEPT, 2, "a", "x", None),
            ]
        )
        graph = next(loan.iter_evidence_graphs(frame, {}, {}))
        events = queue.event_rows(graph["nodes"])
        assert len(events) == 3
        return review_signals(events)[0]

    assert via_graph("x")["status"] == "CONFLICT"
    result = via_graph(None)
    assert result["status"] in {"CONFLICT", "INSUFFICIENT"}, result


def test_missing_anchor_time_should_not_request_existing_creation():
    events = CORE["events"]()
    assert review_signals(events)[0]["status"] == "ZERO"
    events[-1]["time"] = None
    signal = review_signals(events)[0]
    assert signal["status"] == "INSUFFICIENT"
    assert signal["requests"] == [["dated_acceptance"]]


def test_recheck_requires_non_placeholder_attestation(tmp_path):
    events = [dict(e, event_node=e["event_id"]) for e in CORE["events"]()]
    events[-1]["offer_id"] = None
    path = tmp_path / "receipt"
    path.write_text("synthetic proof", encoding="utf8")
    fields = {"case_id": "c", "offer_id": "x", "transaction_id": "tx"}
    document = dict(
        **fields, role="acceptance_record", file=path.name, sha256=common.digest(path)
    )
    form = dict(
        **fields,
        event_node="a",
        event_id="a",
        time=events[-1]["time"],
        reviewer="N/A",
        reviewed_at=CORE["stamp"](9),
        basis="unknown",
        documents=[document],
    )
    case = {"case_id": "c", "events": events}
    valid = dict(form, reviewer="R1", basis="Synthetic attestation")
    assert (
        adjudication.resolution(case, [valid], tmp_path)[0]["after"]["status"] == "ZERO"
    )
    with pytest.raises(ValueError):
        adjudication.resolution(case, [form], tmp_path)


def test_tied_timestamp_is_order_invariant():
    frame = CORE["table"]()
    other = frame.iloc[[0]].copy()
    other[d4.TIME] = frame.iloc[-1][d4.TIME]
    other["CreditScore"] = "700"
    before = pd.concat([frame.iloc[:-1], other, frame.iloc[-1:]])
    after = pd.concat([frame, other])

    def label(table):
        result = d4.extract(table)
        return result if isinstance(result, str) else "included"

    assert label(before) == label(after)


def test_no_lifecycle_mismatch_between_builder_and_predictor():
    frame = CORE["table"]()
    frame.loc[4, [d4.ACT, d4.LIFE]] = [d4.ACCEPT, None]
    if isinstance(d4.extract(frame), str):
        return
    blind, _, _ = d4.build(frame, "dev")
    ranks = {"create": {d4.CREATE: 1.0}, "support": {d4.RETURN: 1.0}}
    assert len(list(experiment.predict(blind, ranks))) == len(blind)


def test_placeholder_does_not_become_a_real_id():
    frame = CORE["table"]()
    frame.loc[frame["EventID"] == "x", "EventID"] = "unknown"
    frame.loc[frame["OfferID"] == "x", "OfferID"] = "unknown"
    signal = review_signals(
        queue.event_rows(next(loan.iter_evidence_graphs(frame, {}, {}))["nodes"])
    )[0]
    assert signal["status"] == "INSUFFICIENT"
    if isinstance(d4.extract(frame), str):
        return
    blind, refs, _ = d4.build(frame, "dev")
    original = next(r for r in refs if r["scenario"] == "G1")
    events = next(r["events"] for r in blind if r["uid"] == original["uid"])
    assert review_signals(events)[0]["status"] == signal["status"]


def test_malformed_score_is_not_a_number():
    events = CORE["events"]()
    events[0]["score"] = "1__2"
    assert review_signals(events)[0]["status"] == "INSUFFICIENT"


def test_requested_application_count_after_dedup():
    frame = pd.concat([CORE["table"]("one"), CORE["table"]("two")])
    try:
        _, _, design = d4.build(frame, "dev", limit=2)
    except ValueError as exc:
        assert "Insufficient eligible applications" in str(exc)
    else:
        assert design["applications"] == 2


def test_scorer_respects_retrieval_budget():
    g = {
        "uid": "q",
        "group": "a",
        "scenario": "G2",
        "owner": "a",
        "owners": list("abcd"),
        "identifiable": False,
        "available": True,
        "multi": True,
        "minimal": [["acceptance_record"]],
        "status": "INSUFFICIENT",
    }
    method = {
        "status": "INSUFFICIENT",
        "confirmed": None,
        "candidates": list("bcda"),
        "requests": [],
    }
    assert common.CONFIG["budget"] == 3
    try:
        outcome = metrics.score(
            [g], [{"uid": "q", "methods": {"probe": method}}], bootstrap=0
        )
    except ValueError:
        return
    assert outcome["methods"]["probe"]["all"]["hidden_recall_at_budget"] == 0


@pytest.mark.parametrize("wrong", [False, True], ids=["valid", "wrong-offer"])
def test_reference_agreement_and_offer_identity(tmp_path, wrong, capsys):
    fixture = runpy.run_path(str(common.ROOT / "tests/test_loan_v3_human.py"))
    folder = tmp_path / "study"
    events = tmp_path / "synthetic.parquet"
    _frame(
        [
            (d4.CREATE, 1, "x", "x", 700),
            (d4.CREATE, 2, "y", "y", 0),
            (d4.ACCEPT, 3, "a", "x", None),
            (d4.ACCEPT, 4, "b", "y", None),
        ],
        ("app_A", "app_B"),
    ).to_parquet(events, index=False)

    def cli(*args):
        return main(list(map(str, args)))

    assert cli("workflow", "--events", events, "--out", tmp_path / "run") == 0
    source = tmp_path / "run/review/queue.jsonl"
    assert (
        cli(
            "human-prepare",
            "--queue",
            source,
            "--reviewers",
            "R1",
            "R2",
            "--references",
            "G1",
            "G2",
            "--adjudicator",
            "J1",
            "--out",
            folder,
            "--budget-seconds",
            10,
        )
        == 0
    )
    design = common.read(folder / "design.json")
    assert design["verified_queue"] and design["applications"] == 2
    args = ["--study", folder, "--design-sha256", common.read(folder / "design.sha256")]

    def cite_offer(row, _):
        use_zero = wrong or row["trigger_row"] == "3"
        row.update(
            answer="zero" if use_zero else "positive",
            evidence_rows=("1 " if use_zero else "0 ") + row["trigger_row"],
            basis="synthetic test",
        )
        if "seconds" in row:
            row["seconds"] = "1"

    for key in design["reference_packets"]:
        fixture["edit"](folder / key, cite_offer)
    if cli("human-adjudicate", *args) or cli("human-seal", *args):
        error = capsys.readouterr().err.lower()
        assert wrong and any(
            k in error for k in ("offer", "evidence", "dispute", "answer")
        ), error
        return
    for key in design["packets"]:
        fixture["edit"](folder / key, cite_offer)
    out = tmp_path / "score.json"
    assert (
        cli(
            "human-score",
            *args,
            "--gold-sha256",
            common.read(folder / "gold.sha256"),
            "--out",
            out,
        )
        == 0
    )
    result = common.read(out)
    capsys.readouterr()
    print(
        "wrong-offer" if wrong else "correct-offer",
        result["reference"]["adjudicated"],
        {arm: row["correct_applications"] for arm, row in result["arms"].items()},
    )
    expected = 0 if wrong else 2
    assert all(
        row["correct_applications"] == expected for row in result["arms"].values()
    )
