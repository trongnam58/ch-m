"""Paired hidden-edge experiment. No inference result becomes a graph fact."""

from collections import Counter

import numpy as np

from v5.experiments.ranking import prefix
from v5.graph import STAGES, Graph, check_link, key
from v5.neural import _score, assess, bundle, features, fold

ARMS = ("recent", "mlp", "gated_recent", "gated_mlp")


def paired(clusters):
    """Resample whole applications with replacement. Preserve all their edges."""
    if not clusters:
        return None
    values = np.asarray(clusters, dtype=int)
    rng = np.random.default_rng(8001)
    draws = rng.integers(0, len(values), size=(2000, len(values)))
    total = values[draws].sum(axis=1)
    delta = (total[:, 1] - total[:, 2]) / total[:, 0]
    return {
        "unit": "applications_with_eligible_edges",
        "applications": len(clusters),
        "gain": int(values[:, 1].sum()),
        "loss": int(values[:, 2].sum()),
        "difference": float((values[:, 1] - values[:, 2]).sum() / values[:, 0].sum()),
        "percentile_95": np.quantile(delta, [0.025, 0.975]).tolist()
        if len(values) > 1
        else None,
        "draws": 2000,
        "seed": 8001,
    }


def experiment(logs):
    totals = Counter()
    clusters = []
    hard = []
    arms = {
        a: Counter(attempts=0, returned=0, hit=0, infeasible=0, ambiguous_hits=0)
        for a in ARMS
    }
    for cid, rows in sorted(logs.items()):
        trial = [0, 0, 0]
        difficult = [0, 0, 0]
        original = Graph.build(rows, key("v80-edge"))
        if original.case != cid:
            raise ValueError("Case mismatch")
        for e in original.events:
            if e.act not in STAGES or not e.owner or original.issue(e, True):
                continue
            # Remove the true endpoint before generating candidates and scores.
            masked = Graph.build(
                [
                    dict(r.values, OfferID=None) if r is e else dict(r.values)
                    for r in original.events
                ],
                key("hidden"),
            )
            view = prefix(masked, masked.one(e.eid))
            q = view.one(e.eid)
            if q.owner is not None:
                raise ValueError("Target leakage")
            docs, x = features(view, q)
            rank = assess(view, q)
            model = bundle()["models"][fold(view)]
            order = _score(x, model)[0] if docs else []
            answers = [docs, [docs[i] for i in order], rank.feasible, rank.ordered]
            totals["queries"] += 1
            totals["no_candidate"] += not docs
            totals["target_rejected"] += e.owner not in rank.feasible
            ambiguous = len(rank.feasible) > 1
            totals["ambiguous"] += ambiguous
            gain = bool(rank.ordered and rank.ordered[0] == e.owner)
            recent = bool(rank.feasible and rank.feasible[0] == e.owner)
            for group in [trial, difficult] if ambiguous else [trial]:
                group[0] += 1
                group[1] += gain and not recent
                group[2] += recent and not gain
            for arm, ids in zip(ARMS, answers, strict=True):
                choice = ids[0] if ids else None
                invalid = bool(choice and check_link(view, q, choice))
                if arm.startswith("gated") and invalid:
                    raise ValueError("Unsafe recommendation")
                arms[arm].update(
                    attempts=1,
                    returned=bool(choice),
                    hit=choice == e.owner,
                    infeasible=invalid,
                    ambiguous_hits=ambiguous and choice == e.owner,
                )
        if trial[0]:
            clusters.append(trial)
        if difficult[0]:
            hard.append(difficult)
    return {
        "queries": totals["queries"],
        "ambiguous": totals["ambiguous"],
        "no_candidate": totals["no_candidate"],
        "target_rejected": totals["target_rejected"],
        "arms": arms,
        "gated_mlp_minus_gated_recent": paired(clusters),
        "ambiguous_only": paired(hard),
        "horizon": "strict_prefix",
        "updates": 0,
        "unit": "single_hidden_recorded_edge",
    }
