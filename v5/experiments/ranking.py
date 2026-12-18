"""Paired, dev-only link tests. All filtering is blind to the original owner."""

from collections import Counter, defaultdict

import numpy as np

from ..graph import CREATE, DEV_SHA, LINKABLE, STAGES, Graph, key
from ..neural import assess, fold

SEEDS = (5101, 5102, 5103)


def prefix(g, q):
    """Exclude every other event at t, since physical row order is not chronology."""
    return g._make(
        g.case,
        g.source,
        g.revision,
        [e for e in g.events if e is q or (e.time is not None and e.time < q.time)],
        g.changes,
    )


def pool(graphs):
    return {
        (g.case, e.eid)
        for g in graphs
        for e in g.events
        if e.act in LINKABLE and e.owner and not g.issue(e, True)
    }


def rate_masks(graphs, seeds=SEEDS):
    eligible = pool(graphs)
    for seed in seeds:
        ordered = sorted(eligible, key=lambda pair: key(seed, *pair))
        for pct in (5, 10, 20, 30, 50):
            yield pct, seed, frozenset(ordered[: (len(ordered) * pct + 50) // 100])


class Tally:
    def __init__(self):
        self.n = Counter()
        self.methods = {
            name: Counter()
            for name in ("recent", "ranked", "selective", "recent_same_queries")
        }
        self.units = defaultdict(lambda: np.zeros(3, dtype=int))

    def add(self, cid, a, y):
        n = self.n
        n["queries"] += 1
        n[
            "zero" if not a.feasible else "one" if len(a.feasible) == 1 else "multiple"
        ] += 1
        n["truth_filtered"] += int(y not in a.feasible)
        n["missing_before_filter"] += int(y not in a.candidates)
        n["mlp_calls"] += int(len(a.feasible) > 1)
        n["reason_" + a.reason] += 1
        for method, ranking in (
            ("recent", a.feasible),
            ("ranked", a.ordered),
            ("selective", a.selected),
            ("recent_same_queries", a.feasible if a.selected else ()),
        ):
            c = self.methods[method]
            if ranking:
                c["issued"] += 1
                c["correct"] += int(y == ranking[0])
                c["in_top2"] += int(y in ranking[:2])
        if len(a.feasible) > 1:
            self.units[cid] += np.array(
                [
                    1,
                    int(y == a.ordered[0]) - int(y == a.feasible[0]),
                    int(y in a.ordered[:2]) - int(y in a.feasible[:2]),
                ]
            )

    def report(self):
        n = self.n["queries"]
        results = {
            **self.n,
            "queries": n,
            "zero": self.n["zero"],
            "one": self.n["one"],
            "multiple": self.n["multiple"],
            "truth_filtered": self.n["truth_filtered"],
            "methods": {},
        }
        for name, c in self.methods.items():
            k = c["issued"]
            results["methods"][name] = {
                "issued": k,
                "top1": c["correct"],
                "top2": c["in_top2"],
                "coverage": k / n if n else None,
                "recovery": c["correct"] / n if n else None,
                "conditional_risk": (k - c["correct"]) / k if k else None,
            }
        if self.units:
            # Combine repeated masks of one case before resampling applications.
            values = np.stack([self.units[c] for c in sorted(self.units)])
            ix = np.random.default_rng(5101).integers(
                len(values), size=(10000, len(values))
            )
            sums = values[ix].sum(axis=1)
            results["ambiguous_paired"] = {
                "cases": len(values),
                "n": int(values[:, 0].sum()),
                "ranked_minus_recent_top1": int(values[:, 1].sum()),
                "ranked_minus_recent_top2": int(values[:, 2].sum()),
                "top1_delta_pp_95": np.percentile(
                    100 * sums[:, 1] / sums[:, 0], [2.5, 97.5]
                ).tolist(),
            }
        return results


def benchmark(graphs):
    if any(g.source != DEV_SHA for g in graphs):
        raise ValueError("Dev only")
    multi = [g for g in graphs if len(g.members(CREATE)) >= 2]
    assignments = {g.case: fold(g) for g in multi}
    eligible = pool(multi)
    if not eligible:
        raise ValueError("No eligible multi-offer links for dev benchmark")
    output = {}
    levels = defaultdict(list)
    for pct, seed, mask in rate_masks(multi):
        levels[str(pct)].append((seed, mask))
    levels["single"] = [(None, None)]
    levels["all"] = [(None, eligible)]
    for level, experiments in levels.items():
        scores = {k: (Tally(), Tally()) for k in ("retrospective", "prefix")}
        masks = []
        for seed, mask in experiments:
            if mask is not None:
                masks.append(
                    {
                        "seed": seed,
                        "hidden": len(mask),
                        "eligible": len(eligible),
                        "fraction": len(mask) / len(eligible),
                        "sha256": key(sorted(mask)),
                    }
                )
            for g in multi:
                group = {
                    (g.case, e.eid)
                    for e in g.events
                    if e.act in STAGES and (g.case, e.eid) in eligible
                }
                targets = group if mask is None else group & mask
                if not targets:
                    continue
                for part in [{x} for x in sorted(targets)] if mask is None else [mask]:
                    rows = [
                        dict(e.values, OfferID=None)
                        if (g.case, e.eid) in part
                        else dict(e.values)
                        for e in g.events
                    ]
                    h = Graph.build(
                        rows,
                        key("dev-mask", g.case, level, seed, sorted(targets & part)),
                    )
                    if fold(h) != assignments[g.case]:
                        raise ValueError("Changed model fold")
                    for _, event_id in sorted(targets & part):
                        e = h.one(event_id)
                        for horizon, visible in (
                            ("retrospective", h),
                            ("prefix", prefix(h, e)),
                        ):
                            a = assess(
                                visible,
                                visible.one(event_id),
                                model_name=assignments[g.case],
                            )
                            truth = g.one(event_id).owner
                            all_rows, ambiguous = scores[horizon]
                            all_rows.add(g.case, a, truth)
                            if len(a.feasible) > 1:
                                ambiguous.add(g.case, a, truth)
        output[level] = {
            "masks": masks,
            **{
                k: {"all": t.report(), "ambiguous": m.report()}
                for k, (t, m) in scores.items()
            },
        }
    return {
        "applications": len(multi),
        "seeds": SEEDS,
        "fold_commitment": key(assignments),
        "thresholds": "transferred unchanged, exploratory only",
        "levels": output,
    }
