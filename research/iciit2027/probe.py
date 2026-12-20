"""Synthetic counterexamples for the research note. No BPIC files, LLM or heldout.

Run at the repository root with python -B -m research.iciit2027.probe.
A trial asks for ONE valid dispatch backing a single R15 cancellation.
Only positive claims are counted. Abstention includes a status-only answer.
"""
from collections import defaultdict
from itertools import combinations, product
import json

from v5.graph import ACCEPT, CREATE, CREATED, ONLINE, SENT, Graph, catalog, key
from v5.symbolic import close_in_time
from v52.controls import YES, visible
from v55.controls import event, run
from v55.policy import AMOUNT, APP, assess, valid_dispatch


def require(value, message):
    if not value:
        raise ValueError(message)


def trace(layout):
    # V valid, L too early, O wrong channel, X extra hidden same-stage dispatch.
    rows = [event("app", APP, 1)]
    for i, kind in enumerate(layout):
        owner = f"o{i}"
        rows.extend([
            event(owner, CREATE, 2 + i),
            event(f"c{i}", CREATED, 5 + i, owner),
            event(f"s{i}", ONLINE if kind == "O" else SENT,
                  (9 if kind == "L" else 16) + i, owner),
        ])
        if kind == "X":
            rows.append(event(f"d{i}", SENT, 20 + i, owner))
    return visible(rows + [event("cancel", "A_Cancelled", 30)])


def projection(rows, mask):
    allowed = {f"o{i}" for i in range(3) if mask & (1 << i)}
    return [r for r in rows if not r["EventID"].startswith("d")
            and r.get("OfferID", r["EventID"]) in allowed | {"app", "cancel"}]


def evaluate(rows):
    rec = assess(rows)
    label = rec["decisions"]["R15"]
    if label != YES:
        return label, None
    # Recover the dispatch that v5.5 actually cited, without exposing internal IDs.
    index = rec["event_index"]
    path, = rec["details"]["R15"]["citations"]
    dispatch, = [rows[index[c]["visible_row"] - 1] for c in path
                 if index[c]["activity"] == SENT]
    return label, dispatch["EventID"]


def full_supports(rows):
    # Trusted computation. This enumerator only covers the fixture grammar.
    graph = Graph.build(rows, key("blind-view"))
    anchor, = graph.members("A_Cancelled")
    return {e.eid for e in graph.members(SENT)
            if valid_dispatch(graph, e) and close_in_time(e, anchor, graph.rules["R15"])}


def observations(rows, label):
    # The viewer sees the status, the authorized rows and no version, reason or digest.
    return label, json.dumps(rows, sort_keys=True)


def explain(view, policy, extra):
    """Closed form only for this finite grammar, using released facts only.

    An unseen offer can carry the sole witness. An apparently valid send
    can have a hidden duplicate. Under P1 the attestation refers to a fixed
    authorized scope, not to arbitrary subsets supplied by the viewer.
    """
    label, raw = view
    if label != YES:
        return ()
    if policy == "P2_per_send":
        return extra[:1]
    graph = Graph.build(json.loads(raw), key("visible"))
    if policy == "P0_status" and len(graph.members(CREATE)) != 3:
        return ()
    if policy == "P1_exists" and not extra:
        return ()
    anchor, = graph.members("A_Cancelled")
    return tuple(sorted(e.eid for e in graph.members(SENT)
                        if close_in_time(e, anchor, catalog()["R15"])))


def robust_sets(trials):
    """Check the smallest witness sets against exhaustive completions.

    A set of size >1 means 'at least one of these sends qualifies'. Never
    count that as an exact citation. The viewer is allowed this logical
    consequence of the released information in the three test policies.
    """
    result = {}
    for policy in ("P0_status", "P1_exists", "P2_per_send"):
        groups = defaultdict(list)
        for view, _, _, _, _, supports, oracle in trials:
            extra = {"P0_status": None, "P1_exists": bool(supports),
                     "P2_per_send": tuple(sorted(supports))}[policy]
            groups[view, extra].append(oracle)
        totals = dict(exact=0, either_two=0, any_of_three=0, no_citation=0)
        for (view, extra), options in groups.items():
            pool = sorted(set.union(*options))
            chosen = next((subset for k in range(1, len(pool) + 1)
                           for subset in combinations(pool, k)
                           if all(s.intersection(subset) for s in options)), ())
            actual = explain(view, policy, extra)
            require(actual == chosen, ("finite oracle mismatch", policy, actual, chosen))
            category = ("no_citation", "exact", "either_two", "any_of_three")[len(actual)]
            totals[category] += len(options)
        result[policy] = totals
    return result


def grid():
    trials, worlds, cache = [], defaultdict(list), {}
    for layout in product("VLOX", repeat=3):
        rows = trace(layout)
        label, first = evaluate(rows)
        # Independent by construction within the stated 3-offer grammar only.
        expected = {f"s{i}" for i, kind in enumerate(layout) if kind == "V"}
        supports = full_supports(rows)
        require(supports == expected and (label == YES) == bool(expected),
                ("full ledger", layout, label))
        for mask in range(8):
            shown = projection(rows, mask)
            view = observations(shown, label)
            if view[1] not in cache:
                cache[view[1]] = evaluate(shown)
            _, replay = cache[view[1]]
            permitted = {r["EventID"] for r in shown}
            public_supports = supports & permitted
            oracle = {f"s{i}" for i, kind in enumerate(layout)
                      if kind == "V" and mask & (1 << i)}
            require(public_supports == oracle, ("policy", layout, mask))
            worlds[view].append(oracle)
            trials.append((view, label, first, replay, permitted, public_supports, oracle))

    # A specific citation under the status-only policy must hold in every
    # indistinguishable completion. This intersection uses the whole finite
    # design space, so it is an oracle bound, not a deployed retrieval algorithm.
    stable = {v: set.intersection(*options) for v, options in worlds.items()}
    counts = defaultdict(lambda: dict(issued=0, valid=0, wrong_label=0, wrong_support=0))
    outputs = defaultdict(set)
    for view, label, first, replay, permitted, supports, oracle in trials:
        candidates = {
            "single_citation_filter": first if first in permitted else None,
            "visible_replay": replay,
            "replay_with_status_check": replay if label == YES else None,
            "status_only_stable_oracle": min(stable[view], default=None),
            "authorized_validity_first_only": replay if replay in supports else None,
            "authorized_validity_search": min(supports, default=None),
        }
        for method, chosen in candidates.items():
            metrics = counts[method]
            if method.startswith("authorized_validity"):
                obs = (view, tuple(sorted(supports)))
            else:
                obs = view
            outputs[method, obs].add(chosen)
            if chosen is None:
                continue
            require(chosen in permitted, ("hidden row", method))
            metrics["issued"] += 1
            if chosen in oracle:
                metrics["valid"] += 1
            elif label != YES:
                metrics["wrong_label"] += 1
            else:
                metrics["wrong_support"] += 1
    for method, metrics in counts.items():
        groups = [out for (m, _), out in outputs.items() if m == method]
        metrics["varying_groups"] = sum(len(out) > 1 for out in groups)
        metrics["groups"] = len(groups)
    return dict(layouts=4**3, queries=len(trials),
                full_positive=sum(t[1] == YES for t in trials),
                visible_valid_exists=sum(bool(t[-1]) for t in trials), methods=dict(counts),
                robust_statements=robust_sets(trials))


def counterexamples():
    app = event("app", APP, 1, **{AMOUNT: 100})
    offer = event("o", CREATE, 2, MonthlyCost=10, OfferedAmount=100)
    base = [app, offer, event("c", CREATED, 3, "o")]
    sent = event("s", SENT, 4, "o")
    examples = [
        ("R12", base + [event("w", "W_Call after offers", 5),
                        event("v", "A_Validating", 6)], event("s", SENT, 7, "o")),
        ("R15", base + [sent, event("cancel", "A_Cancelled", 12)],
         event("other", SENT, 7, "o")),
        ("R20", [app], event("x", "A_Concept", 2, **{AMOUNT: 120})),
        ("R21", [app, offer], event("other", CREATE, 3, MonthlyCost=0, OfferedAmount=100)),
    ]
    flips = {}
    for code, shown, hidden in examples:
        full = assess(shown + [hidden])["decisions"][code]
        partial = assess(shown)["decisions"][code]
        require(full != YES and partial == YES, code)
        flips[code] = {"full": full, "projected": partial}

    a, b = trace("VXL"), trace("XVL")
    require(observations(projection(a, 3), evaluate(a)[0]) ==
            observations(projection(b, 3), evaluate(b)[0]), "views differ")
    require(full_supports(a) == {"s0"} and full_supports(b) == {"s1"}, "witnesses")
    require(projection(a, 7) == projection(b, 7), "all three offers shown")
    reasons = {}
    for value in [0, None]:
        rows = base + [sent, event("accept", ACCEPT, 7, "o"), event("p", "A_Pending", 8)]
        if value is not None:
            rows[1] = offer | {"CreditScore": value}
        out = assess(rows)
        require(out["decisions"]["R17"] == "UNKNOWN", "R17")
        reasons["absent" if value is None else "zero"] = out["details"]["R17"]["reasons"]
    require(reasons["absent"] != reasons["zero"], "R17 reasons")
    return dict(flips=flips, r17_unknown_reasons=reasons,
                r15_same_view_different_witness=["VXL", "XVL"])


if __name__ == "__main__":
    print(json.dumps(dict(controls=len(run()), examples=counterexamples(), grid=grid()),
                     indent=2, sort_keys=True))
