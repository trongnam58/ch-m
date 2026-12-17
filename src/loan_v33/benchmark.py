"""Strictly replayed technical benchmark, with abstention and paired outcomes."""

from collections import Counter, defaultdict
from itertools import combinations

from src.loan_v3 import common, d4, experiment
from src.loan_v32.benchmark import (
    _PLANS,
    PROOFS,
    RANK_ONLY,
    _event_id_pairs,
    _last_return,
    _owner_pairs,
    _position_only,
    _reference,
    _score_aware,
    _sign_view,
    _without_variable,
    ranking_hit,
)

from . import RANKING_K, READ_BUDGET
from . import acquisition as acq
from .dataset import blind
from .evidence import assess, is_anchor, relational

POLICIES = ("fixed", "fixed_return", "checklist", "adaptive", "adaptive_sql")


def predict_one(events, ranks):
    if RANKING_K != experiment.BUDGET:
        raise ValueError("Ranking budget differs from the frozen baselines")
    # B1–B4 and exact_name read only score signs. B5, B6 and the SQL proof
    # below must keep the original values to detect disagreements such as 700/701.
    signs = _sign_view(events)
    sample = {"uid": common.key("query", signs), "events": signs}
    methods = next(experiment.predict([sample], ranks))["methods"]
    methods["last_return"] = _last_return(events)
    methods["sql_guard"] = relational(events)
    for name, semantic in (("B5", None), ("B6", ranks["support"])):
        (proof,) = assess(events, semantic)
        methods[name] = experiment.bounded(proof)
    if any(
        methods["B5"][key] != methods["B6"][key]
        for key in (
            "status",
            "confirmed",
            "witnesses",
            "requests",
            "gaps",
            "possible_signals",
        )
    ):
        raise ValueError("Neural ranking changed a proof")
    return methods


def _policies(view, documents, budget):
    policies = {}
    for name in POLICIES:
        use_sql = name == "adaptive_sql"
        result = acq.session(
            view,
            documents,
            budget,
            "adaptive" if use_sql else name,
            relational if use_sql else None,
        )
        proof = result["proof"]
        policies[name] = {
            "cost": result["cost"],
            "stop": result["stop"],
            "status": proof["status"],
            "confirmed": proof["confirmed"],
            "history": result["history"],
            "witnesses": proof["witnesses"],
            "document_witnesses": proof.get("document_witnesses", []),
        }
    return policies


def predictions(records, ranks, *, budget=READ_BUDGET):
    if type(budget) is not int or budget < 0:
        raise ValueError("Invalid read budget")
    for item in records:
        source = item["events"]
        view = blind(source)
        masked = predict_one(view, ranks)
        orders = {
            m: {"candidates": p["candidates"], "tied": p.get("top_tied", False)}
            for m, p in masked.items()
        }
        yield {
            "uid": common.key("query", view),
            "read_budget": budget,
            "ranking_k": RANKING_K,
            "masked": orders,
            "natural": predict_one(source, ranks),
            "score_aware": _score_aware(source),
            "policies": _policies(view, acq.vault(source), budget),
        }


def inspect_rows(rows):
    """Unauthenticated exploration never returns accuracy or considers true owners."""
    return {
        "verified": False,
        "rows": len(rows),
        "proposals": dict(
            Counter(
                m for row in rows for m, p in row["masked"].items() if p["candidates"]
            )
        ),
    }


def score(records, rows, *, budget=READ_BUDGET, ranks=None):
    """Always replay every opening from source. Release callers also supply ranks."""
    if not ranks:
        raise ValueError("Verified scoring requires ranking inputs")
    if type(budget) is not int or budget < 0:
        raise ValueError("Invalid read budget")
    if (
        len(records) != len(rows)
        or any(
            not isinstance(r, dict) or not isinstance(r.get("uid"), str) for r in rows
        )
        or len({r["uid"] for r in rows}) != len(rows)
    ):
        raise ValueError("Duplicate or missing predictions")
    technical = defaultdict(Counter)
    rankings = defaultdict(lambda: defaultdict(Counter))
    policies = defaultdict(Counter)
    contrasts = defaultdict(Counter)
    paired = defaultdict(Counter)
    for item, row in zip(records, rows, strict=True):
        source = item["events"]
        view, documents = blind(source), acq.vault(source)
        expected_row = next(predictions([item], ranks, budget=budget))
        if common.encode(expected_row) != common.encode(row):
            raise ValueError("Prediction replay failed")
        owner = item["owner"]
        expected = _reference(item)
        n = sum(
            e["activity"] == d4.CREATE and e["lifecycle"] == "complete" for e in view
        )
        for name, p in row["natural"].items():
            if name in RANK_ONLY:
                continue
            correct = p["status"] == item["status"]
            supported = correct and p["confirmed"] == owner
            technical[name].update(
                n=1, status=int(correct), owner_and_status=int(supported)
            )
            if name in PROOFS:
                technical[name]["exact_witnesses"] += (
                    supported and set(p["witnesses"]) == expected
                )
        orders = row["masked"] | {
            "positive_only_with_scores": {"candidates": row["score_aware"]}
        }
        hits = {}
        for name, p in orders.items():
            hit = ranking_hit(p["candidates"], owner, p.get("tied", False))
            hits[name] = hit["top1"]
            for group in ("all", "multi" if n > 1 else "single"):
                rankings[group][name].update(
                    n=1,
                    top1=int(hit["top1"]),
                    recall=int(hit["recall"]),
                    proposed=int(bool(p["candidates"])),
                    tied=int(p.get("tied", False)),
                )
        for other in ("B5", "last_return", "latest"):
            key = f"B6_vs_{other}"
            paired[key].update(
                wins=int(hits["B6"] and not hits[other]),
                losses=int(hits[other] and not hits["B6"]),
                equal=int(hits[other] == hits["B6"]),
            )
        lower = acq.minimum_reads(view, documents, budget)
        for name, p in row["policies"].items():
            resolved = p["stop"] == "resolved"
            solved = (
                resolved
                and p["status"] == item["status"]
                and p["confirmed"] == owner
                and set(p["witnesses"]) == expected
            )
            if solved and (lower is None or lower > p["cost"]):
                raise ValueError("Solved policy contradicts the minimum cost")
            policies[name].update(
                n=1,
                solved=int(solved),
                opens=p["cost"],
                unsafe=int(resolved and not solved),
                referred=int(not resolved),
                infeasible=int(lower is None),
                excess_on_solved=p["cost"] - lower if solved else 0,
            )
        for a, b in combinations(POLICIES, 2):
            left, right = row["policies"][a], row["policies"][b]
            x, y = ([step["request"] for step in p["history"]] for p in (left, right))
            contrasts[f"{a}_vs_{b}"].update(
                n=1,
                different_actions=int(x != y),
                different_stops=int(left["stop"] != right["stop"]),
                different_costs=int(left["cost"] != right["cost"]),
            )
    for cohort in rankings.values():
        for summary in cohort.values():
            proposals = summary["proposed"]
            summary.update(abstained=summary["n"] - proposals)
            summary["coverage"] = proposals / summary["n"]
            summary["overall_top1"] = summary["top1"] / summary["n"]
            summary["conditional_top1"] = (
                summary["top1"] / proposals if proposals else None
            )
    return {
        "paired_top1": dict(paired),
        "natural": dict(technical),
        "ranking": {k: dict(v) for k, v in rankings.items()},
        "simulated_opening": dict(policies),
        "policy_contrasts": dict(contrasts),
        "budgets": {"ranking_k": RANKING_K, "read_budget": budget},
        "full_replay_verified": ranks is not None,
    }


def _panel(pairs, ranks, *, swap_ids=False):
    totals = defaultdict(Counter)
    by_type = defaultdict(lambda: defaultdict(Counter))
    requests = Counter()
    pair_count = 0
    for kind, pair in pairs:
        pair_count += 1
        (a, _, _), (b, _, _) = pair
        if a == b or _without_variable(a, swap_ids) != _without_variable(b, swap_ids):
            raise ValueError("Invalid paired observations")
        outcomes = defaultdict(list)
        for events, score_value, gap in pair:
            anchor = next(i for i, e in enumerate(events) if is_anchor(e))
            actual = events[anchor]["offer_id"]
            required = {
                f"row:{i}"
                for i, e in enumerate(events)
                if is_anchor(e)
                or e["activity"] == d4.CREATE
                and e["event_id"] == actual
            }
            expected = "POSITIVE" if score_value else "ZERO"
            if gap != "clean":
                expected = "CONFLICT" if gap == "conflict" else "INSUFFICIENT"
            results = predict_one(events, ranks)
            results["position"] = _position_only(_without_variable(events, True))
            for name, p in results.items():
                if name in RANK_ONLY:
                    continue
                correct = p["status"] == expected
                supported = correct and p["confirmed"] == actual
                exact = supported and set(p.get("witnesses", ())) == required
                m = totals[name]
                m.update(
                    queries=1,
                    status=int(correct),
                    owner_and_status=int(supported),
                    unsafe=int(p["status"] in ("POSITIVE", "ZERO") and not supported),
                )
                if "witnesses" in p:
                    m["exact_witnesses"] += exact
                outcomes[name].append((supported, exact))
                if name in ("B5", "B6") and gap != "clean":
                    requests[name + "_needed"] += 1
                    requests[name + "_exact"] += set(
                        map(frozenset, p["requests"])
                    ) == set(map(frozenset, _PLANS[gap]))
        for name, results in outcomes.items():
            for m in (totals[name], by_type[kind][name]):
                m["pairs"] += 1
                m["both_correct"] += all(ok for ok, _ in results)
                if name in PROOFS or name == "position":
                    m["both_exact"] += all(exact for _, exact in results)
    return {
        "pairs": pair_count,
        "methods": dict(totals),
        "by_type": {k: dict(v) for k, v in by_type.items()},
        "requests": requests,
    }


def synthetic(ranks):
    """Keep panels separate. Their variants share underlying scenarios."""
    orig = _panel(_owner_pairs(False), ranks)
    interleaved = _panel(_owner_pairs(True), ranks)
    swapped = _panel(_event_id_pairs(), ranks, swap_ids=True)
    return {
        **orig,
        "interleaved": interleaved,
        "event_id_pairs": swapped,
        "position_control": {
            name: dict(panel["methods"]["position"])
            for name, panel in (
                ("original", orig),
                ("interleaved", interleaved),
                ("event_id_pairs", swapped),
            )
        },
    }
