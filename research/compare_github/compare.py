"""v9.0 and its v8.9 layer against the pinned upstream checker (kienquang/neuron_symbolic_MDE, 1310a41). Offline.

python -m research.compare_github.compare errors|items|speed [--events bpic2017_events.parquet]

errors  the same damaged dev logs for both. R12 is also run without unfinished calls, because
        the two projects read those differently and our reference follows our reading.
items   the 200 published items of rules R01 to R22, against the labels of their authors. v8.9 only.
speed   one process, 125 clean dev cases, 22 rules each. v8.9 only.

The upstream checker always receives its own rule definitions and a passed text check. This
compares checkers, not the step that turns law into rules. Everything here was seen before:
it describes and tests nothing new. D4 is never read.
"""

import argparse
import json
import statistics
import time
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import pandas as pd

from v90 import output
from v90.base import external, facts, gate
from v90.base.evaluate import BENCH
from v90.base.judge import judge, observe
from v90.core import sql as controls
from v90.core.cohort import select
from v90.core.graph import ACT, CASE, CODES, LIFE, TIME, key
from v90.logic.assumptions import BINARY, NO, OFF, UNK, YES

from . import upstream

OUT = output.RESULTS / "compare"
CALL = "W_Call after offers"
UNFINISHED = {"schedule", "start", "resume", "suspend", "ate_abort"}
ALIGNED = "github, R12 aligned"
# Published v8.8 counts for the upstream arm: (pairs, concluded, wrong).
FROZEN = {"common": (106144, 88789, 11837), "extended": (25723, 25723, 3741)}
LABEL = {"ENTAILED": YES, "CONTRADICTED": NO}
SHARDS = 3


def aligned(rows):
    return [
        r
        for r in rows
        if not (r[ACT] == CALL and str(r.get(LIFE)).lower() in UNFINISHED)
    ]


def _errors(shard):
    world, github = facts.dev(), upstream.checker()
    out = defaultdict(Counter)
    for cid, _, rows, families in facts.benchmark(
        world, sorted(world.clean)[shard::SHARDS]
    ):
        said = github(rows) if rows else dict.fromkeys(CODES, OFF)
        finished = aligned(rows)
        r12 = (
            github(finished)["R12"]
            if len(finished) < len(rows) and finished
            else said["R12"]
        )
        for arm, answers in (("github", said), (ALIGNED, {**said, "R12": r12})):
            for code, y in world.gold[cid].items():
                if y not in BINARY:
                    continue
                v = answers[code]
                count = Counter(
                    pairs=1,
                    concluded=v in BINARY,
                    wrong=v in BINARY and v != y,
                    violations=y == NO,
                    claimed=v == NO,
                    claimed_right=v == NO == y,
                )
                for family, weight in families.items():
                    scope = next(s for s, r in BENCH.items() if int(family[1:]) in r)
                    out[scope, arm].update({k: n * weight for k, n in count.items()})
    return dict(out)


def rates(c):
    return {
        **c,
        "coverage": c["concluded"] / c["pairs"],
        "risk": c["wrong"] / c["concluded"],
        "precision": c["claimed_right"] / c["claimed"],
        "recall": c["claimed_right"] / c["violations"],
    }


def errors(args):
    total = defaultdict(Counter)
    with ProcessPoolExecutor(SHARDS) as pool:
        for part in pool.map(_errors, range(SHARDS)):
            for k, c in part.items():
                total[k].update(c)
    for scope, expected in FROZEN.items():
        c = total[scope, "github"]
        if (c["pairs"], c["concluded"], c["wrong"]) != expected:
            raise ValueError(f"Published upstream counts changed on {scope}: {dict(c)}")
    ours = json.loads(
        (output.RESULTS / "dev" / "metrics.json").read_text(encoding="utf-8")
    )["methods"]["all"]
    keep = ("pairs", "coverage", "risk", "precision", "recall")
    out = {s: {a: rates(total[s, a]) for a in ("github", ALIGNED)} for s in FROZEN}
    for s, arms in out.items():
        arms |= {a: {k: ours[s][a][k] for k in keep} for a in ("v89", "v90_0.5%")}
    return out


def restored(item, raw):
    """The item's events with the identifiers and life cycle its file leaves out.

    A real item is its case in the log, row for row. An altered item carries a case number that
    is not in the log, so its events count as complete and belong to no known offer.
    """
    events = item["events"]
    if not item["trace_origin"].startswith("BPIC2017_REAL"):
        rows = [
            {"EventID": f"{item['benchmark_id']}-{i}", LIFE: "complete", **e}
            for i, e in enumerate(events)
        ]
        return controls.visible(rows)
    if Counter((e[ACT], e[TIME]) for e in events) != Counter(
        (r[ACT], str(r[TIME])) for r in raw
    ):
        raise ValueError("A real item differs from the log: " + item["benchmark_id"])
    return controls.visible(raw)


def items(args):
    if args.events is None:
        raise SystemExit("items needs --events")
    # Recomputes the reserved list and proves that no published case is on it.
    _, audit = select(args.events, external.PUBLIC, "external", 1)
    if not audit["reserved_verified"]:
        raise ValueError("Reserved cases not verified")
    published = json.loads(external.PUBLIC.read_text(encoding="utf-8"))
    chosen = [x for x in published if int(x["rule_id"][1:]) <= 22]
    ids = sorted({x["events"][0][CASE] for x in chosen})
    frame = pd.read_parquet(args.events, filters=[(CASE, "in", ids)])
    raw = {str(c): g.to_dict("records") for c, g in frame.groupby(CASE, observed=True)}
    dev = facts.dev()
    model = facts.mined(dev.clean)
    release = gate.released()
    github, out, rows_out = upstream.checker(), defaultdict(Counter), []
    for x in chosen:
        cid, code, gold = (
            x["events"][0][CASE],
            x["rule_id"],
            LABEL[x["ground_truth_label"]],
        )
        seen = observe(restored(x, raw.get(cid)))
        level, said, _ = release.level(judge(seen, model)[code], False)
        theirs = github(x["events"])[code]
        ours = said if level == gate.CONCLUDED else UNK
        group = (
            "altered"
            if cid not in raw
            else "real, dev case"
            if key(cid) in dev.clean
            else "real, other case"
        )
        # They label a rule that never applies as satisfied. We say so in a verdict of its own.
        for arm, v in (("github", theirs), ("v89_0.5%", ours)):
            v = YES if v == OFF else v
            out[group, arm].update(
                items=1,
                concluded=v in BINARY,
                right=v == gold,
                wrong=v in BINARY and v != gold,
            )
        rows_out.append(
            {
                "item": x["benchmark_id"],
                "rule": code,
                "group": group,
                "label": gold,
                "github": theirs,
            }
            | {"v89": ours, "v89_level": level, "sql": seen.sql[code]}
        )
    different = [
        r
        for r in rows_out
        if r["v89"] != UNK and (YES if r["v89"] == OFF else r["v89"]) != r["label"]
    ]
    return {
        "groups": {f"{g} | {a}": dict(c) for (g, a), c in sorted(out.items())},
        "v89 differs from the label": Counter(
            f"{r['rule']} {r['label']}->{r['v89']}" for r in different
        ),
        "v89 not concluded": Counter(
            f"{r['rule']} {r['group']}" for r in rows_out if r["v89"] == UNK
        ),
        "items": rows_out,
    }


def speed(args):
    world, github = facts.dev(), upstream.checker()
    model = facts.mined(world.clean)
    data = json.dumps(gate.released().dump())
    logs = list(world.clean.values())

    def ours(release, rows):
        return {
            k: release.level(f, False) for k, f in judge(observe(rows), model).items()
        }

    def clock(check):
        begin = time.perf_counter()
        for rows in logs:
            check(rows)
        return (time.perf_counter() - begin) / len(logs) * 1e3

    # A fresh release model each round: it remembers findings it has scored before.
    times = {"github": [clock(github) for _ in range(3)], "v89_0.5%": []}
    for _ in range(3):
        release = gate.load(data)
        times["v89_0.5%"].append(clock(lambda rows, r=release: ours(r, rows)))
    return {
        a: {"ms per case, median of 3": statistics.median(t), "rounds": t}
        for a, t in times.items()
    }


MODES = {"errors": errors, "items": items, "speed": speed}

if __name__ == "__main__":
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("mode", choices=MODES)
    ap.add_argument("--events", type=Path)
    args = ap.parse_args()
    if output.problems(output.RESULTS / "dev"):
        raise SystemExit("Run `python -m v90 dev` first")
    result = MODES[args.mode](args)
    OUT.mkdir(parents=True, exist_ok=True)
    output.write_json(OUT / f"{args.mode}.json", result)
    print(
        json.dumps(
            {k: v for k, v in result.items() if k != "items"},
            indent=1,
            ensure_ascii=False,
        )
    )
