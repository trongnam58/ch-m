"""Exploratory QA of design choices, independent of the locked experiment.

Run from project root with python -m qa.probe_loan_v31_design.
Reads only D4 dev, prints aggregate counts and creates no study artifacts.
"""

import json
from collections import Counter
from itertools import combinations, product

from src.loan_v3 import common, d4, experiment, release
from src.loan_v3.reasoning import timestamp


def _by_activity(events, activity):
    return [e for e in events if e["activity"] == activity]


def _score_guess(events):
    # A descriptive control only. It never confirms a link.
    creations = _by_activity(events, d4.CREATE)
    choices = (
        creations
        if len(creations) == 1
        else [e for e in creations if e["score"] is not None and float(e["score"]) > 0]
    )
    return choices[0]["event_id"] if len(choices) == 1 else None


def dev_diagnostics(blind, refs):
    guesses = {r["uid"]: _score_guess(r["events"]) for r in blind}
    originals = {g["uid"] for g in refs if g["scenario"] == "G1"}
    counts = Counter()
    for row in blind:
        if row["uid"] not in originals:
            continue
        events = row["events"]
        counts["prefixes"] += 1
        (anchor,) = _by_activity(events, d4.ACCEPT)
        owner = anchor["offer_id"]
        scores = {
            e["event_id"]: float(e["score"]) for e in _by_activity(events, d4.CREATE)
        }
        returns = _by_activity(events, d4.RETURN)
        counts["last_return_matches"] += bool(
            returns and returns[-1]["offer_id"] == owner
        )
        if len(scores) < 2:
            continue
        counts["multi"] += 1
        counts["unique_positive_matches"] += guesses[row["uid"]] == owner
        dropped = {
            e["offer_id"]
            for e in events
            if e["activity"] in {"O_Cancelled", "O_Refused"}
        }
        rivals = {k for k in scores if (scores[k] > 0) != (scores[owner] > 0)} - dropped
        counts["other_sign_no_recorded_cancellation"] += bool(rivals)
        returned = {e["offer_id"] for e in returns}
        if owner not in returned or not rivals & returned:
            continue
        counts["two_returned_opposite"] += 1
        early = min(timestamp(e["time"]) for e in returns)
        made = {
            e["event_id"]
            for e in _by_activity(events, d4.CREATE)
            if timestamp(e["time"]) < early
        }
        sent = {
            e["offer_id"]
            for e in events
            if e["activity"].startswith("O_Sent") and timestamp(e["time"]) < early
        }
        counts["both_created_and_sent_before_earliest_return"] += (
            owner in made & sent and bool(rivals & returned & made & sent)
        )
    eligible = [
        g
        for g in refs
        if g["available"]
        and not g["identifiable"]
        and "worlds" not in g
        and g["scenario"] != "G7"
    ]
    for label, group in (
        ("rankable", eligible),
        ("rankable_multi", [g for g in eligible if g["multi"]]),
    ):
        counts[label] = len(group)
        counts[label + "_applications"] = len({g["group"] for g in group})
        counts[label + "_hits"] = sum(guesses[g["uid"]] == g["owner"] for g in group)
    return counts


def _synthetic(scores, first_return, accepted):
    # Each offer has been created and sent before either one can be returned.
    rows = []

    def add(activity, event_id, owner=None, score=None):
        time = f"2016-01-01T00:{len(rows):02d}:00Z"
        rows.append(d4.record(activity, time, event_id, owner, score))

    for o in "xy":
        add(d4.CREATE, o, score=str(scores[o]))
        add("O_Created", "created-" + o, o)
        add("O_Sent (mail and online)", "sent-" + o, o)
    for o in (first_return, "y" if first_return == "x" else "x"):
        add(d4.RETURN, "ret-" + o, o)
    add(d4.ACCEPT, "a", accepted)
    return rows


def synthetic_pairs(ranks):
    checks = {m: Counter() for m in ("last_return", "sql_guard", "B5", "B6")}
    for x, y, first in product((0, 700), (0, 700), "xy"):
        scores = {"x": x, "y": y}
        pair = {m: [] for m in checks}
        for owner in "xy":
            events = _synthetic(scores, first, owner)
            query = {"events": events, "uid": common.key("query", events)}
            methods = next(experiment.predict([query], ranks))["methods"]
            last = _by_activity(events, d4.RETURN)[-1]["offer_id"]
            created = next(
                e for e in _by_activity(events, d4.CREATE) if e["event_id"] == last
            )
            methods["last_return"] = {
                "status": "POSITIVE" if float(created["score"]) > 0 else "ZERO",
                "confirmed": last,
            }
            expected = "POSITIVE" if scores[owner] > 0 else "ZERO"
            for name, counts in checks.items():
                p = methods[name]
                correct = p["status"] == expected
                linked = correct and p["confirmed"] == owner
                counts["n"] += 1
                counts["status"] += correct
                counts["owner_and_status"] += linked
                pair[name].append(linked)
        for name, values in pair.items():
            checks[name]["pairs"] += 1
            checks[name]["both_correct"] += all(values)
    return checks


def toy_requests():
    # Finite closed world, not a property of the BPIC log. One read costs one unit.
    worlds = list(product("xy", (0, 1), (0, 1)))

    def target(w):
        return w[0], w[1] if w[0] == "x" else w[2]

    def solved(w, opened):
        observed = tuple(f(w) for f in opened)
        remaining = {
            target(v) for v in worlds if tuple(f(v) for f in opened) == observed
        }
        return len(remaining) == 1

    def count_fixed(menu):
        return max(
            sum(solved(w, pair) for w in worlds) for pair in combinations(menu, 2)
        )

    def identity(w):
        return w[0]

    def x_score(w):
        return w[1]

    def y_score(w):
        return w[2]

    menu = [identity, x_score, y_score]
    adaptive = sum(
        solved(w, [identity, x_score if identity(w) == "x" else y_score])
        for w in worlds
    )
    return {
        "worlds": len(worlds),
        "best_fixed_two": count_fixed(menu),
        "identity_then_matching_score": adaptive,
        "best_fixed_if_receipt_contains_both": count_fixed([*menu, target]),
        "no_identity_source": count_fixed([x_score, y_score]),
    }


def main():
    release.check_release()
    blind, refs, _ = release.inputs(common.BASE, "dev")
    results = common.BASE / "dev/results"
    common.verify(results, "results", release.FILES)
    report = {
        "dev": dev_diagnostics(blind, refs),
        "synthetic_only": synthetic_pairs(common.read(results / "rankings.json")),
        "toy_only": toy_requests(),
    }
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
