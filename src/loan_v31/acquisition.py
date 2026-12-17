"""Budgeted evidence retrieval. A receipt can supply multiple fields or be absent."""

from copy import deepcopy
from itertools import combinations

from src.loan_v3 import common, d4
from src.loan_v3.reasoning import clean, timestamp

from .evidence import assess, is_anchor, score_text

RECEIPT = "acceptance_record"
ALTERNATIVES = ("transaction_bridge", "signed_offer")


def menu(events, alternatives=False):
    ids = [
        e["event_id"]
        for e in events
        if e["activity"] == d4.CREATE and clean(e["event_id"])
    ]
    return (
        [RECEIPT]
        + ["creation/" + i for i in dict.fromkeys(reversed(ids))]
        + (list(ALTERNATIVES) if alternatives else [])
    )


def vault(source):
    """Build a simulation vault only from observed fields. No synthetic facts in dev."""
    docs = {}
    for e in source:
        if is_anchor(e):
            docs[RECEIPT] = {
                "event_id": e["event_id"],
                "offer_id": e["offer_id"],
                "time": e["time"],
            }
        if e["activity"] == d4.CREATE and e["event_id"]:
            docs["creation/" + e["event_id"]] = {
                "event_id": e["event_id"],
                "score": e["score"],
                "time": e["time"],
            }
    return docs


def _apply(events, action, doc):
    if doc is None:
        return "unavailable"
    receipt = action == RECEIPT
    activity = d4.ACCEPT if receipt else d4.CREATE
    keys = (
        {"offer_id", "time", "event_id"} if receipt else {"time", "score", "event_id"}
    )
    if not isinstance(doc, dict) or set(doc) - keys or not clean(doc.get("event_id")):
        raise ValueError("Invalid evidence fields")
    if not receipt and action != "creation/" + doc["event_id"]:
        raise ValueError("Document belongs to another offer")
    matches = [
        e
        for e in events
        if e["activity"] == activity and e["event_id"] == doc["event_id"]
    ]
    if len(matches) != 1:
        return "conflict"
    current = matches[0]
    patch = {}
    for field, value in doc.items():
        if not clean(value):
            continue
        if field == "score":
            if score_text(value) is None:
                raise ValueError("Invalid score")
            value = score_text(value)
        if field == "time":
            timestamp(value)
        old = current.get(field)
        if clean(old):
            if field == "time":
                same = timestamp(old) == timestamp(value)
            elif field == "score":
                from decimal import Decimal

                same = Decimal(str(old)) == Decimal(str(value))
            else:
                same = old == value
            if not same:
                return "conflict"
        else:
            patch[field] = value
    current.update(patch)
    return "updated" if patch else "no_new_fact"


def _link(events, action, doc, collected):
    """No anonymous signed offer can fill a missing acceptance on its own."""
    if doc is None:
        collected[action] = None
        return "unavailable"
    if not isinstance(doc, dict) or not clean(doc.get("transaction_id")):
        raise ValueError("Missing transaction identity")
    if action == "transaction_bridge":
        if set(doc) - {"transaction_id", "event_id", "time"} or not clean(
            doc.get("event_id")
        ):
            raise ValueError("Invalid bridge")
        if not any(is_anchor(e) and e["event_id"] == doc["event_id"] for e in events):
            return "conflict"
    elif set(doc) != {"transaction_id", "offer_id"} or not clean(doc["offer_id"]):
        raise ValueError("Invalid signed offer")
    collected[action] = doc
    bridge = collected.get("transaction_bridge")
    signed = collected.get("signed_offer")
    if not bridge or not signed:
        return "pending_link"
    if bridge["transaction_id"] != signed["transaction_id"]:
        return "conflict"
    return _apply(
        events,
        RECEIPT,
        {
            "event_id": bridge["event_id"],
            "time": bridge.get("time"),
            "offer_id": signed["offer_id"],
        },
    )


def suggest(events, proof, opened, collected=None, remaining=0):
    options = set(menu(events)) - set(opened)
    if proof["status"] != "INSUFFICIENT":
        return None
    (anchor,) = [e for e in events if is_anchor(e)]
    if not anchor["offer_id"] or not anchor["time"]:
        if RECEIPT in options:
            return RECEIPT
        if collected is not None and None not in collected.values():
            pending = [k for k in ALTERNATIVES if k not in collected]
            if pending and len(pending) <= remaining:
                return pending[0]
        return None
    wanted = "creation/" + anchor["offer_id"]
    return (
        wanted if wanted in options and set(proof["gaps"]) & {"time", "score"} else None
    )


def session(
    view, answers, budget, policy="adaptive", check=None, *, alternatives=False
):
    """Replay one independent technical review. The policy sees no unopened content."""
    if (
        type(budget) is not int
        or budget < 0
        or policy not in ("adaptive", "checklist", "fixed", "fixed_return", "manual")
    ):
        raise ValueError("Bad budget or policy")
    rows = deepcopy(view)
    if sum(is_anchor(e) for e in rows) != 1:
        raise ValueError("One acceptance required")
    offered = menu(rows, alternatives)
    collected = {} if alternatives else None
    fixed = offered[:budget]
    if policy == "fixed_return":
        last = next(
            (
                "creation/" + r["offer_id"]
                for r in reversed(rows)
                if r["activity"] == d4.RETURN and r["offer_id"]
            ),
            None,
        )
        if last in offered:
            fixed = ([RECEIPT, last] + [x for x in offered[1:] if x != last])[:budget]
    opened = []
    history = []

    def state():
        return check(rows) if check else assess(rows)[0]

    proof = state()
    initial = deepcopy(proof)
    if policy == "manual" and (not isinstance(answers, list) or len(answers) > budget):
        raise ValueError("Invalid manual review")
    while len(opened) < budget and proof["status"] == "INSUFFICIENT":
        if policy == "manual":
            if len(opened) == len(answers):
                break
            entry = answers[len(opened)]
            action = entry["request"]
            doc = entry["document"]
        else:
            if policy.startswith("fixed"):
                if len(opened) == len(fixed):
                    break
                action = fixed[len(opened)]
            elif policy == "checklist":
                (a,) = [e for e in rows if is_anchor(e)]
                action = (
                    RECEIPT
                    if not a["offer_id"] or not a["time"]
                    else "creation/" + a["offer_id"]
                )
            else:
                action = suggest(rows, proof, opened, collected, budget - len(opened))
            if action not in offered or action in opened:
                break
            doc = answers.get(action)
        if action not in offered or action in opened:
            raise ValueError("Duplicate or unknown request")
        opened.append(action)
        result = (
            _link(rows, action, doc, collected)
            if action in ALTERNATIVES
            else _apply(rows, action, doc)
        )
        proof = state()
        if result == "conflict":
            proof = dict(
                proof,
                status="CONFLICT",
                signal=None,
                confirmed=None,
                owner_verified=False,
                consistency="conflict",
                gaps=["contradictory_document"],
                requests=[],
            )
        history.append(
            {
                "request": action,
                "document_sha256": common.key(doc),
                "result": result,
                "status": proof["status"],
                "gaps": proof["gaps"],
            }
        )
    if policy == "manual" and len(opened) != len(answers):
        raise ValueError("Answer supplied after stop")
    next_step = (
        suggest(rows, proof, opened, collected, budget - len(opened))
        if len(opened) < budget
        else None
    )
    stop = (
        "resolved"
        if proof["status"] in ("POSITIVE", "ZERO")
        else "conflict"
        if proof["status"] == "CONFLICT"
        else "budget"
        if len(opened) >= budget
        else "ask"
        if next_step
        else "refer"
    )
    return {
        "initial": initial,
        "proof": proof,
        "history": history,
        "cost": len(opened),
        "next": next_step,
        "stop": stop,
        "legal_decisions_added": 0,
    }


def minimum_reads(view, documents, budget):
    """Small-instance oracle for the specific receipt + per-offer vault.

    Uses direct row equality and precedence, independent of the policy and graph.
    """
    (anchor,) = [e for e in view if is_anchor(e)]
    choices = menu(view)
    for size in range(min(budget, len(choices)) + 1):
        for names in combinations(choices, size):
            receipt = documents.get(RECEIPT) if RECEIPT in names else {}
            a = anchor["offer_id"] or (receipt or {}).get("offer_id")
            cutoff = anchor["time"] or (receipt or {}).get("time")
            if not a or not cutoff:
                continue
            found = [
                r
                for r in view
                if r["activity"] == d4.CREATE
                and r["event_id"] == a
                and r["lifecycle"] == "complete"
            ]
            if len(found) != 1:
                continue
            name = "creation/" + a
            extra = (documents.get(name) or {}) if name in names else {}
            t = found[0]["time"] or extra.get("time")
            s = (
                found[0]["score"]
                if found[0]["score"] is not None
                else extra.get("score")
            )
            if t and timestamp(t) < timestamp(cutoff) and score_text(s) is not None:
                return size
    return None
