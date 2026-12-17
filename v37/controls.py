"""A single row-level ledger for every masked last-return comparison."""

from collections import Counter
from copy import deepcopy

from src.loan_v3 import common, d4
from src.loan_v3.reasoning import timestamp
from src.loan_v35 import benchmark, dataset
from src.loan_v35.evidence import is_anchor
from src.loan_v35.timing import competing
from src.loan_v36 import controls as old

from . import PROTOCOL


def candidate(view):
    anchors = [e for e in view if is_anchor(e)]
    if len(anchors) != 1 or (stop := timestamp(anchors[0]["time"])) is None:
        return None
    band = old.latest_returns(view, stop)
    if not band:
        return None
    owner = band[0]["offer_id"]
    creations = [
        e
        for e in view
        if e["activity"] == d4.CREATE and owner in (e["event_id"], e["offer_id"])
    ]
    if (
        len(creations) != 1
        or creations[0]["event_id"] != owner
        or creations[0]["offer_id"] not in (None, owner)
    ):
        return None
    ids = Counter(e["event_id"] for e in view)
    if any(
        not isinstance(e["event_id"], str)
        or not e["event_id"].strip()
        or ids[e["event_id"]] != 1
        for e in [*band, *anchors, *creations]
    ):
        return None
    return old.candidate(view)


def ledger(items, predictions, ranks):
    for item, pred in zip(items, predictions, strict=True):
        masked = dataset.blind(item["events"])
        if pred["uid"] != common.key("query", masked):
            raise ValueError("Unpaired query")
        modes = {
            "natural": masked,
            "no_return": [e for e in masked if e["activity"] != d4.RETURN],
            "no_offer_links": [dict(e, offer_id=None) for e in masked],
        }
        queries = {}
        for mode in PROTOCOL["d4"]["panels"]:
            view = modes[mode]
            if mode == "natural":
                values = pred["masked"]
            else:
                raw = benchmark.predict_one(view, ranks)
                values = {
                    k: {"candidates": p["candidates"], "tied": p.get("top_tied", False)}
                    for k, p in raw.items()
                    if k in ("B6", "last_return")
                }
            proposed = candidate(view)
            queries[mode] = {
                "B6": values["B6"],
                "last_return_v35": values["last_return"],
                "last_return_v37": {
                    "candidates": [proposed] if proposed else [],
                    "tied": False,
                },
            }
        owner = candidate(masked)
        if owner and queries["natural"]["last_return_v35"]["candidates"] != [owner]:
            raise ValueError("Return policy and proposed owner disagree")
        policy = "fixed_return" if owner else "fixed"
        yield {
            "uid": pred["uid"],
            "competing": competing(masked),
            "candidate": owner,
            "chosen_policy": policy,
            "fixed_return": pred["policies"][policy],
            "queries": queries,
        }


def summarize(pairs, mode, method):
    scores = Counter(top1=0, recall=0, proposed=0, tied=0)
    contrasts = Counter(wins=0, losses=0, both_correct=0, both_wrong=0)
    for item, row in pairs:
        view = row["queries"][mode]
        p = view[method]

        def hit(name, view=view, item=item):
            x = view[name]
            return benchmark.ranking_hit(x["candidates"], item["owner"], x["tied"])

        current = hit(method)
        other = hit("B6")["top1"]
        correct = current["top1"]
        scores.update(
            top1=int(correct),
            recall=int(current["recall"]),
            proposed=int(bool(p["candidates"])),
            tied=int(p["tied"]),
        )
        contrasts[
            "both_correct"
            if correct and other
            else "wins"
            if other
            else "losses"
            if correct
            else "both_wrong"
        ] += 1
    n = len(pairs)
    count = scores["proposed"]
    scores["coverage"] = count / n if n else None
    scores["overall_top1"] = scores["top1"] / n if n else None
    scores["conditional_top1"] = scores["top1"] / count if count else None
    scores["wrong_per_proposal"] = (count - scores["top1"]) / count if count else None
    contrasts["difference"] = (
        (contrasts["wins"] - contrasts["losses"]) / n if n else None
    )
    return dict(scores), dict(contrasts)


def panel(items, predictions, ranks, baseline):
    records = list(ledger(items, predictions, ranks))
    study = deepcopy(baseline)
    plan = study["plan"]
    plan["comparators"] = [
        k for k in plan["comparators"] if k != "last_return"
    ] + PROTOCOL["d4"]["controls"]
    pairs = list(zip(items, records, strict=True))
    eligible = [p for p in pairs if p[1]["competing"]]
    for mode, panel in study["paired_panels"].items():
        if len(eligible) != panel["n"]:
            raise ValueError("Competing cohort changed")
        for name in PROTOCOL["d4"]["controls"]:
            stats, delta = summarize(eligible, mode, name)
            if name == "last_return_v35":
                past = panel["methods"].pop("last_return")
                if any(stats[k] != v for k, v in past.items()) or delta != panel[
                    "B6_vs"
                ].pop("last_return"):
                    raise ValueError("Lost historical predictions")
            panel["methods"][name] = stats
            panel["B6_vs"][name] = delta
    counts = {}
    for key, group in (("all", pairs), ("competing", eligible)):
        stats, _ = summarize(group, "natural", "last_return_v37")
        metrics = Counter(n=len(group))
        for item, row in group:
            policy = row["fixed_return"]
            resolved = policy["stop"] == "resolved"
            solved = bool(
                resolved
                and policy["status"] == item["status"]
                and policy["confirmed"] == item["owner"]
                and set(policy["witnesses"]) == old._reference(item)
            )
            metrics.update(
                withheld=int(
                    not row["candidate"]
                    and bool(row["queries"]["natural"]["last_return_v35"]["candidates"])
                ),
                fallback=int(row["chosen_policy"] == "fixed"),
                opens=policy["cost"],
                resolved=int(resolved),
                solved=int(solved),
                unsafe=int(resolved and not solved),
                referred=int(not resolved),
            )
        counts[key] = {**metrics, **stats}
    return records, study, counts
