"""Paired link recovery separate from decisions. Hidden owners only reach scoring."""

from collections import Counter, defaultdict

from v5 import neural
from v5.experiments.ranking import SEEDS, Tally, pool, prefix, rate_masks
from v5.graph import CREATE, DEV_SHA, RESERVED, STAGES, Graph, key

EXTRA = (
    "no_gate_recent",
    "no_gate_mlp",
    "symbolic_only",
    "recent",
    "ranked",
    "selective",
    "recent_same_queries",
)


def propose(g, q):
    a = neural.assess(g, q)
    docs, x = neural.features(g, q)
    raw = ()
    if docs:
        model = neural.bundle()["models"][neural.fold(g)]
        order, _ = neural._score(x, model)
        raw = tuple(docs[i] for i in order)
    return a, {
        "no_gate_recent": tuple(docs),
        "no_gate_mlp": raw,
        "symbolic_only": a.feasible if len(a.feasible) == 1 else (),
        "recent": a.feasible,
        "ranked": a.ordered,
        "selective": a.selected,
        "recent_same_queries": a.feasible if a.selected else (),
    }


class Scores:
    def __init__(self):
        self.total = Tally()
        self.ambiguous = Tally()
        self.totals = {name: Counter() for name in EXTRA}

    def add(self, cid, proposals, owner):
        assessment, methods = proposals
        self.total.add(cid, assessment, owner)
        if len(assessment.feasible) > 1:
            self.ambiguous.add(cid, assessment, owner)
        for name, items in methods.items():
            d = self.totals[name]
            d["queries"] += 1
            d["issued"] += bool(items)
            d["top1"] += bool(items and owner == items[0])
            d["top2"] += owner in items[:2]
            d["probes"] += (
                items[:2].index(owner) + 1 if owner in items[:2] else len(items[:2])
            )
            d["withheld_correct_top1"] += (
                int(
                    not items
                    and bool(assessment.ordered)
                    and assessment.ordered[0] == owner
                )
                if name == "selective"
                else 0
            )

    def report(self):
        results = {}
        for k, d in self.totals.items():
            n = d["queries"]
            m = d["issued"]
            results[k] = {
                "queries": n,
                "issued": m,
                "top1": d["top1"],
                "top2": d["top2"],
                "probes": d["probes"],
                "coverage": m / n if n else None,
                "recovery": d["top1"] / n if n else None,
                "conditional_risk": 1 - d["top1"] / m if m else None,
                "probes_per_top2_hit": d["probes"] / d["top2"] if d["top2"] else None,
                "withheld_correct_top1": d["withheld_correct_top1"]
                if k == "selective"
                else None,
            }
        return {
            "all": self.total.report(),
            "ambiguous": self.ambiguous.report(),
            "extra": results,
        }


def benchmark(graphs, digest):
    if (
        digest not in (DEV_SHA, RESERVED)
        or not graphs
        or any(g.source != digest for g in graphs)
    ):
        raise ValueError("Mismatched link cohort")
    multi = [g for g in graphs if len(g.members(CREATE)) >= 2]
    folds = {g.case: neural.fold(g) for g in multi}
    if digest == RESERVED and any(x != "None" for x in folds.values()):
        raise ValueError("Training case in heldout")
    eligible = pool(multi)
    levels = defaultdict(list)
    for pct, seed, hidden in rate_masks(multi):
        levels[str(pct)].append((seed, hidden))
    levels["single"] = [(None, None)]
    levels["all"] = [(None, eligible)]
    out = {}
    for level, experiments in levels.items():
        scores = {"prefix": Scores(), "retrospective": Scores()}
        masks = []
        for seed, mask in experiments:
            if mask is not None:
                masks.append(
                    {
                        "seed": seed,
                        "hidden": len(mask),
                        "eligible": len(eligible),
                        "fraction": len(mask) / len(eligible) if eligible else None,
                        "sha256": key(sorted(mask)),
                    }
                )
            for g in multi:
                queries = {
                    (g.case, e.eid)
                    for e in g.events
                    if e.act in STAGES and (g.case, e.eid) in eligible
                }
                targets = queries if mask is None else queries & mask
                if not targets:
                    continue
                for part in [{x} for x in sorted(targets)] if mask is None else [mask]:
                    rows = [
                        dict(e.values, OfferID=None)
                        if (g.case, e.eid) in part
                        else dict(e.values)
                        for e in g.events
                    ]
                    h = Graph.build(rows, key("masked-view"))
                    if neural.fold(h) != folds[g.case]:
                        raise ValueError("Model routing changed")
                    for _, eid in sorted(targets & part):
                        q = h.one(eid)
                        if q.owner:
                            raise ValueError("Mask failure")
                        for horizon, v in (
                            ("prefix", prefix(h, q)),
                            ("retrospective", h),
                        ):
                            predicted = propose(v, v.one(eid))
                            scores[horizon].add(g.case, predicted, g.one(eid).owner)
        out[level] = {"masks": masks, **{k: t.report() for k, t in scores.items()}}
    return {
        "applications": len(multi),
        "eligible": len(eligible),
        "seeds": SEEDS,
        "model_routing": key(folds),
        "levels": out,
    }
