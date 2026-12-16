"""Offer evidence graph. Candidate hints have no authority to add a verified edge."""

from collections import defaultdict
from decimal import Decimal, InvalidOperation
from itertools import product

import pandas as pd

from src.loan_v3.common import CONFIG

CREATE = "O_Create Offer"
ACCEPT = "O_Accepted"
RETURN = "O_Returned"
UNKNOWN = {
    "",
    "unknown",
    "none",
    "na",
    "n/a",
    "null",
    "nan",
    "nat",
    "<na>",
    "missing",
    "-",
}


def clean(v):
    return (
        str(v).strip()
        if v is not None and str(v).strip().lower() not in UNKNOWN
        else None
    )


def timestamp(raw):
    if clean(raw) is None:
        return None
    ts = pd.Timestamp(raw)
    if ts.tz is None:
        raise ValueError("Evidence requires timezone-aware timestamps")
    return ts.value


def numeric(raw):
    try:
        x = Decimal(str(raw))
        if x.is_finite() and x >= 0:
            return x
    except InvalidOperation:
        pass
    return None


def minimal_requests(gaps, verified=(), *, rules=None, costs=None):
    """Enumerate an AND of ORs, subtract verified facts, keep the inclusion antichain."""
    rules = CONFIG["requirements"] if rules is None else rules
    costs = CONFIG["costs"] if costs is None else costs
    required = sorted(set(gaps))
    if not required:
        return []
    if any(not rules.get(g) or not all(rules[g]) for g in required):
        raise ValueError("No admissible evidence plan for this gap")
    options = {
        frozenset().union(*bundle) - set(verified)
        for bundle in product(*(rules[g] for g in required))
    }
    if frozenset() in options:
        return []
    keep = [sorted(x) for x in options if not any(y < x for y in options)]
    return sorted(keep, key=lambda x: (sum(costs[t] for t in x), len(x), x))


class EvidenceGraph:
    """Rebuild typed relations from visible raw fields only. IDs are local to one application."""

    def __init__(self, events):
        self.nodes = {}
        self.edges = defaultdict(list)
        self.acceptances = []
        self.creations = []
        self.by_owner = defaultdict(list)
        self.unlinked = defaultdict(list)
        self.conflicts = defaultdict(list)
        self.history = defaultdict(list)
        seen = {
            clean(e.get("offer_id")) for e in events if e["activity"].startswith("O_")
        } - {None}
        raw_owners = defaultdict(set)
        for e in events:
            eid = clean(e.get("event_id"))
            raw = clean(e.get("offer_id"))
            if (
                e["activity"] == CREATE
                and eid
                and raw
                and (clean(e.get("lifecycle")) or "").lower() in ("complete", "")
            ):
                raw_owners[eid].add(raw)
        for index, e in enumerate(events):
            activity = e["activity"]
            owner = clean(e.get("offer_id"))
            eid = clean(e.get("event_id"))
            node = {
                "activity": activity,
                "owner": owner,
                "eid": eid,
                "time": timestamp(e.get("time")),
                "life": (clean(e.get("lifecycle")) or "").lower(),
                "score": numeric(e.get("score")),
                "witness": clean(e.get("event_node")) or f"row:{index}",
            }
            self.nodes[index] = node
            if activity == ACCEPT and node["life"] in ("complete", ""):
                self.acceptances.append(index)
            if activity == CREATE:
                if node["life"] not in ("complete", ""):
                    continue
                self.creations.append(index)
                if len(raw_owners[eid]) > 1 or (owner and eid in seen and owner != eid):
                    implicated = raw_owners[eid] | ({eid} if eid in seen else set())
                    for k in sorted(implicated):
                        self.conflicts[k].append(index)
                        self.edges["CONFLICTS_WITH"].append([index, k])
                    continue
                owner = owner or (eid if eid in seen else None)
                node["owner"] = owner
                if owner:
                    self.by_owner[owner].append(index)
                    self.edges["CREATION_OF"].append([index, owner])
                elif eid:
                    # This identifier can suggest a lookup. It does not establish a link.
                    self.unlinked[eid].append(index)
            elif owner and node["life"] == "complete":
                self.history[owner].append(index)
                self.edges[
                    "ACCEPTANCE_OF" if activity == ACCEPT else "RECORDED_FOR"
                ].append([index, owner])

    def rank(self, trigger, semantic=None):
        """Only order unconfirmed possible owners. Never use score values as a shortcut."""
        stop = self.nodes[trigger]["time"]
        if stop is None:
            return []
        ranks = []
        for owner, idx in (dict(self.unlinked) | dict(self.by_owner)).items():
            prior = [
                self.nodes[i]["time"]
                for i in idx
                if self.nodes[i]["life"] == "complete"
                and self.nodes[i]["time"] is not None
                and self.nodes[i]["time"] < stop
            ]
            if not prior or owner in self.conflicts:
                continue
            actions = {
                self.nodes[i]["activity"]
                for i in self.history[owner]
                if self.nodes[i]["time"] is not None and self.nodes[i]["time"] < stop
            }
            if semantic is None:
                weight = float(RETURN in actions)
            else:
                weight = max((semantic.get(a, -1.0) for a in actions), default=-1.0)
            ranks.append((weight, max(prior), owner))
        return sorted(ranks, key=lambda x: (-x[0], -x[1], x[2]))

    def observed_signals(self, trigger):
        # A partial log may always have an unobserved owner.
        stop = self.nodes[trigger]["time"]
        if stop is None:
            return ["UNKNOWN"]
        possible = {"UNKNOWN"}
        for i in self.creations:
            n = self.nodes[i]
            if (
                n["time"] is not None
                and n["time"] < stop
                and n["score"] is not None
                and n["life"] == "complete"
            ):
                possible.add("POSITIVE" if n["score"] else "ZERO")
        return sorted(possible)

    def assess(self, trigger, semantic=None):
        result = {
            "status": "NOT_ACTIVATED",
            "confirmed": None,
            "candidates": [],
            "requests": [],
            "trigger": None,
            "witnesses": [],
            "gaps": [],
            "ties": [],
            "possible_signals": [],
        }
        if trigger is None:
            return result
        t = self.nodes[trigger]
        owner = t["owner"]
        result["trigger"] = t["witness"]
        gaps = set()
        witnesses = {trigger}
        if not t["life"]:
            gaps.add("lifecycle")
        if t["time"] is None:
            gaps.add("trigger")
        ranks = self.rank(trigger, semantic)
        conflict = False
        values = set()
        collisions = [
            k
            for k in self.acceptances
            if k != trigger
            and t["eid"]
            and self.nodes[k]["eid"] == t["eid"]
            and (self.nodes[k]["owner"], self.nodes[k]["time"]) != (owner, t["time"])
        ]
        if collisions:
            conflict = True
            gaps.add("conflicting_owner")
            witnesses.update(collisions)
        elif not owner:
            gaps.add("identity")
            result["possible_signals"] = self.observed_signals(trigger)
            bands = defaultdict(list)
            for weight, time, k in ranks:
                bands[weight, time].append(k)
            result["ties"] = [row for row in bands.values() if len(row) > 1]
            result["candidates"] = [k for w, stamp, k in ranks]
            result["candidate_edges"] = [
                [k, "CANDIDATE_FOR", t["witness"]] for _, _, k in ranks
            ]
        elif self.conflicts.get(owner):
            gaps.add("conflicting_owner")
            witnesses.update(self.conflicts[owner])
            conflict = True
        else:
            if t["life"] == "complete" and t["eid"]:
                result["confirmed"] = owner
            elif not t["eid"]:
                gaps.add("identity")
            idx = self.by_owner.get(owner, [])
            if not idx:
                gaps.add("creation")
            before = False
            for i in idx:
                node = self.nodes[i]
                if (
                    t["time"] is not None
                    and node["time"] is not None
                    and node["time"] > t["time"]
                ):
                    continue
                witnesses.add(i)
                if not node["life"]:
                    gaps.add("lifecycle")
                if not node["eid"]:
                    gaps.add("creation")
                if node["time"] is None or node["time"] == t["time"]:
                    gaps.add("time")
                if (
                    node["time"] is not None
                    and t["time"] is not None
                    and node["time"] < t["time"]
                ):
                    before = True
                if node["score"] is None:
                    gaps.add("score")
                else:
                    values.add(node["score"])
            if idx and not before and not gaps:
                gaps.add("creation")
            if len(values) > 1:
                conflict = True
                gaps.add("conflicting_score")
            if before:
                result["candidates"] = [owner]
        if conflict:
            status = "CONFLICT"
        elif gaps or not values:
            status = "INSUFFICIENT"
        else:
            status = "ZERO" if values == {0} else "POSITIVE"
        result.update(
            status=status,
            gaps=sorted(gaps),
            requests=minimal_requests(gaps),
            witnesses=[self.nodes[i]["witness"] for i in sorted(witnesses)],
        )
        return result


def review_signals(events):
    tagged = [
        dict(e, event_node=e.get("event_node") or f"row:{i}")
        for i, e in enumerate(events)
    ]
    view = EvidenceGraph(tagged)
    if not view.acceptances:
        return [view.assess(None)]
    result = []
    for i in view.acceptances:
        cutoff = view.nodes[i]["time"]
        use = [
            k
            for k, n in view.nodes.items()
            if n["time"] is None or (cutoff is not None and n["time"] <= cutoff)
        ]
        visible = EvidenceGraph([tagged[k] for k in use])
        result.append(visible.assess(use.index(i)))
    return result
