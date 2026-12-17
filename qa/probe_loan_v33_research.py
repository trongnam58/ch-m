"""Opt-in research probes outside v3.2. No held-out data, writes or live decisions.

python -m qa.probe_loan_v33_research [--dev]
"""

import argparse
import json
from collections import Counter, defaultdict
from copy import deepcopy
from io import BytesIO
from itertools import combinations_with_replacement, product
from math import prod

import networkx as nx
import numpy as np
from scipy.optimize import linprog

from src.loan_v3 import common, d4
from src.loan_v32 import (
    acquisition as acq,
)
from src.loan_v32 import (
    benchmark,
    dataset,
    evidence,
    release,
    sql,
)
from src.loan_v32 import (
    limits as lim,
)

LOCK = "7cca07ed47650a9d856dfac0b0c23d57fe92a011b5ac6df2ea18271234faf612"
R, B, S, X, Y = lim.ACTIONS
POLICIES = (R, B, S)
WORLDS = tuple(
    lim.World(
        owner,
        "700",
        "0",
        frozenset(
            [X, Y] + [a for a, present in zip(POLICIES, bits, strict=True) if present]
        ),
    )
    for owner, bits in product("xy", product((False, True), repeat=3))
)


def require(test, message):
    if not test:
        raise ValueError(message)


def manual(rows, history, budget, **options):
    result = acq.session(
        rows,
        [{"request": k, "document": v} for k, v in history.items()],
        budget,
        "manual",
        **options,
    )
    require(result["cost"] == len(history) <= budget, "Incorrect opening ledger")
    return result


def collect(first, read):
    """Only this callable sees the replies. Without a link, never read a guessed score."""
    lead = read(first)
    if first == R:
        receipt = lead
    elif lead is None:
        receipt = read(R)
    else:
        other = read(S if first == B else B)
        receipt = (other if first == B else lead) if other else None
    if receipt:
        read("creation/" + receipt["offer_id"])


def trial(w, first):
    reader = lim.Reader(w, 3)
    collect(first, reader.get)
    replay = manual(lim.VIEW, reader.history, 3, alternatives=True)
    solved = replay["stop"] == "resolved"
    require(solved == w.proved(reader.history), "Certificate mismatch")
    if solved:
        p = replay["proof"]
        require(
            p["confirmed"] == w.owner
            and p["status"] == ("POSITIVE" if w.owner == "x" else "ZERO"),
            "Incorrect owner or sign",
        )
    return int(solved), replay["cost"]


def expand(rates):
    """Independent availability, integer weights with total mass 128, not a sample."""
    return tuple(
        w
        for w in WORLDS
        for _ in range(
            prod(
                k if a in w.available else 4 - k
                for a, k in zip(POLICIES, rates, strict=True)
            )
        )
    )


def solve_grid():
    rows = []
    panels = {}
    trials = {(w, k): trial(w, k) for w in WORLDS for k in POLICIES}
    for rates in product((1, 2, 3), repeat=3):
        cases = panels[rates] = expand(rates)
        require(len(cases) == 128, "Bad weights")
        opt = lim.online_bound(cases, 3)
        outcomes = [
            [sum(trials[w, k][i] for w in cases) for i in (0, 1)] for k in POLICIES
        ]
        baseline = lim.compare(cases, 3)["v32"]
        require(list(baseline) == outcomes[0], "v3.2 differs from R on this panel")
        r, b, s = rates
        predicted = [32 * r, 8 * ((4 - b) * r + b * s), 8 * ((4 - s) * r + s * b)]
        require(
            predicted == [p[0] for p in outcomes] and max(predicted) == opt.solved,
            "Analytic yield differs from DP or replay",
        )
        rows.append(
            {
                "rates_quarters": rates,
                "v32_R": outcomes[0],
                "B": outcomes[1],
                "S": outcomes[2],
                "best": list(opt),
            }
        )
    groups = {}
    for name, equal, adversary in (
        ("symmetric", True, [(1, 3, 3)] + [(3, 1, 1)] * 3),
        ("independent", False, [(1, 3, 3), (3, 3, 1), (3, 1, 3)]),
    ):
        panel = [
            row
            for row in rows
            if not equal or row["rates_quarters"][1] == row["rates_quarters"][2]
        ]
        regret = np.array(
            [
                [row["best"][0] - row[key][0] for key in ("v32_R", "B", "S")]
                for row in panel
            ]
        )
        # Minimise z with regret @ p <= z, p a distribution over the three policies.
        lp = linprog(
            [0, 0, 0, 1],
            A_ub=np.column_stack((regret, -np.ones(len(panel)))),
            b_ub=np.zeros(len(panel)),
            A_eq=[[1, 1, 1, 0]],
            b_eq=[1],
            method="highs",
        )
        require(lp.success, lp.message)
        # A lower bound against *all* online trees, even randomised ones. Pool the
        # adversary's worlds without their scenario IDs. The best DP sees replies only.
        pooled = tuple(w for rates in adversary for w in panels[rates])
        separate = sum(lim.online_bound(panels[rates], 3).solved for rates in adversary)
        gap = separate - lim.online_bound(pooled, 3).solved
        # Verify an explicit rational mixture with integers independently of LP tolerance.
        weights = np.array([1, 3, 0] if equal else [1, 1, 1])
        worst = int(max(regret @ weights))
        require(
            worst * len(adversary) == gap * int(weights.sum())
            and abs(lp.fun - gap / len(adversary)) < 1e-8,
            "Minimax certificate failed",
        )
        groups[name] = {
            "scenarios": len(panel),
            "v32_below_optimum": int(sum(regret[:, 0] > 0)),
            "worst_pure_loss_per_128": regret.max(axis=0).tolist(),
            "mix_R_B_S": weights.tolist(),
            "max_expected_loss_per_128": worst / int(weights.sum()),
            "lower_bound_per_128": gap / len(adversary),
            "separate_solved": separate,
            "pooled_solved": separate - gap,
            "pooled_mass": len(pooled),
        }
    profile = lim.source_groups()
    results = [lim.compare(lim.special_cases((R, k)), 3)["v32"] for k in (B, S)]
    profile["v32"] = {
        "solved": sum(t.solved for t in results),
        "reads": sum(t.reads for t in results),
    }
    return {"grid": groups, "public_profiles": profile, "scenarios": rows}


def stopping():
    """Replay two narrowly specified alternatives using the frozen verifier."""
    anchor = d4.record(d4.ACCEPT, lim.END, "a", "x")
    x = dict(lim.VIEW[0], score="700", offer_id="x")
    examples = {}
    for day in (1, 3):
        later = d4.record(d4.CREATE, f"2016-01-0{day}T01:00:00Z", "z", "x")
        rows = [x, later, dict(anchor, time=None)]
        docs = {R: {"event_id": "a", "offer_id": "x", "time": lim.END}}
        auto = acq.session(rows, docs, 1)
        replay = manual(rows, docs, 1)
        require((replay["stop"] == "resolved") == (day == 3), "Wrong prefix after R")
        examples[f"unknown_anchor_day_{day}"] = [
            auto["stop"],
            auto["cost"],
            replay["stop"],
            replay["cost"],
        ]
    for owner, other in (("y", "x"), ("x", "y"), ("y", "y")):
        rows = [x, lim.VIEW[-1]]
        w = lim.World(owner, "700", "0", frozenset(lim.ACTIONS))
        docs = {k: w.reply(k) for k in POLICIES}
        docs[S]["offer_id"] = other
        auto = acq.session(rows, docs, 3, require_crosscheck=True)
        replay = manual(rows, docs, 3, require_crosscheck=True)
        require(
            replay["stop"] == ("conflict" if owner != other else "refer"),
            "Wrong cross-check",
        )
        examples[f"crosscheck_{owner}_{other}"] = [
            auto["stop"],
            auto["cost"],
            replay["stop"],
            replay["cost"],
        ]
    return examples


def witness_panel():
    t = "2016-01-01T00:01:00Z"
    a = d4.record(d4.ACCEPT, "2016-01-01T00:03:00Z", "a", "x")
    records = [
        d4.record(d4.CREATE, t, e, o, s)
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
    for (one, two), accept in product(
        combinations_with_replacement(records, 2), variants
    ):
        rows = [one, two, accept]
        yield rows, evidence.assess(rows)[0], sql.check(rows)


def dependence():
    # Pointwise upper bound for the uniform mixture against *any* prior on the 16 worlds.
    loss = max(
        3 * int(w.proved(lim.ACTIONS)) - sum(trial(w, k)[0] for k in POLICIES)
        for w in WORLDS
    )
    pooled = lim.online_bound(lim.special_cases(POLICIES), 3).solved
    separate = sum(lim.online_bound(lim.special_cases([k]), 3).solved for k in POLICIES)
    require(
        loss == 1 and (separate - pooled) * 3 == 6 * loss, "Dependent-case bound failed"
    )
    examples = {}
    # Same marginal 1/2 for every source in both fixtures.
    for name, blocks in (("BS_or_R", ({B, S}, {R})), ("RB_or_S", ({R, B}, {S}))):
        worlds = [w for w in WORLDS if w.available.intersection(POLICIES) in blocks]
        require(len(worlds) == 4, "Unexpected panel")
        examples[name] = [sum(trial(w, k)[0] for w in worlds) for k in POLICIES]
    return {
        "max_loss_numerator_over_three": loss,
        "pooled_solved_of_six": pooled,
        "separate_solved_of_six": separate,
        "same_marginals_R_B_S_of_four": examples,
    }


def sufficient(cited, allowed, alternatives):
    """Positive support only. The caller checks all visible rows for counterevidence."""
    refs = set(cited)
    return (
        len(refs) == len(cited)
        and refs <= allowed
        and any(group and group <= refs for group in alternatives)
    )


def proof_checks():
    n = different = minimal_kg = minimal_sql = 0
    diagnostics = Counter()
    kg_only = Counter()
    sql_only = Counter()
    for rows, kg, db in witness_panel():
        n += 1
        require(kg["status"] == db["status"], "Status mismatch")
        left, right = set(kg["gaps"]), set(db["gaps"])
        if left != right:
            diagnostics[kg["status"]] += 1
            diagnostics["no_common_conflict"] += not any(
                reason.startswith("conflicting_") for reason in left & right
            )
            diagnostics["also_distinct_witnesses"] += set(kg["witnesses"]) != set(
                db["witnesses"]
            )
            kg_only.update(left - right)
            sql_only.update(right - left)
        if set(kg["witnesses"]) == set(db["witnesses"]):
            continue
        different += 1
        # This independent certificate is specific to the BPIC alias collision,
        # not a general rule that EventID must equal OfferID.
        partial, other, anchor = rows
        owner = anchor["offer_id"]
        require(
            owner
            and partial["event_id"] == other["event_id"] == owner
            and partial["offer_id"] is None
            and other["offer_id"] not in (None, owner)
            and kg["status"] == "CONFLICT"
            and "conflicting_owner" in left & right,
            "New kind of disagreement",
        )
        core = {"row:1", "row:2"}
        allowed = core | {"row:0"}
        for answer in (kg, db):
            require(sufficient(answer["witnesses"], allowed, [core]), "Missing core")
        minimal_kg += set(kg["witnesses"]) == core
        minimal_sql += set(db["witnesses"]) == core
        # Check both engines on the core and removal of the competing owner.
        for reduced, expected in ((rows[1:], True), (rows[::2], False)):
            for answer in (evidence.assess(reduced)[0], sql.check(reduced)):
                require(
                    (answer["status"] == "CONFLICT") == expected,
                    "Counterfactual failed",
                )
    require(n == 3330 and different == 27, "Unexpected panel size")
    # A different reason, conflicting scores, requires two observed sides AND anchor.
    both = {"row:0", "row:1", "row:2"}
    for rejected in (
        ["row:0", "row:2"],
        ["row:1", "row:2"],
        [*both, "row:3"],
        [*both, "row:1"],
    ):
        require(not sufficient(rejected, both, [both]), "Invalid evidence accepted")
    require(sufficient(list(both), both, [both]), "Lost complete pair")
    return {
        "total": n,
        "distinct_witnesses": different,
        "different_reasons": diagnostics,
        "kg_only_reasons": kg_only,
        "sql_only_reasons": sql_only,
        "sufficient_both": different,
        "minimal_kg": minimal_kg,
        "minimal_sql": minimal_sql,
    }


def scoped_fixtures():
    """Test a lossless transport, not the deployed queue. Gold expectations are explicit."""
    import pandas as pd

    first = dict(
        lim.VIEW[0],
        event_id="b",
        offer_id="x",
        score="700",
        source="A",
        version="1",
        case_id="demo",
    )
    anchor = dict(lim.VIEW[-1], offer_id="x", source="A", version="1", case_id="demo")
    fixtures = [
        ("partial", {"offer_id": None}, "POSITIVE"),
        ("separate_id", {"event_id": "c", "score": "0"}, "CONFLICT"),
        ("other_source", {"offer_id": "y", "score": "0", "source": "B"}, "POSITIVE"),
        ("other_version", {"offer_id": "y", "score": "0", "version": "2"}, "POSITIVE"),
        ("no_time", {"time": None, "score": "0"}, "CONFLICT"),
    ]

    def key(row):
        return tuple(row[k] for k in ("case_id", "source", "version", "event_id"))

    def transport(rows):
        data = pd.DataFrame(rows).to_parquet(index=False)
        frame = pd.read_parquet(BytesIO(data))
        restored = frame.astype(object).where(frame.notna(), None).to_dict("records")
        require(restored == rows, "Parquet round-trip changed evidence")
        return restored

    out = {}
    for name, change, expected in fixtures:
        rows = transport([first, dict(first, **change), anchor])
        require(
            (key(rows[0]) == key(rows[1])) == (name in ("partial", "no_time")),
            "Wrong record scope",
        )
        for result in (evidence.assess(rows)[0], sql.check(rows)):
            require(result["status"] == expected, "Unexpected check with intact scope")
        out[name] = expected
        if name in ("other_source", "other_version"):
            stripped = [
                {k: v for k, v in r.items() if k not in ("source", "version")}
                for r in rows
            ]
            require(
                evidence.assess(stripped)[0]["status"] == "CONFLICT",
                "Lost negative control",
            )
        if name == "no_time":
            # Only a coordinator may see these hypothetical placements.
            answers = set()
            for time in (lim.T, lim.END, "2016-01-03T00:00:00Z"):
                alternative = [rows[0], dict(rows[1], time=time), rows[2]]
                answers.add(evidence.assess(alternative)[0]["status"])
            require(answers == {"POSITIVE", "CONFLICT"}, "Time sensitivity changed")
            out["hypothetical_placements"] = sorted(answers)
    return out


def view_graph(events):
    """Single-source masked equality graph. Retain time and multiplicity, ignore spelling."""
    g = nx.DiGraph()
    for i, row in enumerate(dataset.blind(events)):
        node = ("event", i)
        g.add_node(
            node, color=("event", row["activity"], row["time"], row["lifecycle"])
        )
        for role in ("event_id", "offer_id"):
            if row[role] is None:
                continue
            key = ("id", row[role])
            link = (role, i)
            g.add_node(key, color=("id",))
            g.add_node(link, color=(role,))
            g.add_edge(node, link)
            g.add_edge(link, key)
    return g


def equivalent(a, b):
    return nx.is_isomorphic(a, b, node_match=lambda x, y: x["color"] == y["color"])


def alias_checks():
    rows = [
        *lim.VIEW[:2],
        d4.record(d4.RETURN, "2016-01-01T12:00:00Z", "r", "x"),
        lim.VIEW[-1],
    ]
    original = view_graph(rows)
    aliases = {"x": "y", "y": "x"}
    renamed = [
        dict(
            row,
            **{
                key: aliases.get(row[key], row[key]) for key in ("event_id", "offer_id")
            },
        )
        for row in rows
    ]
    changed = list(renamed)
    changed[2] = dict(changed[2], offer_id="unmatched")
    require(
        equivalent(original, view_graph([renamed[1], renamed[0], *renamed[2:]]))
        and equivalent(original, view_graph([dict(row, score="0") for row in rows]))
        and not equivalent(original, view_graph(changed))
        and not equivalent(original, view_graph(rows + [rows[0]])),
        "Isomorphism failure",
    )
    return {
        "rename_and_swap": True,
        "hidden_score_ignored": True,
        "changed_edge_detected": True,
        "extra_occurrence_detected": True,
    }


def verified(items, rows, ranks):
    if not ranks:
        raise ValueError("Missing ranking inputs")
    report = benchmark.score(items, rows, ranks=ranks)
    require(report["full_replay_verified"], "Unverified predictions")
    return report


def dev_metrics():
    items, design = dataset.cohort(d4.DEV_LOG, "dev", [])
    require(
        design["private_reference_sha256"]
        == common.read(common.ROOT / "configs/loan_v32_protocol.json")["dev_reference"],
        "Dev drift",
    )
    dest = release.BASE / "dev/results"
    rows = common.lines(dest / "predictions.jsonl")
    ranks = common.read(dest / "rankings.json")
    report = verified(items, rows, ranks)
    bad = deepcopy(rows[:1])
    bad[0]["masked"]["B2"]["candidates"] = [items[0]["owner"]]
    for proposed in (None, ranks):
        try:
            verified(items[:1], bad, proposed)
        except ValueError:
            continue
        raise ValueError("Changed B2 accepted")
    buckets = defaultdict(list)
    pairs = 0
    counts = {m: Counter() for m in rows[0]["masked"]}
    for item, row in zip(items, rows, strict=True):
        g = view_graph(item["events"])
        key = frozenset(Counter(nx.get_node_attributes(g, "color").values()).items())
        pairs += sum(equivalent(g, prior) for prior in buckets[key])
        buckets[key].append(g)
        for method, p in row["masked"].items():
            c = p["candidates"]
            hit = benchmark.ranking_hit(c, item["owner"], p["tied"])["top1"]
            counts[method].update(
                proposed=int(bool(c)), tied=int(p["tied"]), top1=int(hit)
            )
    result = {}
    for m, k in counts.items():
        require(report["ranking"]["all"][m]["top1"] == k["top1"], "Different top1")
        n = k["proposed"]
        result[m] = dict(
            k,
            abstained=len(rows) - n,
            coverage=n / len(rows),
            conditional_top1=k["top1"] / n if n else None,
            overall_top1=k["top1"] / len(rows),
        )
    return {
        "dev_queries": len(rows),
        "replay": True,
        "rejected_changed_B2": True,
        "equivalent_pairs": pairs,
        "ranking": result,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--dev", action="store_true", help="Also replay pinned development predictions"
    )
    args = parser.parse_args()
    out = {
        "lock": release.check(LOCK),
        "availability": solve_grid(),
        "dependence": dependence(),
        "stopping": stopping(),
        "evidence": proof_checks(),
        "transport_control": scoped_fixtures(),
        "aliases": alias_checks(),
    }
    if args.dev:
        out["dev"] = dev_metrics()
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
