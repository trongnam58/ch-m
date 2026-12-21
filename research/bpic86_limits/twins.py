"""Counterfactual worlds with hidden events, in memory only. No real-case inference."""

import json
from collections import Counter
from pathlib import Path

import pandas as pd

from v5.graph import ACT, DAY, LIFE, ONLINE, SENT, TERMINAL, TIME, Graph, key
from v40.benchmark import targets
from v55 import policy
from v83 import release
from v85 import baseline, controls

from .probe import LOCAL, infer


def with_added(rows, additions):
    assert {r["EventID"] for r in rows}.isdisjoint({e["EventID"] for e in additions})
    ordered = sorted([*rows, *additions], key=lambda e: e[TIME])
    return [dict(e, _position=i) for i, e in enumerate(ordered)]


def resend(rows, codes):
    """A second send occurs before return or terminal and is lost in the observed log."""
    g = Graph.build(rows, "simulation")
    selected = {}
    for code in codes:
        r = g.rules[code]
        for a in g.members(r.b if r.template.endswith("Precedence") else r.a):
            sends = [e for e in g.offers[a.owner] if e.act in (SENT, ONLINE)]
            if len(sends) != 1:
                continue
            e = sends[0]
            if e.act == ONLINE or (code == "R16" and a.time - e.time > 30 * DAY):
                selected[e.pos] = e
    additional = []
    for pos, e in sorted(selected.items()):
        upper = min(
            (
                t.time
                for t in g.offers[e.owner]
                if t.act in TERMINAL or t.act == "O_Returned"
            ),
            default=e.time + DAY,
        )
        assert upper > e.time + 10**6
        additional.append(
            {
                **rows[pos],
                ACT: SENT,
                "EventID": f"SIM_RESEND_{pos}",
                TIME: pd.Timestamp(upper - 10**6, tz="UTC"),
            }
        )
    return additional


def call(rows):
    """Construct a separate completed task hidden before the first validation."""
    g = Graph.build(rows, "simulation")
    calls = g.members(g.rules["R12"].a)
    end = min(e.time for e in g.members(g.rules["R12"].b))
    assert max(e.time for e in calls) < end - 3 * 10**6
    return [
        {
            **rows[calls[0].pos],
            "EventID": f"SIM_CALL_{i}",
            LIFE: life,
            "Action": action,
            TIME: pd.Timestamp(end - (3 - i) * 10**6, tz="UTC"),
        }
        for i, (life, action) in enumerate(
            (("schedule", "Created"), ("start", "Obtained"), ("complete", "Released"))
        )
    ]


def run():
    logs, data = baseline.inputs()
    truth = controls.references(
        release._paths("dev")[1], data["stress"]["audit"]["ledger"]
    )
    stats = Counter()
    for cid, rows in logs.items():
        decisions, extra, _ = infer(rows)
        codes = set(extra).intersection(LOCAL)
        base = targets(rows)
        if codes:
            added = resend(rows, codes)
            alt = targets(with_added(rows, added))
            stats.update(resend_cases=1, resend_events=len(added))
            for k in codes:
                assert base[k] == truth[key(cid)][k] == policy.NO
                stats["dispatch_checked"] += 1
                stats["dispatch_reversed"] += int(alt[k] == policy.YES)
                stats[k + "_reversed"] += int(alt[k] == policy.YES)
        if decisions["R12"] == policy.UNK:
            assert base["R12"] == truth[key(cid)]["R12"] == policy.NO
            augmented = with_added(rows, call(rows))
            stats["call_checked"] += 1
            stats["call_reversed"] += int(
                targets(augmented)["R12"] == policy.YES
                and policy.assess(augmented)["decisions"]["R12"] == policy.YES
            )
    Path(__file__).with_name("twins.json").write_text(
        json.dumps(stats, sort_keys=True, indent=2) + "\n", encoding="utf8"
    )
    print(stats)


if __name__ == "__main__":
    run()
