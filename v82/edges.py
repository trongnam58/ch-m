"""Dev-only stress of a pinned out-of-fold MLP. Predictions cannot modify a log."""

from collections import Counter, defaultdict

from v5.graph import CREATE, STAGES, Graph, check_link, key
from v5.neural import assess, bundle, fold
from v80.links import paired


def orders(view, query):
    """All three rankers share a symbolic gate and the same historical prefix."""
    if query.owner or any(
        e is not query and (e.time is None or e.time >= query.time) for e in view.events
    ):
        raise ValueError("Visible target or future event")
    candidates = assess(view, query)
    last = {}
    for e in view.events:
        if e.owner and e.life == "complete":
            last[e.owner] = max(last.get(e.owner, e.time), e.time)
    activity = tuple(sorted(candidates.feasible, key=lambda i: -last[i]))
    methods = {
        "recent": candidates.feasible,
        "last_activity": activity,
        "mlp": candidates.ordered,
        "mlp_selective": candidates.selected,
    }
    if any(check_link(view, query, owner) for ids in methods.values() for owner in ids):
        raise ValueError("Infeasible recommendation")
    return methods


def mask(original, event, mode):
    # Remove the answer from the query before building a view. In the no-origin
    # challenge the true creation node is absent, even if another could be ranked.
    if mode not in ("one", "chain", "missing_origin"):
        raise ValueError("Unknown edge stress")
    data = []
    for e in original.events:
        if e is not event and (e.time is None or e.time >= event.time):
            continue
        if mode == "missing_origin" and e.act == CREATE and e.eid == event.owner:
            continue
        row = dict(e.values)
        if e is event or (
            mode == "chain" and e.act != CREATE and e.owner == event.owner
        ):
            row["OfferID"] = None
        data.append(row)
    view = Graph.build(data, key("v82-masked"))
    return view, view.one(event.eid)


def study(logs, *, unseen=False):
    summary = defaultdict(lambda: defaultdict(Counter))
    clusters = defaultdict(lambda: defaultdict(lambda: [0, 0, 0]))
    for cid, rows in sorted(logs.items()):
        original = Graph.build(rows, key("v82-edge"))
        known = key(cid) in bundle()["cases"]
        if (
            original.case != cid
            or known == unseen
            or (fold(original) == "None") != unseen
        ):
            raise ValueError("Wrong model for the requested cohort")
        for e in original.events:
            if e.act not in STAGES or not e.owner or original.issue(e, True):
                continue
            for mode in ("one", "chain", "missing_origin"):
                view, query = mask(original, e, mode)
                answers = orders(view, query)
                recent = answers["recent"]
                groups = [mode]
                if len(recent) > 1:
                    groups.append(mode + "_ambiguous")
                    if e.owner in recent and recent[0] != e.owner:
                        groups.append(mode + "_recent_wrong")
                if mode == "missing_origin" and e.owner in recent:
                    raise ValueError("Endpoint was not hidden")
                for group in groups:
                    for name, ranking in answers.items():
                        idx = ranking.index(e.owner) + 1 if e.owner in ranking else 0
                        summary[group][name].update(
                            trials=1,
                            top1=int(idx == 1),
                            top2=int(0 < idx <= 2),
                            abstain=int(not ranking),
                            wrong_return=int(bool(ranking) and idx != 1),
                            rank_sum=idx,
                            found=int(idx > 0),
                            inspections=idx or len(ranking),
                            missing_target=int(e.owner not in recent),
                        )
                    a = bool(answers["mlp"] and answers["mlp"][0] == e.owner)
                    b = bool(recent and recent[0] == e.owner)
                    delta = clusters[group][cid]
                    delta[0] += 1
                    delta[1] += int(a and not b)
                    delta[2] += int(b and not a)
    return {
        "updates": 0,
        "target": "recorded_owner_only",
        "horizon": "strict_prefix",
        "groups": {
            g: {
                "arms": dict(row),
                "mlp_minus_recent": paired(list(clusters[g].values())),
            }
            for g, row in summary.items()
        },
    }
