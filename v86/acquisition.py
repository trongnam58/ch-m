"""One-step acquisition. Train on other applications, never infer a verdict."""

from collections import Counter, defaultdict
from dataclasses import dataclass
from fractions import Fraction

from research.bpic85_review import replay
from v5.graph import CASE, INCOMPLETE, LINKABLE, check_link, key
from v80.core import Case


def utility(delta):
    # One restored decision, one corrected flag and one corrected queue entry have
    # equal weight in this exploratory policy. They can overlap and are reported separately.
    return delta["joint"] + delta["queue_fit"]


def fit(trials, excluded_fold):
    totals = defaultdict(Counter)
    for t in trials:
        if t.fold == excluded_fold or t.block[0] != "event":
            continue
        for name, delta in t.outcomes.items():
            for shape in ("*", bits(t.shape)):
                totals[shape][name] += utility(delta)
                totals[shape][name + "_n"] += 1
    return {shape: dict(v) for shape, v in totals.items()}


def bits(shape):
    return "".join("1" if v else "0" for v in shape)


def choose(shape, model, *, prices, remaining, attempted=()):
    """Both the price list and the attempted set belong to a trusted operator."""
    if (
        type(remaining) is not int
        or remaining < 0
        or not set(prices) <= set(replay.SOURCES)
    ):
        raise ValueError("Invalid source allowance")
    scores = {}
    for name, price in prices.items():
        if type(price) is not int or price <= 0:
            raise ValueError("Invalid price")
        if price > remaining or name in attempted:
            continue
        prior, local = model["*"], model.get(bits(shape), {})
        mean = Fraction(prior[name], prior[name + "_n"])
        expected = (local.get(name, 0) + 10 * mean) / (local.get(name + "_n", 0) + 10)
        if expected > 0:
            scores[name] = expected / price
    if not scores:
        return None
    name = max(scores, key=lambda s: (scores[s], s))
    return name, scores[name]


def recommend(rows, model, *, prices, remaining, attempted=()):
    _, shape, _ = replay.observe(rows)
    return choose(shape, model, prices=prices, remaining=remaining, attempted=attempted)


@dataclass(frozen=True)
class Delivery:
    case: str
    revision: str
    source: str
    document: str
    purpose: str
    valid_from: int
    valid_until: int
    rows: tuple[dict, ...]


def acquire(rows, model, *, prices, remaining, attempted, fetch, trusted, now):
    """Trusted internal use. Recompute from actual returned events, never inferred ones."""
    selection = recommend(
        rows, model, prices=prices, remaining=remaining, attempted=attempted
    )
    if selection is None:
        return {
            "status": "no_request",
            "spent": 0,
            "rows": rows,
            "attempted": frozenset(attempted),
        }
    name, _ = selection
    case = Case(rows)
    g = case.graph
    state = {
        "source": name,
        "spent": prices[name],
        "rows": rows,
        "attempted": frozenset(attempted) | {name},
    }
    try:
        item = fetch(g.case, g.revision, name)
    except (TimeoutError, ConnectionError):
        return {**state, "status": "unavailable"}
    if item is None:
        return {**state, "status": "empty"}
    if not (
        type(item) is Delivery
        and item.case == g.case
        and item.revision == g.revision
        and item.purpose == "audit"
        and item.source == name
        and type(item.document) is str
        and item.document.strip()
        and type(item.valid_from) is int
        and type(item.valid_until) is int
        and type(now) is int
        and item.valid_from <= now < item.valid_until
        and type(item.rows) is tuple
        and trusted(item) is True
    ):
        return {**state, "status": "rejected"}
    added = []
    seen = set()
    for row in item.rows:
        if (
            type(row) is not dict
            or row.get(CASE) != g.case
            or type(row.get("EventID")) is not str
            or not row["EventID"].strip()
            or row["EventID"] in seen
        ):
            return {**state, "status": "rejected"}
        eid = row["EventID"]
        seen.add(eid)
        try:
            if replay.source(row) != name:
                return {**state, "status": "rejected"}
        except (KeyError, AttributeError):
            return {**state, "status": "rejected"}
        if eid in g.ids:
            if not any(r == row for r in rows):
                return {**state, "status": "conflict"}
        else:
            added.append(dict(row))
    if not added:
        return {**state, "status": "empty"}
    merged = [*rows, *added]
    try:
        fresh = Case(merged)
        for row in added:
            e = fresh.graph.one(row["EventID"])
            if not e:
                return {**state, "status": "conflict"}
            problem = fresh.graph.issue(e)
            if problem and not (
                name == "work"
                and problem == "missing_completion"
                and e.life in INCOMPLETE
            ):
                return {**state, "status": "conflict"}
            if e.act in LINKABLE and check_link(fresh.graph, e, e.owner, confirm=True):
                return {**state, "status": "conflict"}
    except (TypeError, ValueError, KeyError, OverflowError):
        return {**state, "status": "rejected"}
    return {
        **state,
        "status": "received",
        "rows": merged,
        "decisions": fresh.record["decisions"],
        "revision": fresh.graph.revision,
        "review_changes": sorted(
            (replay.flags(case.record) - replay.flags(fresh.record))
            | {
                k
                for k, sig in replay.signatures(case.record).items()
                if replay.signatures(fresh.record).get(k) != sig
            }
        ),
        "document": item.document,
        "legal_verdict": None,
    }


def evaluate(trials):
    """Same masked cases and per-fold budget as the v8.5 research controls."""
    models = [fit(trials, i) for i in range(replay.FOLDS)]
    groups = defaultdict(list)
    for t in trials:
        groups[t.fold, t.block].append(t)
    prices = dict.fromkeys(replay.SOURCES, 1)
    result = defaultdict(lambda: defaultdict(Counter))
    for (fold, (family, seed, rate)), block in groups.items():
        options = []
        population = Counter()
        for i, t in enumerate(block):
            best = choose(t.shape, models[fold], prices=prices, remaining=1)
            if best:
                name, score = best
                options.append((score, t.tie, i, name))
            one = t.outcomes[replay.SOURCES[0]]
            population.update(
                {
                    k: one[k]
                    for k in (
                        "lost",
                        "flags_missing",
                        "false_flags_before",
                        "errors_before",
                    )
                }
            )
        counts = Counter()
        for _, _, i, name in sorted(options, reverse=True)[: replay.SLOTS]:
            counts.update(block[i].outcomes[name])
            counts["query_" + name] += 1
        counts.update({k: n - counts[k] for k, n in population.items()})
        for scope in ("all", f"rate_{rate}", f"seed_{seed}"):
            result[family][scope].update(counts)
    return {k: dict(v) for k, v in result.items()}, models


def partitions(logs):
    return {
        key(cid): i % replay.FOLDS
        for i, cid in enumerate(sorted(logs, key=lambda x: key("review85-fold", x)))
    }
