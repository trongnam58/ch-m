"""Offer ranking on strict prefixes. No proposal writes a link or a verdict.

Only the experiment generator and scorer can see the hidden recorded owner.
The selective MLP and symbolic singleton follow the existing pinned model.
An orphan guard can defer this suggestion, never substitute an alternative.
"""

import json
from collections import Counter, defaultdict
from dataclasses import replace
from hashlib import sha256

from v5.graph import CREATE, LINKABLE, PHASE, STAGES, TERMINAL, Graph, check_link, key
from v5.neural import _score, assess, bundle, features, fold
from v80.links import paired

RATES = (5, 10, 20, 30, 50)
SEEDS = (401, 402, 403)
_GUARDS = ("v82", "possible_orphan", "any_orphan")
_RANKERS = ("raw_recent", "raw_mlp", "recent", "mlp", "last_activity", "min_degree")
_MODES = ("one", "chain", "missing_origin")
_STRESS = ("owner", "origin", "mixed", "joint")
_SOURCE = key("v83-visible-prefix")


def _risks(view, query):
    """Use only prior visible events. An orphan may be undetectable."""
    if (
        query.owner
        or view.one(query.eid) is not query
        or view.issue(query)
        or query.act not in STAGES
    ):
        raise ValueError("Expected a completed, unlinked offer event")
    orphan = defaultdict(list)
    for e in view.events:
        if e is query:
            continue
        if e.time is None or e.time >= query.time:
            raise ValueError("Not a strict prefix")
        if e.act in LINKABLE and e.owner:
            origin = view.origin(e.owner)
            if origin is None or view.issue(origin):
                orphan[e.owner].append(e)

    def excludes(e):
        if view.issue(e):
            return False
        stage = PHASE[e.act]
        return (
            e.act in TERMINAL
            or stage > PHASE[query.act]
            or (stage == PHASE[query.act] and stage in (1, 2))
        )

    possible = any(not any(map(excludes, events)) for events in orphan.values())
    return {"v82": False, "possible_orphan": possible, "any_orphan": bool(orphan)}


def _rank(view, query):
    risks = _risks(view, query)
    rank = assess(view, query)
    if any(check_link(view, query, owner) for owner in rank.feasible):
        raise ValueError("Infeasible candidate")
    return rank, risks


def _proposal(rank, defer):
    return rank.selected[0] if rank.selected and not defer else None


def suggest(rows, event_id):
    """Read a single application with an unlinked query. Return a hypothesis only.

    Even a single feasible candidate can be wrong if the real offer is
    missing and left no visible history. Verify against an independent source.
    """
    if not isinstance(event_id, str) or not event_id.strip():
        raise ValueError("Expected an EventID")
    graph = Graph.build(rows, _SOURCE)
    q = graph.one(event_id)
    if q is None or graph.issue(q) or q.owner or q.act not in STAGES:
        raise ValueError("Expected a unique unlinked completed offer event")
    prefix = _prefix(graph, q)
    view, query = _view(prefix, q, frozenset())
    rank, risks = _rank(view, query)
    deferred = risks["possible_orphan"]
    offer = _proposal(rank, deferred)
    return {
        "event_id": query.eid,
        "proposed_offer": offer,
        "issued_by": rank.issued_by if offer else "none",
        "reason": "possible_orphan" if deferred else rank.reason,
        "feasible": len(rank.feasible),
        "any_orphan": risks["any_orphan"],
        "requires_independent_verification": True,
        "updates": 0,
        "legal_verdict": None,
    }


def _prefix(graph, q):
    return tuple(e for e in graph.events if e.time is not None and e.time < q.time)


def _view(prefix, q, affected):
    # Affected creation rows disappear. Other affected rows lose OfferID.
    # Rebuild from the visible values so hidden owners never survive in UIDs.
    rows = [
        dict(e.values, OfferID=None) if i in affected else dict(e.values)
        for i, e in enumerate(prefix)
        if not (e.act == CREATE and i in affected)
    ]
    rows.append(dict(q.values, OfferID=None))
    view = Graph.build(rows, _SOURCE)
    return view, view.one(q.eid)


def _masked_graph(graph):
    """Pre-normalize the masked variants once, only for unique event IDs."""
    if len(graph.ids) != len(graph.events) or any(not e.eid for e in graph.events):
        return None
    return Graph.build([dict(e.values, OfferID=None) for e in graph.events], _SOURCE)


def _project(prefix, q, affected, masked):
    """Reindex immutable rows using only their visible values.

    Graph.build can coalesce duplicate IDs after masking. Fall back to
    rebuilding from rows for such cases to preserve its identity semantics.
    """
    if masked is None:
        return _view(prefix, q, affected)
    events = [
        masked.one(e.eid) if i in affected else e
        for i, e in enumerate(prefix)
        if not (e.act == CREATE and i in affected)
    ]
    events.append(masked.one(q.eid))
    events = [replace(e, pos=i) if e.pos != i else e for i, e in enumerate(events)]
    revision = key("v5.1", _SOURCE, masked.case, sorted(e.uid for e in events))
    view = Graph._make(masked.case, _SOURCE, revision, events, ())
    return view, view.one(q.eid)


def _choices(view, query):
    """All gated rankers use the same candidate list and most-recent tie break."""
    rank, risks = _rank(view, query)
    feasible = rank.feasible
    last = {}
    degree = Counter()
    for e in view.events:
        if e.owner and e.life == "complete":
            last[e.owner] = max(last.get(e.owner, e.time), e.time)
        if e.owner and e.act != CREATE:
            degree[e.owner] += 1

    # Ungated top-1 is for the ablation only. Reuse the gated ordering
    # when the gate removed no candidates.
    docs = rank.candidates
    raw_top = rank.ordered[0] if rank.ordered else None
    if docs != feasible:
        _, x = features(view, query)
        ordering, _ = _score(x, bundle()["models"][fold(view)])
        raw_top = docs[ordering[0]]
    selected = {
        "raw_recent": docs[0] if docs else None,
        "raw_mlp": raw_top,
        "recent": feasible[0] if feasible else None,
        "mlp": rank.ordered[0] if rank.ordered else None,
        "last_activity": max(feasible, key=last.__getitem__, default=None),
        "min_degree": min(feasible, key=degree.__getitem__, default=None),
        **{name: _proposal(rank, risks[name]) for name in _GUARDS},
    }
    return selected, feasible, rank.issued_by, risks


def _draw(case, event_id, seed):
    # Same seed and ID at every rate, yielding nested masks. Neither the
    # query's endpoint nor any label, ranking or ordinal enters this draw.
    raw = json.dumps([seed, case, event_id], separators=(",", ":")).encode()
    return int.from_bytes(sha256(raw).digest(), "big") * 100 // (1 << 256)


def _masks(case, prefix):
    for seed in SEEDS:
        draws = [
            (i, e.act == CREATE, _draw(case, e.eid, seed))
            for i, e in enumerate(prefix)
            if e.act == CREATE or e.owner
        ]
        for rate in RATES:
            origins = frozenset(
                i for i, origin, draw in draws if origin and draw < rate
            )
            owners = frozenset(
                i for i, origin, draw in draws if not origin and draw < rate
            )
            yield "owner", rate, owners
            yield "origin", rate, origins
            yield "mixed", rate, owners | origins
            # Correlated disappearance: the selected creation AND all
            # historical links to that offer are lost together.
            gone = {prefix[i].eid for i in origins if prefix[i].eid}
            yield (
                "joint",
                rate,
                origins
                | frozenset(
                    i
                    for i, e in enumerate(prefix)
                    if e.act != CREATE and e.owner in gone
                ),
            )


def _outcome(choice, owner):
    if choice is None:
        return "abstain"
    return "correct" if choice == owner else "wrong"


class _Group:
    """Keep counts and paired bootstrap inputs only. No IDs in reports."""

    def __init__(self):
        self.arms = {
            name: Counter(correct=0, wrong=0, abstain=0, infeasible=0)
            for name in (*_RANKERS, *_GUARDS)
        }
        self.issued = {
            name: {src: Counter(correct=0, wrong=0) for src in ("symbolic", "mlp")}
            for name in _GUARDS
        }
        self.counts = Counter(
            queries=0,
            ambiguous=0,
            singleton=0,
            no_candidate=0,
            target_rejected=0,
            possible_orphan=0,
            any_orphan=0,
        )
        self.clusters = defaultdict(Counter)

    def add(self, cid, owner, result):
        selected, feasible, source, risks = result
        self.counts.update(
            queries=1,
            ambiguous=int(len(feasible) > 1),
            singleton=int(len(feasible) == 1),
            no_candidate=int(not feasible),
            target_rejected=int(owner not in feasible),
            possible_orphan=int(risks["possible_orphan"]),
            any_orphan=int(risks["any_orphan"]),
        )
        for name, choice in selected.items():
            outcome = _outcome(choice, owner)
            self.arms[name][outcome] += 1
            if choice and choice not in feasible:
                self.arms[name]["infeasible"] += 1
            if name in _GUARDS and choice:
                self.issued[name][source][outcome] += 1

        cluster = self.clusters[cid]
        cluster["queries"] += 1
        a = selected["mlp"] == owner
        for name in ("recent", "last_activity", "min_degree"):
            b = selected[name] == owner
            if a != b:
                cluster[name, "gain" if a else "loss"] += 1
        # Separate the two costs of deferring the v8.2 suggestion.
        # Both denominators include every query, even prior abstentions.
        if selected["v82"] and not selected["possible_orphan"]:
            cluster[_outcome(selected["v82"], owner), "gain"] += 1

    def report(self):
        def delta(name):
            return paired(
                [
                    [row["queries"], row[name, "gain"], row[name, "loss"]]
                    for row in self.clusters.values()
                ]
            )

        arms = {}
        for name, counts in self.arms.items():
            returned = counts["correct"] + counts["wrong"]
            attempts = self.counts["queries"]
            arms[name] = {
                **counts,
                "coverage": returned / attempts if attempts else None,
                "error_given_return": counts["wrong"] / returned if returned else None,
            }
        return {
            **self.counts,
            "applications": len(self.clusters),
            "arms": arms,
            "issued": self.issued,
            "avoided_wrong_per_query": delta("wrong"),
            "deferred_correct_per_query": delta("correct"),
            **{
                "mlp_minus_" + name: delta(name)
                for name in ("recent", "last_activity", "min_degree")
            },
        }


def _trial(graph, masked, q, groups, stress):
    prefix = _prefix(graph, q)
    # Scope the cache to one query. Repeated masks still count as visits.
    cache = {}

    def predict(mask):
        if mask not in cache:
            view, query = _project(prefix, q, mask, masked)
            cache[mask] = _choices(view, query)
        return cache[mask]

    # The endpoint is used to generate two diagnostic challenges only.
    target = next(i for i, e in enumerate(prefix) if e is graph.origin(q.owner))
    chain = frozenset(
        i for i, e in enumerate(prefix) if e.act != CREATE and e.owner == q.owner
    )
    for name, mask in (
        ("one", frozenset()),
        ("chain", chain),
        ("missing_origin", frozenset({target})),
    ):
        result = predict(mask)
        if name == "missing_origin" and q.owner in result[1]:
            raise ValueError("Target was not hidden")
        groups[name].add(graph.case, q.owner, result)
        if len(result[1]) > 1:
            groups[name + "_ambiguous"].add(graph.case, q.owner, result)

    for mode, rate, mask in _masks(graph.case, prefix):
        result = predict(mask)
        by_target = stress[mode][str(rate)]
        by_target["all"].add(graph.case, q.owner, result)
        by_target["absent" if target in mask else "retained"].add(
            graph.case, q.owner, result
        )


def study(logs, *, unseen=False):
    """Assess recorded links without updating the graph, weights or thresholds."""
    groups = {
        mode + suffix: _Group() for mode in _MODES for suffix in ("", "_ambiguous")
    }
    stress = {
        mode: {
            str(rate): {s: _Group() for s in ("all", "absent", "retained")}
            for rate in RATES
        }
        for mode in _STRESS
    }
    for cid, rows in sorted(logs.items()):
        graph = Graph.build(rows, _SOURCE)
        known = key(cid) in bundle()["cases"]
        if graph.case != cid or known == unseen or (fold(graph) == "None") != unseen:
            raise ValueError("Wrong cohort or model")
        masked = _masked_graph(graph)
        for q in graph.events:
            if q.act in STAGES and q.owner and not graph.issue(q, True):
                _trial(graph, masked, q, groups, stress)

    return {
        "queries": groups["one"].counts["queries"],
        "updates": 0,
        "target": "recorded_owner_only",
        "horizon": "strict_prefix",
        "rates": list(RATES),
        "seeds": list(SEEDS),
        "primary_ranking": "one_ambiguous",
        "diagnostic_only": ["chain", "missing_origin"],
        "policy": "possible_orphan",
        "groups": {name: g.report() for name, g in groups.items()},
        "sensitivity": {
            mode: {
                r: {s: g.report() for s, g in strata.items()}
                for r, strata in rates.items()
            }
            for mode, rates in stress.items()
        },
    }
