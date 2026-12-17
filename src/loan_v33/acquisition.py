"""Budgeted evidence acquisition with guarded, reproducible alternative-source trials."""

from copy import deepcopy
from random import Random

from src.loan_v3 import common
from src.loan_v3.reasoning import timestamp
from src.loan_v32.acquisition import (
    ALTERNATIVES,
    DECISIVE,
    IDENTITY,
    RECEIPT,
    _anchor,
    _fixed,
    _groups,
    _open,
    _price,
    _prices,
    _proof,
    minimum_reads,
    vault,
)
from src.loan_v32.acquisition import _plans as _legacy_paths

from . import PROTOCOL
from .evidence import assess, normalize

__all__ = ["menu", "minimum_reads", "session", "suggest", "vault"]


def menu(events, alternatives=False):
    """Creation identifiers are revealed only after establishing the cutoff."""
    rows = [normalize(r) for r in events]
    groups = _groups(rows) if _anchor(rows)["time"] else {}
    return [RECEIPT, *reversed(groups), *(ALTERNATIVES if alternatives else ())]


def _plans(rows, opened, prices, require_crosscheck):
    a = _anchor(rows)
    if not a["event_id"] or a["lifecycle"] != "complete":
        return []
    if require_crosscheck and any(k not in opened for k in IDENTITY):
        # Identification and inconsistency detection do not require a score.
        if any(k in opened and not opened[k] for k in IDENTITY):
            return []
        return [tuple(k for k in IDENTITY if k not in opened)]
    if a["time"] is None:
        # A receipt may exclude any currently undated or later creation.
        return [
            tuple(k for k in route if k not in opened)
            for route in ((RECEIPT,), ALTERNATIVES)
            if any(k not in opened for k in route)
            and all(k in prices and (k not in opened or opened[k]) for k in route)
        ]
    return _legacy_paths(rows, opened, prices, require_crosscheck)


def mixture(rows, prices, budget, model, seed, require_crosscheck):
    """Eligibility depends only on public facts, never on the unopened vault."""
    config = PROTOCOL["minimax"]
    if (
        model not in ("independent", "symmetric")
        or not isinstance(seed, str)
        or not seed.strip()
    ):
        raise ValueError(
            "Specify a preregistered allocation seed and availability model"
        )
    a = _anchor(rows)
    groups = _groups(rows)
    if (
        require_crosscheck
        or budget != config["budget"]
        or set(prices) != set(IDENTITY) | set(groups)
        or set(prices.values()) != {1}
        or len(groups) != 2
        or not a["time"]
        or a["offer_id"]
        or not a["event_id"]
        or a["lifecycle"] != "complete"
        or any(
            len(g) != 1
            or not g[0]["time"]
            or timestamp(g[0]["time"]) >= timestamp(a["time"])
            or g[0]["score"] is not None
            or g[0]["offer_id"] not in (None, g[0]["event_id"])
            for g in groups.values()
        )
    ):
        raise ValueError("Outside the two-offer, three-read alternative-source model")
    weights = config[model]
    population = [a for k, a in enumerate(IDENTITY) for _ in range(weights[k])]
    public = [
        (e["activity"], e["time"], e["event_id"], e["offer_id"], e["lifecycle"])
        for e in rows
    ]
    lead = Random(common.key("allocation", seed, public)).choice(population)
    return {
        "model": model,
        "first": lead,
        "probabilities": dict(
            zip(IDENTITY, [n / sum(weights) for n in weights], strict=True)
        ),
        "seed_sha256": common.key(seed),
    }


def _choose(affordable, prices, opened, allocation):
    if allocation and not opened:
        return allocation["first"]
    if allocation and len(opened) == 1 and allocation["first"] in ALTERNATIVES:
        first = allocation["first"]
        if opened[first]:
            return next(k for k in ALTERNATIVES if k != first)
    return min(affordable, key=lambda p: _price(p, prices))[0]


def suggest(
    events,
    proof,
    opened,
    collected=None,
    remaining=0,
    *,
    require_crosscheck=False,
    costs=None,
):
    """Return only an affordable next request, without consulting other responses."""
    if proof["status"] != "INSUFFICIENT":
        return None
    replies = {k: (collected or {}).get(k, {}) for k in opened}
    prices = _prices(menu(events, collected is not None or require_crosscheck), costs)
    plans = _plans(events, replies, prices, require_crosscheck)
    viable = [p for p in plans if _price(p, prices) <= remaining]
    return min(viable, key=lambda p: _price(p, prices))[0] if viable else None


def session(
    view,
    answers,
    budget,
    policy="adaptive",
    check=None,
    *,
    alternatives=False,
    require_crosscheck=False,
    costs=None,
    model=None,
    seed=None,
):
    """Run or replay a review. A response, including a miss, consumes its listed cost."""
    if (
        type(budget) is not int
        or budget < 0
        or policy not in ("adaptive", "fixed", "fixed_return", "manual", "checklist")
    ):
        raise ValueError("Bad budget or policy")
    if policy == "manual" and (not isinstance(answers, list) or len(answers) > budget):
        raise ValueError("Invalid manual review")
    rows = [normalize(e) for e in view]
    if len({e.get("case_id") for e in rows} - {None}) > 1:
        raise ValueError("One application per review")
    check = check or (lambda events: assess(events)[0])
    extended = alternatives or require_crosscheck
    offered = menu(rows, extended)
    prices = _prices(offered, costs)
    if model and policy not in ("adaptive", "manual"):
        raise ValueError("Mixtures require an adaptive review")
    allocation = (
        mixture(rows, prices, budget, model, seed, require_crosscheck)
        if model
        else None
    )
    fixed = _fixed(rows, offered, policy, require_crosscheck)
    opened = {}
    history = []
    spent = 0
    proof = _proof(rows, check, opened, offered, require_crosscheck, False)
    initial = deepcopy(proof)
    next_step = None
    stop = "refer"
    minimum = None
    while proof["status"] == "INSUFFICIENT":
        remaining = budget - spent
        paths = _plans(rows, opened, prices, require_crosscheck)
        minimum = min((_price(p, prices) for p in paths), default=None)
        if remaining <= 0:
            stop = "budget" if paths else "refer"
            break
        if policy == "manual" and len(opened) < len(answers):
            entry = answers[len(opened)]
            if not isinstance(entry, dict) or set(entry) != {"request", "document"}:
                raise ValueError("Invalid manual response")
            action, doc = entry["request"], entry["document"]
        else:
            affordable = [p for p in paths if _price(p, prices) <= remaining]
            if not affordable:
                stop = "budget" if paths else "refer"
                break
            if policy.startswith("fixed"):
                if len(opened) == len(fixed):
                    break
                action = fixed[len(opened)]
                if prices[action] > remaining:
                    stop = "budget"
                    break
            elif policy == "checklist":
                # Strong receipt-first control with the same fallback rights.
                action = affordable[0][0]
            else:
                action = _choose(affordable, prices, opened, allocation)
            if policy == "manual":
                next_step, stop = action, "ask"
                break
            doc = answers.get(action)
        if action not in offered or action in opened:
            raise ValueError("Duplicate or unknown request")
        if prices[action] > remaining:
            raise ValueError("Response exceeds remaining budget")
        if allocation and policy == "manual":
            viable = [p for p in paths if _price(p, prices) <= remaining]
            if not viable or action != _choose(viable, prices, opened, allocation):
                raise ValueError("Off-policy response for this allocation")
        opened[action] = doc
        spent += prices[action]
        result = _open(rows, action, doc, opened)
        now = menu(rows, extended)
        if now != offered:
            offered = now
            prices = _prices(offered, costs)
            fixed = _fixed(rows, offered, policy, require_crosscheck)
        proof = _proof(
            rows, check, opened, offered, require_crosscheck, result == "conflict"
        )
        history.append(
            {
                "request": action,
                "document_sha256": common.key(doc),
                "selection_probability": (
                    allocation["probabilities"][action]
                    if allocation and not history
                    else None
                    if policy == "manual" and not allocation
                    else 1.0
                ),
                "cost": prices[action],
                "result": result,
                "status": proof["status"],
                "gaps": proof["gaps"],
            }
        )
    if policy == "manual" and len(opened) != len(answers):
        raise ValueError("Answer supplied after stop")
    if proof["status"] in DECISIVE:
        stop = "resolved"
        minimum = 0
    elif proof["status"] == "CONFLICT":
        stop = "conflict"
        minimum = None
    reasons = {
        "budget": "insufficient_budget_to_finish",
        "refer": "no_available_evidence_path",
        "resolved": "scope_complete",
        "conflict": "contradictory_evidence",
        "ask": "await_response",
    }
    return {
        "initial": initial,
        "available": offered,
        "allocation": allocation,
        "proof": proof,
        "history": history,
        "cost": spent,
        "remaining_budget": budget - spent,
        "minimum_planned_cost": minimum,
        "stop_reason": reasons[stop],
        "next": next_step,
        "stop": stop,
        "legal_decisions_added": 0,
    }
