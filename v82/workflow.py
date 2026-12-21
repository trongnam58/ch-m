"""Side-by-side screening and reconciliation. Never convert a flag into a ruling."""

from collections import Counter
from decimal import Decimal
from itertools import product
from math import isfinite, prod

YES, NO, UNK, OFF, CONFLICT = (
    "SATISFIED",
    "VIOLATION",
    "UNKNOWN",
    "INACTIVE",
    "CONFLICT",
)
STATES = frozenset((YES, NO, UNK, OFF, CONFLICT))
FIELDS = {"R14": "OfferedAmount", "R20": "case:RequestedAmount", "R21": "MonthlyCost"}


def channels(record, trace):
    """Input is a v5.5 record and same-case v5 trace only. No reference labels."""
    if (
        record.get("legal_verdict") is not None
        or record["decisions"].keys() != trace.keys()
    ):
        raise ValueError("Mismatched inputs")
    out = {}
    for code, state in record["decisions"].items():
        if state not in STATES or trace[code] not in STATES:
            raise ValueError("Unknown status")
        pending = record["pending"].get(code)
        reasons = list(record["details"][code].get("reasons", ()))
        flagged = state == NO or bool(pending and pending["trace_flag"])
        extra = bool(
            pending
            and state == UNK
            and not flagged
            and code in {"R12", "R15"}
            and trace[code] == NO
        )
        financial = code in FIELDS and state != OFF
        out[code] = {
            "decision": state,
            "flag": flagged,
            "screen": flagged or extra,
            "signal": "verify_context" if extra else "trace" if flagged else None,
            "reconcile": state == CONFLICT or extra or financial,
            "reasons": reasons,
            "source_check": "unverified" if financial else "not_requested",
            "legal_verdict": None,
        }
    return out


def bounded(rows, domains, evaluate, *, limit=128):
    """Exhaust finite, supplied alternatives. Does not model arbitrary missing rows.

    Each domain is (unique EventID, field, complete finite set of possible values).
    Replacing an existing OfferID is allowed only as a counterfactual. The result is
    conditional on supplied domains and has no write path back to the case.
    """
    if not 0 < limit <= 4096 or not domains:
        raise ValueError("Empty or invalid uncertainty domain")
    ids = [r.get("EventID") for r in rows]
    if len(set(ids)) != len(ids) or not all(isinstance(i, str) and i for i in ids):
        raise ValueError("Ambiguous event identity")
    events = {i: n for n, i in enumerate(ids)}
    owners = {r["EventID"] for r in rows if r["concept:name"] == "O_Create Offer"}
    keys, values = [], []
    for eid, field, options in domains:
        if (
            eid not in events
            or (eid, field) in keys
            or field not in {"OfferID", "time:timestamp"}
        ):
            raise ValueError("Invalid hypothesis")
        if not isinstance(options, (list, tuple)) or not options:
            raise ValueError("Invalid options")
        if field == "OfferID" and (eid in owners or not set(options) <= owners):
            raise ValueError("Not a candidate origin")
        keys.append((eid, field))
        values.append(tuple(dict.fromkeys(options)))
    size = prod(map(len, values))
    if size > limit:
        return {"scope": "limit", "possible": size, "evaluated": 0, "rules": {}}
    results = {}
    for choices in product(*values):
        copy = [dict(row) for row in rows]
        for (eid, field), value in zip(keys, choices, strict=True):
            copy[events[eid]][field] = value
        result = evaluate(copy)
        if not result or (results and results.keys() != result.keys()):
            raise ValueError("Rule set changed across alternatives")
        for code, item in result.items():
            state = item["state"]
            if state not in STATES:
                raise ValueError("Invalid outcome")
            results.setdefault(code, Counter())[state] += 1
    return {
        "scope": "supplied_domains_only",
        "possible": size,
        "evaluated": size,
        "rules": {
            code: {
                "counts": dict(counts),
                "consensus": next(iter(counts)) if len(counts) == 1 else UNK,
            }
            for code, counts in results.items()
        },
    }


def attest_money(observation, assertions, *, allowed_sources):
    """Compare an observation with separately authenticated records.

    The caller (trusted custodian) supplies allowed source IDs and source families.
    A copied value from the same family is never corroboration. No imputation.
    """
    key = ("application", "offer", "event", "field", "as_of", "currency", "revision")

    def valid(item):
        x = item.get("value")
        return (
            item.get("field") in FIELDS.values()
            and all(
                isinstance(item.get(k), str) and item[k].strip()
                for k in (*key, "source", "family")
            )
            and type(x) in (float, int)
            and isfinite(x)
        )

    if not valid(observation):
        return "unverified"
    matches = []
    for item in assertions:
        if (
            not valid(item)
            or item["family"] == observation["family"]
            or item["source"] == observation["source"]
            or allowed_sources.get(item["source"]) != item["family"]
            or any(item[k] != observation[k] for k in key)
        ):
            continue
        matches.append(
            Decimal(str(item["value"])) == Decimal(str(observation["value"]))
        )
    return (
        "unverified" if not matches else "corroborated" if all(matches) else "conflict"
    )


def schedule(queue, signals):
    """Stable order inside each tier. Keep original lookup groups, never copy rank costs."""
    if len({(r["case_key"], r["rule"]) for r in queue}) != len(queue):
        raise ValueError("Duplicate pending item")
    result = []
    for r in queue:
        flag = signals[r["case_key"]][r["rule"]]
        if flag["decision"] != r["state"] or r["state"] not in {UNK, CONFLICT}:
            raise ValueError("Queue is detached from its decision")
        tier = 0 if r["state"] == CONFLICT else 1 if flag["screen"] else 2
        result.append(
            {k: v for k, v in r.items() if k not in {"rank", "new_cost"}}
            | {"tier82": tier, "rank55": r["rank"], "screen": flag["screen"]}
        )
    result.sort(key=lambda r: (r["tier82"], r["rank55"]))
    prices = {}
    for r in result:
        for t in r["tasks"]:
            prices[t["lookup"]] = max(prices.get(t["lookup"], 0), t["cost"])
    seen = set()
    for pos, r in enumerate(result, 1):
        extra = {t["lookup"] for t in r["tasks"]} - seen
        r.update(rank=pos, new_cost=sum(prices[k] for k in extra))
        seen.update(extra)
    return result


def budgets(order, labels, reserve=0):
    """Simulate priced lookup attempts. Reserve a share for cases without flags."""
    if not 0 <= reserve < 100:
        raise ValueError("Invalid reserve")
    prices = {}
    needs = []
    for r in order:
        needs.append({t["lookup"] for t in r["tasks"]})
        for t in r["tasks"]:
            prices[t["lookup"]] = max(prices.get(t["lookup"], 0), t["cost"])
    output = []
    for pct in (10, 20, 30, 50, 100):
        cap = (sum(prices.values()) * pct + 99) // 100
        spent, got = 0, set()
        for audit_only, ceiling in ((True, cap * reserve // 100), (False, cap)):
            for r, group in zip(order, needs, strict=True):
                if audit_only and (
                    r.get("screen", r["trace_flag"]) or r["state"] == CONFLICT
                ):
                    continue
                price = sum(prices[k] for k in group - got)
                if spent + price <= ceiling:
                    got.update(group)
                    spent += price
        served = [r for r, g in zip(order, needs, strict=True) if g <= got]
        positive = [r for r in served if labels[r["case_key"]][r["rule"]] == NO]
        output.append(
            {
                "percent": pct,
                "cap": cap,
                "spent": spent,
                "lookups": len(got),
                "pairs_addressed": len(served),
                "technical_V": len(positive),
                "applications": len({r["case_key"] for r in positive}),
                "outside_R12": sum(r["rule"] != "R12" for r in positive),
                "unflagged": sum(not r.get("screen", r["trace_flag"]) for r in served),
            }
        )
    return output
