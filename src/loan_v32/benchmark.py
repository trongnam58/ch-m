"""One blinded query per application, independent replay, paired mechanism tests."""

from collections import Counter, defaultdict
from decimal import Decimal
from itertools import combinations, product

from src.loan_v3 import common, d4, experiment
from src.loan_v3.reasoning import timestamp
from src.loan_v31.benchmark import _synthetic

from . import RANKING_K, READ_BUDGET, sql
from . import acquisition as acq
from .dataset import blind
from .evidence import assess, is_anchor, score_text

POLICIES = ("fixed", "fixed_return", "checklist", "adaptive", "adaptive_sql")
METHODS = set(experiment.METHODS + experiment.CONTROLS) | {"last_return"}
RANK_ONLY = {"latest", "one_returned"}
PROOFS = {"B5", "B6", "sql_guard"}


def ranking_hit(candidates, owner, tied=False):
    if (
        type(tied) is not bool
        or not isinstance(candidates, list)
        or len(candidates) > RANKING_K
        or not all(isinstance(x, str) and x.strip() for x in candidates)
        or len(set(candidates)) != len(candidates)
    ):
        raise ValueError("Invalid or over-budget ranking")
    return {
        "top1": not tied and candidates[:1] == [owner],
        "recall": owner in candidates,
    }


def _last_return(events):
    """Order-only baseline using the most recent complete return."""
    owner = next(
        (
            e["offer_id"]
            for e in reversed(events)
            if e["activity"] == d4.RETURN and e["lifecycle"] == "complete"
        ),
        None,
    )
    (a,) = (e for e in events if is_anchor(e))
    if not owner or not a["offer_id"]:
        return experiment.row(candidates=[owner] if owner else [])
    matches = [
        r
        for r in events
        if r["activity"] == d4.CREATE
        and r["lifecycle"] == "complete"
        and r["event_id"] == owner
    ]
    if len(matches) > 1:
        return experiment.row("CONFLICT")
    if not matches or not matches[0]["time"] or matches[0]["score"] is None:
        return experiment.row()
    if matches[0]["offer_id"] not in (None, owner):
        return experiment.row("CONFLICT")
    return experiment.row(
        "POSITIVE" if Decimal(matches[0]["score"]) > 0 else "ZERO", owner
    )


def _sign_view(events):
    """Protect the legacy sign-only controls against binary float underflow."""
    view = []
    for row in events:
        text = score_text(row["score"])
        value = None if text is None else "1" if Decimal(text) > 0 else "0"
        view.append(dict(row, score=value))
    return view


def predict_one(events, ranks):
    if RANKING_K != experiment.BUDGET:
        raise ValueError("Ranking budget differs from the frozen baselines")
    # B1–B4 and exact_name read only score signs. B5, B6 and the SQL proof
    # below must keep the original values to detect disagreements such as 700/701.
    signs = _sign_view(events)
    sample = {"uid": common.key("query", signs), "events": signs}
    methods = next(experiment.predict([sample], ranks))["methods"]
    methods["last_return"] = _last_return(events)
    methods["sql_guard"] = sql.check(events)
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
        relational = name == "adaptive_sql"
        result = acq.session(
            view,
            documents,
            budget,
            "adaptive" if relational else name,
            sql.check if relational else None,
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


def _score_aware(source):
    # This diagnostic alone has access to the original scores while ranking.
    candidates = [
        r for r in source if r["activity"] == d4.CREATE and r["lifecycle"] == "complete"
    ]
    if len(candidates) > 1:
        candidates = [
            r for r in candidates if r["score"] is not None and Decimal(r["score"]) > 0
        ]
    return [candidates[0]["event_id"]] if len(candidates) == 1 else []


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


def _validate(item, row, view, documents, budget, ranks):
    if set(row) != {
        "uid",
        "read_budget",
        "ranking_k",
        "masked",
        "natural",
        "score_aware",
        "policies",
    }:
        raise ValueError("Invalid prediction schema")
    if row["uid"] != common.key("query", view):
        raise ValueError("Prediction belongs to another query")
    if (
        type(row["read_budget"]) is not int
        or row["read_budget"] != budget
        or type(row["ranking_k"]) is not int
        or row["ranking_k"] != RANKING_K
    ):
        raise ValueError("Wrong prediction budget")
    if (
        not isinstance(row["natural"], dict)
        or not isinstance(row["masked"], dict)
        or set(row["natural"]) != METHODS
        or set(row["masked"]) != METHODS
    ):
        raise ValueError("Missing or unexpected method")
    for name, p in row["natural"].items():
        if (
            not isinstance(p, dict)
            or not {"candidates", "status", "confirmed"} <= p.keys()
            or name in PROOFS
            and not isinstance(p.get("witnesses"), list)
        ):
            raise ValueError("Invalid natural prediction")
        ranking_hit(p["candidates"], item["owner"])
    for p in row["masked"].values():
        if not isinstance(p, dict) or set(p) != {"candidates", "tied"}:
            raise ValueError("Invalid masked prediction")
        ranking_hit(p["candidates"], item["owner"], p["tied"])
    if row["score_aware"] != _score_aware(item["events"]):
        raise ValueError("Reference ranking changed")

    # Compare canonical JSON rather than Python equality (True == 1).
    if ranks is not None:
        expected = next(predictions([item], ranks, budget=budget))
        if common.encode(expected) != common.encode(row):
            raise ValueError("Prediction replay failed")
    else:
        replay = _policies(view, documents, budget)
        if common.encode(replay) != common.encode(row["policies"]):
            raise ValueError("Policy replay failed")


def _reference(item):
    """Reconstruct the two reference rows from the eligible, unmasked prefix."""
    events = item["events"]
    anchors = [(i, e) for i, e in enumerate(events) if is_anchor(e)]
    if len(anchors) != 1:
        raise ValueError("Invalid acceptance reference")
    i, a = anchors[0]
    owner = item["owner"]
    creates = [
        (j, e)
        for j, e in enumerate(events)
        if e["activity"] == d4.CREATE
        and e["lifecycle"] == "complete"
        and (e["offer_id"] or e["event_id"]) == owner
    ]
    if not owner or owner != a["offer_id"] or len(creates) != 1:
        raise ValueError("Invalid owner reference")
    j, c = creates[0]
    score = score_text(c["score"])
    if (
        score is None
        or not a["time"]
        or not c["time"]
        or timestamp(c["time"]) >= timestamp(a["time"])
        or item["status"] != ("POSITIVE" if Decimal(score) > 0 else "ZERO")
    ):
        raise ValueError("Invalid score or date reference")
    return {f"row:{i}", f"row:{j}"}


def score(records, rows, *, budget=READ_BUDGET, ranks=None):
    """Always replay every opening from source. Release callers also supply ranks."""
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
    for item, row in zip(records, rows, strict=True):
        source = item["events"]
        view, documents = blind(source), acq.vault(source)
        _validate(item, row, view, documents, budget, ranks)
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
        for name, p in orders.items():
            hit = ranking_hit(p["candidates"], owner, p.get("tied", False))
            for group in ("all", "multi" if n > 1 else "single"):
                rankings[group][name].update(
                    n=1, top1=int(hit["top1"]), recall=int(hit["recall"])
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
    return {
        "natural": dict(technical),
        "ranking": {k: dict(v) for k, v in rankings.items()},
        "simulated_opening": dict(policies),
        "policy_contrasts": dict(contrasts),
        "budgets": {"ranking_k": RANKING_K, "read_budget": budget},
        "full_replay_verified": ranks is not None,
    }


_PLANS = {
    "clean": [],
    "time": [["dated_creation"], ["source_timestamp", "event_binding"]],
    "score": [["original_score"]],
    "both": [
        ["dated_creation", "original_score"],
        ["event_binding", "source_timestamp", "original_score"],
    ],
    "conflict": [["reconciled_score"]],
}


def _interleave(events):
    """Create both offers before either O_Created, preserving each offer's chronology."""
    shifted = []
    for row in events:
        when = row["time"]
        if when:
            minute = int(when[14:16])
            minute = {1: 3, 2: 4, 3: 1, 4: 2}.get(minute, minute)
            when = f"2016-01-01T00:{minute:02d}:00Z"
        shifted.append(dict(row, time=when))
    return sorted(shifted, key=lambda r: (r["time"] is None, r["time"]))


def _position_only(events):
    """Negative control using row order and O_Created but no creation EventID."""
    anchor = next(i for i, r in enumerate(events) if is_anchor(r))
    marker = next(r for r in events if r["activity"] == "O_Created")
    owner = events[anchor]["offer_id"]
    first = owner == marker["offer_id"]
    creates = [i for i, r in enumerate(events) if r["activity"] == d4.CREATE]
    second = max(i for i in creates if events[i]["time"] is not None)
    chosen = [i for i in creates if (i != second) == first]
    r = events[chosen[0]]
    if len(chosen) > 1:
        status = "CONFLICT"
    elif r["time"] is None or r["score"] is None:
        status = "INSUFFICIENT"
    else:
        status = "POSITIVE" if Decimal(r["score"]) > 0 else "ZERO"
    return {
        "status": status,
        "confirmed": owner,
        "witnesses": [f"row:{i}" for i in [*chosen, anchor]],
    }


def _owner_pairs(interleaved):
    for x, y, first, flaw in product((0, 700), (0, 700), "xy", _PLANS):
        pair = []
        for owner in "xy":
            rows = _synthetic(x, y, first, owner, flaw)
            gap = flaw if owner == "x" else "clean"
            pair.append(
                (
                    _interleave(rows) if interleaved else rows,
                    x if owner == "x" else y,
                    gap,
                )
            )
        yield flaw, pair


def _event_id_pairs():
    """Swap only the two IDs, with both creations preceding the first state marker."""
    for (x, y), first, owner in product(
        ((0, 0), (0, 700), (700, 0), (700, 701)), "xy", "xy"
    ):
        rows = _interleave(_synthetic(x, y, first, owner, "clean"))
        left, right = (r["event_id"] for r in rows if r["activity"] == d4.CREATE)
        swap = {left: right, right: left}
        other = [
            dict(r, event_id=swap[r["event_id"]])
            if r["activity"] == d4.CREATE
            else dict(r)
            for r in rows
        ]
        sign = "same_sign" if bool(x) == bool(y) else "opposite_sign"
        a, b = (x, y) if owner == "x" else (y, x)
        yield sign, [(rows, a, "clean"), (other, b, "clean")]


def _without_variable(rows, swap_ids):
    if swap_ids:
        return [
            dict(r, event_id=None) if r["activity"] == d4.CREATE else r for r in rows
        ]
    return [dict(r, offer_id=None) if is_anchor(r) else r for r in rows]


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
