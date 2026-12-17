"""Independent, one-query calls. The legacy retrieval methods get the same visible fields."""

from collections import Counter, defaultdict
from decimal import Decimal
from itertools import product

from src.loan_v3 import common, d4, experiment

from . import acquisition as acq
from .dataset import blind
from .evidence import assess

BUDGET = common.CONFIG["budget"]


def ranking_hit(candidates, owner, tied=False):
    if (
        not isinstance(candidates, list)
        or len(candidates) > BUDGET
        or not all(isinstance(x, str) and x.strip() for x in candidates)
        or len(set(candidates)) != len(candidates)
    ):
        raise ValueError("Invalid or over-budget ranking")
    return {
        "top1": not tied and candidates[:1] == [owner],
        "recall": owner in candidates,
    }


def _control(events):
    returned = [r["offer_id"] for r in events if r["activity"] == d4.RETURN]
    owner = returned[-1] if returned else None
    acceptance = next((r for r in events if r["activity"] == d4.ACCEPT), None)
    if not acceptance:
        return experiment.row("NOT_ACTIVATED")
    if not acceptance["offer_id"]:
        return experiment.row(candidates=[owner] if owner else [])
    matches = [
        r for r in events if r["activity"] == d4.CREATE and r["event_id"] == owner
    ]
    if len(matches) > 1:
        return experiment.row("CONFLICT")
    if not matches or not matches[0]["time"] or matches[0]["score"] is None:
        return experiment.row()
    if matches[0]["offer_id"]:
        return experiment.row("CONFLICT")
    return experiment.row(
        "POSITIVE" if Decimal(matches[0]["score"]) > 0 else "ZERO", owner
    )


def predict_one(events, ranks):
    # The SQL database is destroyed after this call. Never hand an iterator over siblings to a method.
    sample = {"uid": common.key("query", events), "events": events}
    result = next(experiment.predict([sample], ranks))["methods"]
    result["last_return"] = _control(events)
    for name, semantic in (("B5", None), ("B6", ranks["support"])):
        proof = assess(events, semantic)[0]
        result[name] = experiment.bounded(proof)
    if any(
        result["B5"][k] != result["B6"][k]
        for k in ("status", "confirmed", "witnesses", "requests", "gaps")
    ):
        raise ValueError("Neural ranking changed a proof")
    return result


def _synthetic(x, y, first, owner, flaw):
    scores = {"x": x, "y": y}
    events = []

    def add(activity, eid, oid=None, score=None):
        events.append(
            d4.record(activity, f"2016-01-01T00:{len(events):02d}:00Z", eid, oid, score)
        )

    for o in ("x", "y"):
        add(d4.CREATE, o, score=str(scores[o]))
        add("O_Created", "created-" + o, o)
        add("O_Sent (mail and online)", "sent-" + o, o)
    for o in (first, "y" if first == "x" else "x"):
        add(d4.RETURN, "ret-" + o, o)
    target = events[0]
    if flaw in ("time", "both"):
        target["time"] = None
    if flaw in ("score", "both"):
        target["score"] = None
    if flaw == "conflict":
        events.insert(1, dict(target, score="0" if x else "700"))
    add(d4.ACCEPT, "a", owner)
    # Keep original fields and timing identical across a pair except the acceptance owner.
    return d4.project(events, common.key(x, y, first, flaw))[0]


def synthetic(ranks):
    totals = defaultdict(Counter)
    by_type = defaultdict(lambda: defaultdict(Counter))
    requests = Counter()
    for x, y, first, flaw in product(
        (0, 700), (0, 700), "xy", ("clean", "score", "time", "both", "conflict")
    ):
        paired = defaultdict(list)
        left = None
        for owner in "xy":
            events = _synthetic(x, y, first, owner, flaw)

            def without_owner(rows):
                return [
                    dict(e, offer_id=None) if e["activity"] == d4.ACCEPT else e
                    for e in rows
                ]

            if left is not None and without_owner(left) != without_owner(events):
                raise ValueError("Non-identical shapes in a pair")
            left = events
            index = next(i for i, e in enumerate(events) if e["activity"] == d4.ACCEPT)
            actual = events[index]["offer_id"]
            matching = {
                f"row:{i}"
                for i, r in enumerate(events)
                if r["activity"] == d4.CREATE and r["event_id"] == actual
            }
            expected_witnesses = matching | {f"row:{index}"}
            expected = "POSITIVE" if (x if owner == "x" else y) else "ZERO"
            gap = flaw if owner == "x" else "clean"
            if gap != "clean":
                expected = "CONFLICT" if gap == "conflict" else "INSUFFICIENT"
            for name, p in predict_one(events, ranks).items():
                if name in ("latest", "one_returned"):
                    continue
                correct = p["status"] == expected
                supported = correct and p["confirmed"] == actual
                m = totals[name]
                m["queries"] += 1
                m["status"] += correct
                m["owner_and_status"] += supported
                m["unsafe"] += p["status"] in ("POSITIVE", "ZERO") and not supported
                paired[name].append(supported)
                if name in ("B5", "B6"):
                    m["exact_witnesses"] += (
                        supported and set(p["witnesses"]) == expected_witnesses
                    )
                    plans = {
                        "time": [
                            ["dated_creation"],
                            ["source_timestamp", "event_binding"],
                        ],
                        "score": [["original_score"]],
                        "conflict": [["reconciled_score"]],
                        "both": [
                            ["dated_creation", "original_score"],
                            ["event_binding", "source_timestamp", "original_score"],
                        ],
                        "clean": [],
                    }
                    if gap != "clean":
                        requests[name + "_needed"] += 1
                        requests[name + "_exact"] += {
                            frozenset(r) for r in p["requests"]
                        } == {frozenset(r) for r in plans[gap]}
        for name, ok in paired.items():
            for m in (totals[name], by_type[flaw][name]):
                m["pairs"] += 1
                m["both_correct"] += all(ok)
    return {
        "methods": dict(totals),
        "by_type": {k: dict(v) for k, v in by_type.items()},
        "requests": requests,
    }


def predictions(records, ranks):
    for item in records:
        source = item["events"]
        hidden = blind(source)
        # Lock all score-free orders first, before exposing any values.
        masked = predict_one(hidden, ranks)
        orders = {
            name: {"candidates": p["candidates"], "tied": p.get("top_tied", False)}
            for name, p in masked.items()
        }
        full = [e.copy() for e in source]
        for e in full:
            if e["activity"] == d4.ACCEPT:
                e["offer_id"] = None
        candidates = [
            e
            for e in full
            if e["activity"] == d4.CREATE and e["lifecycle"] == "complete"
        ]
        positive = [
            e for e in candidates if e["score"] is not None and Decimal(e["score"]) > 0
        ]
        pick = candidates if len(candidates) == 1 else positive
        retrospective = [pick[0]["event_id"]] if len(pick) == 1 else []
        documents = acq.vault(source)
        policies = {}
        for policy in (
            "fixed",
            "fixed_return",
            "checklist",
            "adaptive",
            "adaptive_sql",
        ):

            def sql(rows):
                answer = predict_one(rows, ranks)["sql_guard"]
                return dict(
                    answer,
                    gaps=[
                        "identity"
                        if any(
                            e["activity"] == d4.ACCEPT and not e["offer_id"]
                            for e in rows
                        )
                        else "score"
                    ]
                    if answer["status"] == "INSUFFICIENT"
                    else [],
                )

            outcome = acq.session(
                hidden,
                documents,
                2,
                "adaptive" if policy == "adaptive_sql" else policy,
                sql if policy == "adaptive_sql" else None,
            )
            policies[policy] = {
                "cost": outcome["cost"],
                "stop": outcome["stop"],
                "status": outcome["proof"]["status"],
                "confirmed": outcome["proof"]["confirmed"],
                "history": outcome["history"],
            }
        yield {
            "uid": common.key("query", hidden),
            "natural": predict_one(source, ranks),
            "masked": orders,
            "score_aware": retrospective,
            "policies": policies,
        }


def score(records, rows):
    if len(records) != len(rows) or len({r["uid"] for r in rows}) != len(rows):
        raise ValueError("Duplicate or missing predictions")
    technical = defaultdict(Counter)
    rankings = defaultdict(lambda: defaultdict(Counter))
    policies = defaultdict(Counter)
    for item, row in zip(records, rows, strict=True):
        view = blind(item["events"])
        if row["uid"] != common.key("query", view):
            raise ValueError("Prediction belongs to another query")
        owner = item["owner"]
        n = sum(
            e["activity"] == d4.CREATE and e["lifecycle"] == "complete" for e in view
        )
        for m, p in row["natural"].items():
            ranking_hit(p["candidates"], owner)
            if m not in ("latest", "one_returned"):
                technical[m]["n"] += 1
                technical[m]["status"] += p["status"] == item["status"]
                technical[m]["owner_and_status"] += (
                    p["confirmed"] == owner and p["status"] == item["status"]
                )
        for m, p in (
            row["masked"]
            | {"positive_only_with_scores": {"candidates": row["score_aware"]}}
        ).items():
            hits = ranking_hit(p["candidates"], owner, p.get("tied", False))
            for group in ("all", "multi" if n > 1 else "single"):
                rankings[group][m].update(n=1, **hits)
        lower = acq.minimum_reads(view, acq.vault(item["events"]), 2)
        for name, p in row["policies"].items():
            solved = p["status"] == item["status"] and p["confirmed"] == owner
            policies[name].update(
                n=1,
                solved=solved,
                opens=p["cost"],
                unsafe=p["stop"] == "resolved" and not solved,
                referred=p["stop"] != "resolved",
                excess_on_solved=p["cost"] - lower
                if solved and lower is not None
                else 0,
            )
    return {
        "natural": dict(technical),
        "ranking": {k: dict(v) for k, v in rankings.items()},
        "simulated_opening": dict(policies),
    }
