"""Budgeted evidence acquisition with guarded, reproducible alternative-source trials."""

from collections import defaultdict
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
    _owner,
    _prefix,
    _price,
    _proof,
    _validate,
)
from src.loan_v32.acquisition import (
    _groups as bare_groups,
)
from src.loan_v32.acquisition import (
    _open as legacy_open,
)
from src.loan_v32.acquisition import (
    minimum_reads as baseline_minimum,
)
from src.loan_v32.acquisition import (
    vault as legacy_vault,
)

from . import PROTOCOL
from .evidence import assess, normalize
from .timing import latest_returns, prior

__all__ = ["menu", "minimum_reads", "session", "suggest", "vault"]


def _groups(rows):
    # Request IDs are stable even when another occurrence leaves the prefix.
    groups = defaultdict(list)
    for key, copies in bare_groups(rows).items():
        for e in copies:
            scope = (e.get("source"), e.get("version"))
            action = (
                key
                if scope == (None, None)
                else "record/" + common.key(scope, e["event_id"])
            )
            groups[action].append(e)
    return groups


def _prices(offered, costs, *, deferred=False, retired=()):
    costs = {} if costs is None else costs
    if not isinstance(costs, dict) or any(
        not isinstance(k, str) or type(v) is not int or v <= 0 for k, v in costs.items()
    ):
        raise ValueError("Expected positive integer prices")
    for k in costs.keys() - set(offered) - set(retired) - {"creation"}:
        if not deferred or not k.startswith(("creation/", "record/")):
            raise ValueError("Unknown cost action")
    return {
        k: costs.get(k, 1 if k in IDENTITY else costs.get("creation", 1))
        for k in offered
    }


def vault(source):
    rows = [normalize(e) for e in source]
    docs = legacy_vault(rows)
    scoped = {k: docs[k] for k in IDENTITY if k in docs}
    for key, copies in _groups(rows).items():
        local = legacy_vault([_anchor(rows), *copies])
        raw = "creation/" + copies[0]["event_id"]
        if raw in local:
            scoped[key] = local[raw]
    return scoped


def _open(rows, action, doc, opened):
    a = _anchor(rows)
    if action not in IDENTITY:
        copies = _groups(rows).get(action)
        if not copies:
            raise ValueError("Creation not visible in current scope")
        return legacy_open(
            [a, *copies], "creation/" + copies[0]["event_id"], doc, opened
        )
    if not a["event_id"] or a["lifecycle"] != "complete":
        # A receipt cannot be bound to an unidentified or unconfirmed trigger.
        _validate(action, doc)
        return "unverified_anchor" if doc is not None else "unavailable"
    outcome = legacy_open(rows, action, doc, opened)
    bridge = opened.get(ALTERNATIVES[0])
    if (
        bridge
        and bridge.get("time")
        and a["time"]
        and timestamp(bridge["time"]) != timestamp(a["time"])
    ):
        # The bridge's own event and time can be checked before resolving the offer.
        return "conflict"
    return outcome


def _fixed(rows, offered, policy, require_crosscheck):
    a = _anchor(rows)
    order = list(IDENTITY) if require_crosscheck else []
    if not require_crosscheck and (not a["time"] or not a["offer_id"]):
        order.append(RECEIPT)
    groups = _groups(rows)
    cutoff = timestamp(a["time"])
    remaining = [
        k
        for k in offered
        if k in groups and all(not e["time"] or prior(e, cutoff) for e in groups[k])
    ]
    preferred = set()
    if policy == "fixed_return":
        preferred = {r["offer_id"] for r in latest_returns(rows, cutoff)}
        if len(preferred) > 1:
            return order
    bands = defaultdict(list)
    for key in remaining:
        t = timestamp(groups[key][0]["time"])
        priority = (_owner(groups[key]) in preferred, t is None, t or 0)
        bands[priority].append(key)
    for band in sorted(bands, reverse=True):
        if len(bands[band]) > 1:
            break
        order.extend(bands[band])
    return order


def menu(events, alternatives=False):
    """Creation identifiers are revealed only after establishing the cutoff."""
    rows = [normalize(r) for r in events]
    groups = _groups(rows) if _anchor(rows)["time"] else {}
    return [RECEIPT, *reversed(groups), *(ALTERNATIVES if alternatives else ())]


def _plans(rows, opened, prices, require_crosscheck):
    a = _anchor(rows)
    if not a["event_id"] or a["lifecycle"] != "complete":
        return []
    if require_crosscheck and not all(opened.get(k) for k in IDENTITY):
        # R and B can independently refute the recorded ID or time. S can
        # check a transaction and owner only when a bridge is already present.
        bridge, signed = ALTERNATIVES
        routes = [(k,) for k in (RECEIPT, bridge) if k not in opened]
        if opened.get(bridge) and signed not in opened:
            routes.append((signed,))
        return routes
    if a["time"] is None:
        return [
            tuple(k for k in route if k not in opened)
            for route in ((RECEIPT,), ALTERNATIVES)
            if any(k not in opened for k in route)
            and all(k in prices and (k not in opened or opened[k]) for k in route)
        ]
    return _completion_paths(rows, opened, prices, require_crosscheck)


def _completion_paths(rows, opened, prices, require_crosscheck):
    """Optimistic completion paths using public rows and responses already seen.

    Identity is resolved before per-offer requests. A path may cease to be
    feasible after an unavailable receipt, a partial response or a different
    revealed owner. Recompute after every observation.
    """
    anchor = _anchor(rows)
    if not anchor["event_id"] or anchor["lifecycle"] != "complete":
        return []
    targets = defaultdict(list)
    for key, copies in _groups(rows).items():
        owner = _owner(copies)
        if owner and (not anchor["offer_id"] or anchor["offer_id"] == owner):
            targets[owner].append((key, copies))
    routes = [()]
    if require_crosscheck:
        routes = [IDENTITY]
    elif not anchor["offer_id"] or not anchor["time"]:
        routes = [(RECEIPT,), ALTERNATIVES]
    plans = []
    for route in routes:
        if any(k not in prices or (k in opened and not opened[k]) for k in route):
            continue
        if (
            require_crosscheck
            and RECEIPT in opened
            and not opened[RECEIPT].get("offer_id")
        ):
            continue
        pending = tuple(k for k in route if k not in opened)
        if not pending and (not anchor["offer_id"] or not anchor["time"]):
            continue
        for records in targets.values():
            extra = []
            for key, copies in records:
                if any(r["time"] is None or r["score"] is None for r in copies):
                    extra.append(key)
            if any(k in opened for k in extra):
                continue
            steps = pending + tuple(sorted(extra))
            if steps:
                plans.append(steps)
    return plans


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
        or len({_owner(copies) for copies in groups.values()} - {None}) != 2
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
        for e in _prefix(rows)
    ]
    public.sort(key=common.encode)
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
    prices = _prices(
        menu(events, collected is not None or require_crosscheck),
        costs,
        deferred=not _anchor(events)["time"],
    )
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
    prices = _prices(offered, costs, deferred=not _anchor(rows)["time"])
    priced = set(offered)
    dated = bool(_anchor(rows)["time"])
    if model and policy not in ("adaptive", "manual"):
        raise ValueError("Mixtures require an adaptive review")
    allocation = (
        mixture(rows, prices, budget, model, seed, require_crosscheck)
        if model
        else None
    )
    fixed = (
        _fixed(rows, offered, policy, require_crosscheck)
        if policy.startswith("fixed")
        else []
    )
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
                action = next(
                    (k for k in fixed if k not in opened and k in offered), None
                )
                if not action:
                    break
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
        charged = prices[action]
        spent += charged
        result = _open(rows, action, doc, opened)
        now = menu(rows, extended)
        if now != offered or dated != bool(_anchor(rows)["time"]):
            offered = now
            dated = bool(_anchor(rows)["time"])
            prices = _prices(offered, costs, deferred=not dated, retired=priced)
            priced.update(offered)
            if policy.startswith("fixed"):
                fixed = _fixed(rows, offered, policy, require_crosscheck)
        proof = _proof(
            rows, check, opened, offered, require_crosscheck, result == "conflict"
        )
        if require_crosscheck and (
            not _anchor(rows)["event_id"] or _anchor(rows)["lifecycle"] != "complete"
        ):
            proof["scope_complete"] = False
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
                "cost": charged,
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
        "record_scope": {
            k: {
                field: copies[0].get(field)
                for field in ("event_id", "source", "version")
            }
            for k, copies in _groups(rows).items()
            if k in offered and k.startswith("record/")
        },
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


def minimum_reads(
    view, documents, budget, *, alternatives=False, require_crosscheck=False, costs=None
):
    """Keep D4's independent lower bound. For scoped records, enumerate reachable histories offline."""
    if _anchor(view)["time"] and not any(
        e.get("source") is not None
        or e.get("version") is not None
        or not e.get("time")
        or e.get("lifecycle") == ""
        for e in view
    ):
        return baseline_minimum(
            view,
            documents,
            budget,
            alternatives=alternatives,
            require_crosscheck=require_crosscheck,
            costs=costs,
        )
    best = None
    todo = [[]]
    while todo:
        history = todo.pop()
        out = session(
            view,
            history,
            budget,
            "manual",
            alternatives=alternatives,
            require_crosscheck=require_crosscheck,
            costs=costs,
        )
        if out["stop"] == "resolved":
            best = min(best, out["cost"]) if best is not None else out["cost"]
            continue
        if out["stop"] == "conflict" or not out["remaining_budget"]:
            continue
        prices = _prices(out["available"], costs, deferred=True)
        for k in prices.keys() - {item["request"] for item in history}:
            if (
                prices[k] > out["remaining_budget"]
                or best is not None
                and out["cost"] + prices[k] >= best
            ):
                continue
            doc = documents.get(k)
            if doc is not None:
                todo.append([*history, {"request": k, "document": doc}])
    return best
