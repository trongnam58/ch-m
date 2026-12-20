"""One synthetic, fixed assignment per real case. No score, prediction or label selects access."""
from collections import Counter
from dataclasses import replace
import numpy as np

from v5.graph import CREATE, LINKABLE, key, CASE
from v52.controls import YES
from v55.policy import assess
from .policy import Grant, Review
from . import RULES


def assignment(g, seed="v60-scope-1"):
    def included(e):
        if e.act == CREATE or e.act in LINKABLE:
            item = ("offer", e.owner)
        elif e.act == "W_Call after offers":
            item = ("call", e.eid)
        else:
            return True
        return int(key(seed, g.case, *item)[:8], 16) < 2**31
    allowed = frozenset(e.eid for e in g.events if e.eid and included(e))
    return Grant(g.case, "auditor", "audit", True, False, False, allowed)


def decoded(payload, events):
    aliases = {f"E{i}": e for i, e in enumerate(events, 1)}
    paths = []
    for path in payload.get("evidence", ()):
        ids = []
        for item in path:
            e = aliases[item["ref"]]
            if item != {"ref": item["ref"], "activity": e.act}:
                raise ValueError("Forged or extra attribute")
            ids.append(e.uid)
        paths.append(tuple(ids))
    return paths


def evaluate(rows):
    review = Review(rows)
    g, original = review.graph, review.record
    grant = assignment(g)
    allowed = review.allowed(grant)
    visible_ids = {e.uid for e in allowed}
    partial = [r for r in rows if r.get("EventID") in grant.events]
    replay = assess(partial, queue=False) if len(partial) != len(rows) else original
    stats = Counter()
    if any(review.release("R15", bad) != {"kind": "withheld"} for bad in (
            replace(grant, case=""), replace(grant, acted=True),
            replace(grant, revoked=True), replace(grant, purpose="other"),
            replace(grant, assigned=False))):
        raise ValueError("Access denial failed")
    stats["denied"] = 5
    for code in RULES:
        def count(name, value=True):
            if value:
                stats[code + "/" + name] += int(value)
        state = original["decisions"][code]
        projected = replay["decisions"][code]
        p2 = review.release(code, grant)
        p1 = review.release(code, replace(grant, role="reviewer", purpose="reconcile"))
        p0 = review.release(code, replace(grant, role="operator", purpose="status"))
        if any(x["status"] != state or x["legal_verdict"] is not None for x in (p0,p1,p2)):
            raise ValueError("Disclosure changed technical state")
        if p0["kind"] != "status":
            raise ValueError("Status-only scope broken")
        for level, payload in (("P0", p0), ("P1", p1), ("P2", p2)):
            count(f"{level}/{state}/{payload['kind']}")
        count("replay_changed", state != projected)
        count("replay_false_yes", state != YES and projected == YES)
        count("replay_lost_yes", state == YES and projected != YES)
        if state != YES:
            continue
        count("yes")
        paths = original["details"][code]["citations"]
        published = bool(paths) and all(p and set(p) <= visible_ids for p in paths)
        count("single_visible", published)
        count("single_out_of_scope", not published)
        groups = review.eligible(code, allowed)
        good = [{path for path, ok in group if ok} for group in groups]
        available = bool(good) and all(good)
        given = decoded(p2, allowed)
        if bool(given) != available or (given and (len(given) != len(good)
                or any(path not in choices for path, choices in zip(given, good)))):
            raise ValueError("Invalid P2 support")
        if p1["kind"] in ("exact", "either"):
            alt = decoded(p1, allowed)
            if len(good) != 1 or not set(alt) & good[0]:
                raise ValueError("Invalid P1 statement")
        count("v60_exact", bool(given))
        count("gained", bool(given) and not published)
        count("lost", published and not given)
        count("alternatives", any(len(group) > 1 for group in good))
        if projected == YES:
            count("replay_match_yes")
            # Assess support on the unfiltered graph. Multiple anchors are conjunctive.
            rp = replay["details"][code]["citations"]
            intact = len(rp) == len(good) and all(
                tuple(p) in options for p, options in zip(rp, good))
            count("replay_wrong_support", not intact)
    return original["decisions"], dict(stats)


def paired(values, seed):
    # Cluster by whole application and compress identical (delta, denominator) pairs.
    strata = Counter(values)
    keys = np.asarray(list(strata), dtype=int)
    freq = np.asarray(list(strata.values()), dtype=int)
    delta, denom = freq @ keys
    if not denom:
        return None
    draws = np.random.default_rng(seed).multinomial(sum(freq), freq / sum(freq), size=2000)
    diff, n = (draws @ keys).T
    return {"delta_pp": 100 * int(delta) / int(denom),
            "ci95_pp": np.quantile(100*diff[n>0]/n[n>0], [.025,.975]).tolist(),
            "valid_draws": int((n>0).sum())}


def finish(results):
    totals = Counter()
    for values in results:
        totals.update(values)
    intervals = {}
    for i, name in enumerate((*RULES, "all")):
        codes = RULES if name == "all" else (name,)
        intervals[name] = paired([
            (sum(v.get(k+"/gained",0)-v.get(k+"/lost",0) for k in codes),
             sum(v.get(k+"/yes",0) for k in codes)) for v in results], 6000+i)
    return dict(metrics=totals, paired=intervals, decision_differences=0,
                assignment="v60-scope-1", target=list(RULES))
