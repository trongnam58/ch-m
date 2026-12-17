"""Dev-only diagnostics with independent exhaustive completions and contrast sets."""

from collections import Counter
from itertools import permutations, product

import pandas as pd

from src.kg import loan_workflow as wf
from src.loan_v3 import common, d4
from src.loan_v35 import dataset
from src.loan_v36 import screen as past

from . import controls, screen

UNKNOWN = "VALUE_UNAVAILABLE"


def status(case, rule, same=False):
    nodes = screen.graph([dict(e, _position=i) for i, e in enumerate(case)])
    return screen.evaluate(nodes, rule, wf.CHANNELS[0], "diagnostic", same=same)[
        "reason"
    ]


def brute(case, rule):
    """Separate definition. Test every truth assignment and each anchor individually."""
    field = rule.guard[0]
    activation = [e for e in case if e[wf.ACT] == rule.b]
    if not activation:
        return "VACUOUS"
    candidates = [e for e in case if e[wf.ACT] == rule.a]
    possible = set()
    options = [
        (False, True) if pd.isna(e.get(field)) else (e[field] > 0,) for e in candidates
    ]
    for assignment in product(*options):
        complete = all(
            any(
                ok and row[wf.TIME] < trigger[wf.TIME]
                for ok, row in zip(assignment, candidates, strict=True)
            )
            for trigger in activation
        )
        possible.add("SATISFIED" if complete else "VIOLATION")
    return next(iter(possible)) if len(possible) == 1 else UNKNOWN


def masks(frame, rule):
    assert (
        frame[wf.TIME].notna().all() and not frame.duplicated([wf.CASE, wf.TIME]).any()
    )
    assert rule.a == d4.CREATE
    field = rule.guard[0]
    base, observed, pilot, no_column, fleet = (Counter() for _ in range(5))
    groups = set()
    key = wf.CHANNELS[0]
    for i, (_, g) in enumerate(frame.groupby(wf.CASE, sort=False)):
        case = g.to_dict("records")

        def current(seq):
            return past.evaluate(wf.Application(seq), rule, key)["reason"]

        original = current(case)
        base[original] += 1
        positions = [j for j, e in enumerate(case) if e[wf.ACT] == rule.a]
        assert original == status(case, rule) == brute(case, rule)
        removed = [{k: v for k, v in row.items() if k != field} for row in case]
        alt = status(removed, rule)
        assert alt == brute(removed, rule)
        no_column[current(removed) + " -> " + alt] += 1
        for j in positions:
            if pd.isna(case[j].get(field)):
                continue
            masked = list(case)
            masked[j] = {**case[j], field: None}
            old, new = current(masked), status(masked, rule)
            assert new == brute(masked, rule)
            observed[old] += 1
            pilot[new] += 1
            if new != UNKNOWN and new != original:
                fleet["false_certainty"] += 1
            if old in ("VALUE_UNAVAILABLE", "FIELD_ABSENT") and new != UNKNOWN:
                groups.add(i)
                fleet["recovered_" + new] += 1
        # Stress with all subsets, including the empty mask. These are correlated trials.
        for hide in product([0, 1], repeat=len(positions)):
            hidden = {j for j, flag in zip(positions, hide, strict=True) if flag}
            m = [{**e, field: None} if j in hidden else e for j, e in enumerate(case)]
            got = status(m, rule)
            assert got == brute(m, rule) and got in {UNKNOWN, original}
            fleet["all_masks"] += 1
    assert not fleet["false_certainty"]
    return {
        "unmodified": base,
        "single_mask_trials": observed.total(),
        "v36": observed,
        "v37": pilot,
        "avoidable_refusal_rate_v36": sum(
            v for k, v in fleet.items() if k.startswith("recovered_")
        )
        / observed["VALUE_UNAVAILABLE"]
        if observed["VALUE_UNAVAILABLE"]
        else None,
        "wrong_per_decision_v37": fleet["false_certainty"]
        / (pilot["SATISFIED"] + pilot["VIOLATION"])
        if pilot["SATISFIED"] + pilot["VIOLATION"]
        else None,
        "applications_recoverable": len(groups),
        "whole_field_removed": no_column,
        "checks": fleet,
        "false_certainty": fleet["false_certainty"],
    }


def scope_audit(rule):
    """Alternative R18 semantics. Check the exact offer for each send, independently.

    Only for this pinned source where each send joins one creation by EventID.
    A missing, conflicting or ambiguous link must stop this comparison.
    """
    df = pd.read_parquet(
        d4.DEV_LOG,
        columns=[
            wf.CASE,
            wf.ACT,
            wf.TIME,
            d4.LIFE,
            "EventID",
            "OfferID",
            "NumberOfTerms",
        ],
    )
    common.check_sha(d4.DEV_LOG, common.CONFIG["dev_sha256"])
    counts = Counter()
    for _, group in df.groupby(wf.CASE, sort=False):
        case = group.to_dict("records")
        creations = [i for i, r in enumerate(case) if r[wf.ACT] == rule.a]
        sends = [r for r in case if r[wf.ACT] == rule.b]
        matched = []
        if sends:
            counts["applications"] += 1
        for sent in sends:
            hits = [i for i in creations if case[i]["EventID"] == sent["OfferID"]]
            assert len(hits) == 1
            k = hits[0]
            r = case[k]
            assert pd.isna(r["OfferID"]) or r["OfferID"] == sent["OfferID"]
            assert (
                r[wf.TIME] < sent[wf.TIME] and r[d4.LIFE] == sent[d4.LIFE] == "complete"
            )
            assert r["NumberOfTerms"] > 0
            counts["sent_events"] += 1
            matched.append(k)
        for i in creations:
            masked = list(case)
            masked[i] = {**case[i], "NumberOfTerms": None}
            if not matched:
                counts["inactive_mask"] += 1
                continue
            case_ok = status(masked, rule) == "SATISFIED"
            offer_ok = all(
                pd.notna(masked[k]["NumberOfTerms"]) and masked[k]["NumberOfTerms"] > 0
                for k in matched
            )
            assert (status(masked, rule, True) == "SATISFIED") == offer_ok
            if offer_ok:
                assert case_ok
                counts["both_supported"] += 1
            elif case_ok:
                counts["only_application_supported"] += 1
            else:
                counts["neither_supported"] += 1
    return counts


def witness_check():
    """R02 only. For a forbidden pair the strict witness stands under every tied order."""
    data = [
        ("denied", "A_Denied", 0),
        ("same", "A_Pending", 0),
        ("later", "A_Pending", 1),
    ]
    rule = wf.plans(wf.compile_catalog())["R02"]
    invalid = 0
    for perm in permutations(data):
        case = [
            {
                wf.CASE: "s",
                wf.ACT: a,
                wf.TIME: f"2025-01-01T00:0{t}:00Z",
                "EventID": uid,
            }
            for uid, a, t in perm
        ]
        v = past.evaluate(wf.Application(case), rule, wf.CHANNELS[0])
        assert wf.assess(rule, v) == "CONTRADICTED"
        i, j = v["witness_rows"]
        invalid += int(case[i][wf.TIME] >= case[j][wf.TIME])
        nodes = screen.graph([dict(e, _position=k) for k, e in enumerate(case)])
        new = screen.evaluate(nodes, rule, wf.CHANNELS[0], "diagnostic")
        x, y = new["witness_rows"]
        assert case[x][wf.TIME] < case[y][wf.TIME]
        certain = {
            (i, j)
            for i, a, t in perm
            for j, b, s in perm
            if a == rule.a and b == rule.b and t < s
        }
        assert certain == {("denied", "later")}
    return {"orders": 6, "invalid_v36_witness": invalid, "invalid_strict_witness": 0}


def twins():
    """Two synthetic alternatives for a fixed observation, kept outside the D4 sample."""

    def make(a, i, e, o=None, s=None):
        return d4.record(a, f"2025-01-01T00:0{i}:00Z", e, o, s)

    prefix = [
        make(d4.CREATE, 1, "x", None, "700"),
        make(d4.CREATE, 2, "y", None, "0"),
        make(d4.RETURN, 3, "r1", "x"),
        make(d4.RETURN, 4, "r2", "y"),
    ]
    alternatives = []
    for choice in ("x", "y"):
        events = prefix + [make(d4.ACCEPT, 5, "a", choice)]
        df = pd.DataFrame(
            [
                {
                    d4.CASE: "synthetic",
                    d4.ACT: r["activity"],
                    d4.TIME: pd.Timestamp(r["time"]),
                    d4.LIFE: r["lifecycle"],
                    "EventID": r["event_id"],
                    "OfferID": r["offer_id"],
                    "CreditScore": r["score"],
                }
                for r in events
            ]
        )
        items, _ = dataset.build(df)
        alternatives.append(items[0])
    a, b = alternatives
    assert (
        dataset.blind(a["events"]) == dataset.blind(b["events"])
        and a["owner"] != b["owner"]
    )
    assert {a["status"], b["status"]} == {"POSITIVE", "ZERO"}
    hits = sum(
        controls.candidate(dataset.blind(r["events"])) == r["owner"]
        for r in alternatives
    )
    return {
        "identical_masked_queries": True,
        "opposite_target_signs": True,
        "last_return_hits_on_two_worlds": hits,
    }


def diagnostics():
    if not __debug__:
        raise ValueError("Enable diagnostic assertions")
    common.check_sha(d4.DEV_LOG, common.CONFIG["dev_sha256"])
    data = pd.read_parquet(d4.DEV_LOG)
    common.check_sha(d4.DEV_LOG, common.CONFIG["dev_sha256"])
    plans = wf.plans(wf.compile_catalog())
    report = {name: masks(data, plans[name]) for name in ("R17", "R18")}
    report.update(
        R02=witness_check(), synthetic=twins(), R18_scope=scope_audit(plans["R18"])
    )
    old = {(r["case_id"], r["rule_id"]): r for r in past.rows(data)}
    changes = []
    for row in screen.rows(data):
        key = (row["case_id"], row["rule_id"])
        prior = old.pop(key)
        for channel in wf.CHANNELS:
            diff = {
                k: [prior[channel][k], row[channel][k]]
                for k in ("reason", "open_world", "violations", "triggers")
                if prior[channel][k] != row[channel][k]
            }
            if diff:
                changes.append(
                    {
                        "case": common.key(key[0]),
                        "rule": key[1],
                        "channel": channel,
                        "changes": diff,
                    }
                )
    if old:
        raise ValueError("Missing paired application")
    report["trace_comparison_v36"] = {
        "paired_application_rules": len(data[wf.CASE].unique()) * len(plans),
        "changes": changes,
    }
    return report
