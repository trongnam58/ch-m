"""Batch reconciliation on the final scoped evidence paths, without log mutation."""

from collections import defaultdict
from collections.abc import Mapping
from dataclasses import dataclass
from itertools import combinations
from types import SimpleNamespace

from v5.graph import TIME
from v82.finance import _cited, _time
from v82.workflow import FIELDS, attest_money
from v83.finance import assertion
from v83.semantics import _stamp

from .integrity import BINARY


@dataclass(frozen=True)
class FinancialRecord:
    """A custodian record. A metadata record never carries an amount."""

    case: str
    revision: str
    rule: str
    event: str
    as_of_ns: int
    currency: str
    version: str
    source: str
    document: str
    valid_from: int
    valid_until: int
    kind: str
    value: float | int | None = None
    purpose: str = "audit"


def ingest(records, *, registry, now, trusted):
    """Authenticate once per batch. Inputs and registry are authority supplied."""
    indexed = defaultdict(list)
    seen = set()
    for r in records:
        if (
            type(r) is not FinancialRecord
            or r.rule not in FIELDS
            or not isinstance(registry, Mapping)
            or type(r.source) is not str
            or r.source not in registry
            or r.kind not in ("metadata", "external")
            or r.purpose != "audit"
            or not all(
                type(s) is str and s.strip() == s and s
                for s in (
                    r.case,
                    r.revision,
                    r.event,
                    r.source,
                    r.version,
                    r.currency,
                    r.document,
                )
            )
            or type(r.as_of_ns) is not int
            or type(now) is not int
            or type(r.valid_until) is not int
            or type(r.valid_from) is not int
            or not r.valid_from <= now < r.valid_until
            or not callable(trusted)
            or trusted(r) is not True
            or (r.kind == "metadata") != (r.value is None)
        ):
            raise ValueError("Invalid monetary evidence")
        signature = (r.case, r.rule, r.event, r.document, r.source, r.kind)
        if signature in seen:
            raise ValueError("Repeated monetary assertion")
        seen.add(signature)
        if r.kind == "external":
            fact = encode(
                r.case,
                r.event,
                r.rule,
                r.as_of_ns,
                r.currency,
                r.version,
                r.source,
                r.value,
                registry,
            )
        else:
            fact = None
        indexed[r.case, r.rule, r.event].append((r, fact))
    return indexed


def encode(cid, eid, k, stamp, currency, version, source, value, registry):
    return assertion(
        application=cid,
        offer="application" if k == "R20" else eid,
        event=eid,
        field=FIELDS[k],
        as_of=_time(stamp),
        currency=currency,
        revision=version,
        value=value,
        source=source,
        allowed_sources=registry,
    )


def check_field(case, k, e, records, registry):
    if not e or case.graph.issue(e) or _stamp(e.values.get(TIME)) != e.time:
        return "invalid_target"
    versions = {e.values["version"]} if e.values.get("version") is not None else set()
    sources = {e.values["source"]} if e.values.get("source") is not None else set()
    currencies = {
        e.values[f]
        for f in ("currency", "Currency", "case:Currency")
        if e.values.get(f) is not None
    }
    external = []
    for r, fact in records.get((case.graph.case, k, e.eid), ()):
        if r.revision != case.graph.revision or r.as_of_ns != e.time:
            raise ValueError("Monetary evidence is stale or off-clock")
        if r.kind == "metadata":
            versions.add(r.version)
            sources.add(r.source)
            currencies.add(r.currency)
        else:
            external.append(fact)
    if any(len(vals) > 1 for vals in (versions, sources, currencies)):
        return "conflict"
    if not versions or not sources or not currencies:
        return "missing_provenance"
    try:
        obs = encode(
            case.graph.case,
            e.eid,
            k,
            e.time,
            currencies.pop(),
            versions.pop(),
            sources.pop(),
            e.values.get(FIELDS[k]),
            registry,
        )
    except (TypeError, ValueError, OverflowError):
        return "missing_provenance"
    independent = [
        a
        for a in external
        if a["family"].casefold() != obs["family"].casefold()
        and a["source"].casefold() != obs["source"].casefold()
    ]
    return attest_money(obs, independent, allowed_sources=registry)


def reconcile(case, checked, active, indexed, registry):
    """Field diagnostics may precede a decision. Only complete, cited rules close."""
    view = SimpleNamespace(graph=case.graph, record=checked)
    out = {}
    for code in sorted(active):
        cited = _cited(view, code)
        paths = checked["details"][code]["citations"]
        # An unresolved linkage permits conflict detection on the indicated
        # observation but never confirmation of the accepted object's identity.
        targets = cited or [case.index.get(p[-1]) if p else None for p in paths]
        statuses = [check_field(case, code, e, indexed, registry) for e in targets]
        exact_clock = all(
            (e := case.index.get(uid)) is not None
            and _stamp(e.values.get(TIME)) == e.time
            for path in paths
            for uid in path
        )
        if "conflict" in statuses:
            state = "conflict"
        elif not cited or not exact_clock or checked["decisions"][code] not in BINARY:
            state = "unresolved_rule"
        elif statuses and set(statuses) == {"corroborated"}:
            state = "corroborated"
        else:
            state = "source_required"
        out[code] = {"state": state, "fields": statuses}
    return out


def portfolio(inventory, *, prices, budget):
    """Exact enumeration of three registry subscriptions, including their interactions."""
    if (
        type(budget) is not int
        or budget < 0
        or not set(prices) <= set(FIELDS)
        or any(type(p) is not int or p <= 0 for p in prices.values())
    ):
        raise ValueError("Invalid subscription budget")
    result = []
    for size in range(len(prices) + 1):
        for subset in combinations(sorted(prices), size):
            cost = sum(prices[k] for k in subset)
            if cost > budget:
                continue
            pairs = cases = 0
            for statuses in inventory:
                pending = {
                    k for k, v in statuses.items() if v["state"] != "corroborated"
                }
                covered = {
                    k
                    for k in subset
                    if k in pending and statuses[k]["state"] == "source_required"
                }
                pairs += len(covered)
                cases += int(bool(pending) and pending == covered)
            result.append(
                {
                    "rules": list(subset),
                    "cost": cost,
                    "potential_pairs": pairs,
                    "potential_finance_cases": cases,
                }
            )
    result.sort(
        key=lambda p: (
            -p["potential_finance_cases"],
            -p["potential_pairs"],
            p["cost"],
            p["rules"],
        )
    )
    return result


def plans(results, *, prices, budget):
    """Show both finance coverage and the cheapest way to close whole cases."""
    items = list(results)
    choices = portfolio([r["monetary"] for r in items], prices=prices, budget=budget)
    for plan in choices:
        picked = set(plan["rules"])
        plan["potential_cases_without_work"] = sum(
            bool(r["source_queue"])
            and not r["exceptions"]
            and set(r["source_queue"]) <= picked
            and all(
                r["monetary"][k]["state"] == "source_required"
                for k in r["source_queue"]
            )
            for r in items
        )
    return choices


def cheapest_clearance(plans):
    return min(
        plans,
        key=lambda p: (
            -p["potential_cases_without_work"],
            p["cost"],
            -p["potential_finance_cases"],
            -p["potential_pairs"],
            p["rules"],
        ),
    )
