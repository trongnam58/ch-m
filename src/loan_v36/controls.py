"""Return-based controls over masked observations; ground truth enters scoring only."""

from collections import Counter

from src.loan_v3 import common, d4
from src.loan_v3.reasoning import timestamp
from src.loan_v32.benchmark import _reference
from src.loan_v35 import dataset
from src.loan_v35.evidence import is_anchor
from src.loan_v35.timing import competing, prior


def latest_returns(events, cutoff):
    if any(
        r["activity"] == d4.RETURN
        and r["lifecycle"] == "complete"
        and timestamp(r["time"]) is None
        for r in events
    ):
        return []
    completed = [r for r in events if r["activity"] == d4.RETURN and prior(r, cutoff)]
    if not completed:
        return []
    latest = max(timestamp(r["time"]) for r in completed)
    band = [r for r in completed if timestamp(r["time"]) == latest]
    owners = {r["offer_id"] for r in band}
    return (
        band
        if len(owners) == 1 and all(isinstance(o, str) and o.strip() for o in owners)
        else []
    )


def candidate(view):
    (anchor,) = (r for r in view if is_anchor(r))
    cutoff = timestamp(anchor["time"])
    band = latest_returns(view, cutoff)
    if not band:
        return None
    owner = band[0]["offer_id"]
    matches = [
        r
        for r in view
        if r["activity"] == d4.CREATE
        and prior(r, cutoff)
        and (r["offer_id"] or r["event_id"]) == owner
    ]
    if len(matches) != 1 or timestamp(matches[0]["time"]) >= timestamp(band[0]["time"]):
        return None
    return owner


def corrected(view, baseline):
    """Reuse the two recorded fixed policies, each replayed with the same budget."""
    if baseline["uid"] != common.key("query", view):
        raise ValueError("Wrong masked query")
    owner = candidate(view)
    policy = "fixed_return" if owner else "fixed"
    if owner and baseline["masked"]["last_return"]["candidates"] != [owner]:
        raise ValueError("Return control does not agree with the selected band")
    return {
        "uid": baseline["uid"],
        "candidate": owner,
        "chosen_policy": policy,
        "fixed_return": baseline["policies"][policy],
    }


def panel(items, predictions):
    rows = []
    counts = {"all": Counter(), "competing": Counter()}
    for item, pred in zip(items, predictions, strict=True):
        view = dataset.blind(item["events"])
        row = corrected(view, pred)
        rows.append(row)
        chosen = row["fixed_return"]
        resolved = chosen["stop"] == "resolved"
        solved = (
            resolved
            and chosen["status"] == item["status"]
            and chosen["confirmed"] == item["owner"]
            and set(chosen["witnesses"]) == _reference(item)
        )
        for group in ["all", "competing"] if competing(view) else ["all"]:
            counts[group].update(
                n=1,
                proposed=int(bool(row["candidate"])),
                top1=int(bool(row["candidate"]) and row["candidate"] == item["owner"]),
                withheld=int(
                    not row["candidate"]
                    and bool(pred["masked"]["last_return"]["candidates"])
                ),
                fallback=int(row["chosen_policy"] == "fixed"),
                opens=chosen["cost"],
                resolved=int(resolved),
                solved=int(solved),
                unsafe=int(resolved and not solved),
                referred=int(not resolved),
            )
    return rows, counts
