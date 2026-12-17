"""Budgeted acquisition for one acceptance, isolated from the unopened vault."""

from collections import defaultdict
from copy import deepcopy
from itertools import combinations

from src.loan_v3 import common, d4
from src.loan_v3.reasoning import timestamp

from .evidence import assess, identifier, is_anchor, normalize, score_text

RECEIPT = "acceptance_record"
ALTERNATIVES = ("transaction_bridge", "signed_offer")
IDENTITY = (RECEIPT, *ALTERNATIVES)
DECISIVE = ("POSITIVE", "ZERO")


def _anchor(rows):
    anchors = [r for r in rows if is_anchor(r)]
    if len(anchors) != 1:
        raise ValueError("One acceptance required")
    return anchors[0]


def _prefix(rows):
    cutoff = timestamp(_anchor(rows)["time"])
    return [
        e
        for e in rows
        if e["lifecycle"] == "complete"
        and (cutoff is None or e["time"] is None or timestamp(e["time"]) <= cutoff)
    ]


def _groups(events):
    records = defaultdict(list)
    for e in _prefix(events):
        if e["activity"] == d4.CREATE and e["event_id"]:
            records["creation/" + e["event_id"]].append(e)
    return records


def _owner(copies):
    """BPIC uses the creation ID as fallback only when raw OfferID is absent."""
    explicit = {e["offer_id"] for e in copies if e["offer_id"]}
    if len(explicit) > 1:
        return None
    return next(iter(explicit), copies[0]["event_id"])


def menu(events, alternatives=False):
    ids = list(_groups(events))
    return [RECEIPT, *reversed(ids), *(ALTERNATIVES if alternatives else ())]


def vault(source):
    """A simulation of receipts, limited to information recorded in the source."""
    rows = [normalize(e) for e in source]
    a = _anchor(rows)
    docs = {}
    if a["lifecycle"] == "complete" and a["event_id"]:
        docs[RECEIPT] = {k: a[k] for k in ("event_id", "offer_id", "time")}
    for name, copies in _groups(rows).items():
        # A second version must not silently overwrite a first one.
        versions = {
            (
                r.get("source"),
                r.get("version"),
                r["offer_id"],
                r["score"],
                timestamp(r["time"]),
            )
            for r in copies
        }
        if len(versions) == 1:
            docs[name] = {k: copies[0][k] for k in ("event_id", "score", "time")}
    return docs


def _valid_id(value):
    if value is None or identifier(value) != value:
        raise ValueError("Expected a nonempty, canonical text identifier")
    return value


def _validate(action, doc):
    if doc is None:
        return
    if action == RECEIPT:
        required, allowed = {"event_id"}, {"event_id", "offer_id", "time"}
    elif action == ALTERNATIVES[0]:
        required = {"event_id", "transaction_id"}
        allowed = required | {"time"}
    elif action == ALTERNATIVES[1]:
        required = allowed = {"transaction_id", "offer_id"}
    else:
        required, allowed = {"event_id"}, {"event_id", "score", "time"}
    if not isinstance(doc, dict) or not required <= doc.keys() <= allowed:
        raise ValueError("Invalid document fields")
    for k in doc.keys() & {"event_id", "transaction_id", "offer_id"}:
        if k in required or doc[k] is not None:
            _valid_id(doc[k])
    if doc.get("time") is not None and (
        not isinstance(doc["time"], str) or timestamp(doc["time"]) is None
    ):
        raise ValueError("Invalid document timestamp")
    if doc.get("score") is not None and score_text(doc["score"]) is None:
        raise ValueError("Invalid score")
    if action.startswith("creation/") and action != "creation/" + doc["event_id"]:
        raise ValueError("Document belongs to another creation")


def _apply(events, action, doc):
    if doc is None:
        return "unavailable"
    _validate(action, doc)
    if action == RECEIPT:
        anchor = _anchor(events)
        if anchor["lifecycle"] != "complete" or anchor["event_id"] != doc["event_id"]:
            return "conflict"
        matches = [anchor]
    else:
        matches = _groups(events).get(action, [])
        if (
            not matches
            or len({(r.get("source"), r.get("version")) for r in matches}) != 1
        ):
            return "conflict"
    # Verify the whole patch before touching any copy.
    pending = []
    for key, value in doc.items():
        if value is None or key == "event_id":
            continue
        if key == "score":
            value = score_text(value)
        for row in matches:
            old = row[key]
            if old is None:
                pending.append((row, key, value))
            elif timestamp(old) != timestamp(value) if key == "time" else old != value:
                return "conflict"
    for row, key, value in pending:
        row[key] = value
    return "updated" if pending else "no_new_fact"


def _open(rows, action, doc, opened):
    _validate(action, doc)
    if doc is None:
        return "unavailable"
    if action not in ALTERNATIVES:
        return _apply(rows, action, doc)
    bridge, signed = (opened.get(k) for k in ALTERNATIVES)
    if bridge and bridge["event_id"] != _anchor(rows)["event_id"]:
        return "conflict"
    if not bridge or not signed:
        return "pending_link"
    if bridge["transaction_id"] != signed["transaction_id"]:
        return "conflict"
    return _apply(
        rows,
        RECEIPT,
        {
            "event_id": bridge["event_id"],
            "offer_id": signed["offer_id"],
            "time": bridge.get("time"),
        },
    )


def _prices(actions, costs):
    costs = {} if costs is None else costs
    if not isinstance(costs, dict) or any(
        type(n) is not int or n <= 0 for n in costs.values()
    ):
        raise ValueError("Cost must be a positive integer")
    if costs.keys() - set(actions) - {"creation"}:
        raise ValueError("Cost for an unknown action")
    return {k: costs.get(k, costs.get(k.split("/")[0], 1)) for k in actions}


def _plans(rows, opened, prices, require_crosscheck):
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


def _price(path, prices):
    return sum(prices[k] for k in path)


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


def _proof(rows, check, opened, offered, require_crosscheck, conflict):
    proof = dict(check(rows) if check else assess(rows)[0])
    # Preserve source references, even for a failed link that never patched a row.
    proof["document_witnesses"] = [
        {"request": k, "fields": sorted(doc), "document_sha256": common.key(doc)}
        for k, doc in sorted(opened.items())
        if doc is not None
    ]
    proof["unchecked_sources"] = [k for k in offered if k not in opened]
    proof["unavailable_sources"] = [k for k, doc in opened.items() if doc is None]
    proof["scope"] = "crosscheck" if require_crosscheck else "observed"
    proof["observed_signal"] = proof["status"] if proof["status"] in DECISIVE else None
    checked = all(opened.get(k) for k in IDENTITY) and bool(
        opened[RECEIPT].get("offer_id")
    )
    proof["scope_complete"] = not require_crosscheck or checked
    if conflict:
        proof.update(
            status="CONFLICT",
            signal=None,
            observed_signal=None,
            confirmed=None,
            owner_verified=False,
            consistency="conflict",
            gaps=["contradictory_document"],
            requests=[],
            minimal_requests=[],
        )
    elif require_crosscheck and not checked and proof["status"] != "CONFLICT":
        required = [k for k in IDENTITY if not opened.get(k)]
        if not (opened.get(RECEIPT) or {}).get("offer_id") and RECEIPT not in required:
            required.insert(0, RECEIPT)
        proof.update(
            status="INSUFFICIENT",
            signal=None,
            confirmed=None,
            owner_verified=False,
            consistency="incomplete",
            gaps=sorted(set(proof["gaps"]) | {"crosscheck"}),
            requests=[required],
            minimal_requests=[required],
        )
    return proof


def _fixed(rows, offered, policy, require_crosscheck):
    head = list(IDENTITY if require_crosscheck else (RECEIPT,))
    names = [k for k in offered if k not in head]
    if policy == "fixed_return":
        last = next(
            (
                r["offer_id"]
                for r in reversed(_prefix(rows))
                if r["activity"] == d4.RETURN and r["offer_id"]
            ),
            None,
        )
        if last:
            groups = _groups(rows)
            names.sort(key=lambda k: k not in groups or _owner(groups[k]) != last)
    return head + names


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
    offered = menu(rows, alternatives or require_crosscheck)
    prices = _prices(offered, costs)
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
                action = min(affordable, key=lambda p: _price(p, prices))[0]
            if policy == "manual":
                next_step, stop = action, "ask"
                break
            doc = answers.get(action)
        if action not in offered or action in opened:
            raise ValueError("Duplicate or unknown request")
        if prices[action] > remaining:
            raise ValueError("Response exceeds remaining budget")
        opened[action] = doc
        spent += prices[action]
        result = _open(rows, action, doc, opened)
        proof = _proof(
            rows, check, opened, offered, require_crosscheck, result == "conflict"
        )
        history.append(
            {
                "request": action,
                "document_sha256": common.key(doc),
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


def _direct_check(rows):
    """Independent row predicate for the small-instance oracle, without KG ranking."""
    anchor = _anchor(rows)
    owner = anchor["offer_id"]
    cutoff = timestamp(anchor["time"])
    if (
        not owner
        or cutoff is None
        or not anchor["event_id"]
        or anchor["lifecycle"] != "complete"
    ):
        return False
    visible = [
        r
        for r in rows
        if r["lifecycle"] in ("", "complete")
        and (not r["time"] or timestamp(r["time"]) <= cutoff)
    ]
    known = {r["offer_id"] for r in visible if r["activity"].startswith("O_")}
    creates = [r for r in visible if r["activity"] == d4.CREATE]

    def key(r):
        return r.get("source"), r.get("version"), r["event_id"]

    ids = {key(r) for r in creates if r["offer_id"] == owner}
    if any(key(r) == key(anchor) for r in creates):
        return False
    times = defaultdict(set)
    scores = set()
    for r in creates:
        eid = r["event_id"]
        if eid != owner and key(r) not in ids:
            continue
        if (
            not eid
            or r["lifecycle"] != "complete"
            or not r["time"]
            or timestamp(r["time"]) >= cutoff
            or r["score"] is None
            or r["offer_id"] not in (None, owner)
            or (eid in known and eid != owner)
        ):
            return False
        times[key(r)].add(timestamp(r["time"]))
        scores.add(r["score"])
    return len(scores) == 1 and all(len(values) == 1 for values in times.values())


def minimum_read_sets(
    view, documents, budget, *, alternatives=False, require_crosscheck=False, costs=None
):
    """Inclusion-minimal successful sets. Only for offline scoring of small vaults.

    All policies are blind to these sets. The oracle sees all responses, so the
    cheapest set is a lower bound, not necessarily an attainable online cost.
    """
    if type(budget) is not int or budget < 0:
        raise ValueError("Invalid budget")
    rows = [normalize(e) for e in view]
    offered = menu(rows, alternatives or require_crosscheck)
    prices = _prices(offered, costs)
    found = []
    for count in range(min(len(offered), budget) + 1):
        for subset in combinations(offered, count):
            if _price(subset, prices) > budget or any(
                set(s) <= set(subset) for s in found
            ):
                continue
            if require_crosscheck and not set(IDENTITY) <= set(subset):
                continue
            if len(set(ALTERNATIVES) & set(subset)) == 1:
                continue
            opened = {k: documents.get(k) for k in subset}
            if any(doc is None for doc in opened.values()):
                continue
            if require_crosscheck and not opened[RECEIPT].get("offer_id"):
                continue
            copied = deepcopy(rows)
            # Identity and cutoff first, independent of their order in the menu.
            order = sorted(subset, key=lambda k: k not in IDENTITY)
            if any(_open(copied, k, opened[k], opened) == "conflict" for k in order):
                continue
            if _direct_check(copied):
                found.append(list(subset))
    return sorted(found, key=lambda p: (_price(p, prices), len(p), p))


def minimum_reads(
    view, documents, budget, *, alternatives=False, require_crosscheck=False, costs=None
):
    paths = minimum_read_sets(
        view,
        documents,
        budget,
        alternatives=alternatives,
        require_crosscheck=require_crosscheck,
        costs=costs,
    )
    if not paths:
        return None
    return _price(
        paths[0], _prices(menu(view, alternatives or require_crosscheck), costs)
    )
