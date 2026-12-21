"""One source per application. Only local, dev-only counterfactuals, no provider."""

from collections import Counter
from dataclasses import dataclass

from v5.graph import ACCEPT, ACT, CREATE, CREATED, PENDING, key
from v55 import policy

SOURCES = ("application", "origin", "follow", "work")
RATES = (5, 10, 20, 30, 50)
SEEDS = (8501, 8502, 8503)
FAMILIES = ("event", "source")
BINARY = {policy.YES, policy.NO}
FOLDS = 5
SLOTS = 5
MAP = {
    "call_log": "work",
    "application": "application",
    "dispatch": "follow",
    "link_register": "follow",
    "credit_register": "origin",
}


def source(row):
    a = row[ACT]
    if a in (CREATE, CREATED):
        return "origin"
    return {"O": "follow", "A": "application", "W": "work"}[a.split("_")[0]]


def observe(rows):
    """No hidden positions, unmasked lengths, clean labels or mask metadata."""
    p = policy.assess(rows)
    acts = {e[ACT] for e in rows}
    parents = {e["EventID"] for e in rows if e[ACT] == CREATE}
    children = {
        e["OfferID"] for e in rows if source(e) == "follow" and e.get("OfferID")
    }
    votes = Counter(
        MAP[t["source"]]
        for v in p["pending"].values()
        for t in v["tasks"]
        if t["source"] in MAP
    )
    shape = (
        bool(children - parents),
        CREATE in acts,
        bool(children),
        ACCEPT in acts,
        PENDING in acts,
        "A_Create Application" in acts,
    )
    return p, shape, votes


def flags(p):
    return {k for k, v in p["pending"].items() if v["trace_flag"]}


def signatures(p):
    return {
        k: (v, tuple(sorted(map(tuple, p["details"][k]["citations"]))))
        for k, v in p["decisions"].items()
        if v in BINARY
    }


def compare(clean, before, after, ref):
    """Recovery requires the clean binary label AND the same event citations."""
    base, old, new = map(signatures, (clean, before, after))
    lost = {k for k, v in base.items() if old.get(k, (None,))[0] != v[0]}
    restored = {k for k in lost if new.get(k) == base[k]}
    regressed = {k for k, v in base.items() if old.get(k) == v and new.get(k) != v}
    truth = {k for k, v in ref.items() if v == policy.NO}
    assert flags(clean) == truth
    old_flags, new_flags = flags(before), flags(after)

    def errors(d):
        return {
            k for k, (label, _) in d.items() if ref[k] in BINARY and label != ref[k]
        }

    old_queue, new_queue = before["pending"], after["pending"]
    net = len(truth ^ old_flags) - len(truth ^ new_flags)
    wanted = clean["pending"].keys()
    added = new_queue.keys() - old_queue.keys()
    removed = old_queue.keys() - new_queue.keys()
    return Counter(
        false_flags_before=len(old_flags - truth),
        screen_net=net,
        joint=len(restored) - len(regressed) + net,
        pending_reduction=len(old_queue) - len(new_queue),
        pending_added=len(added),
        pending_removed=len(removed),
        pending_restored=len(added & wanted),
        pending_lost=len(removed & wanted),
        excess_added=len(added - wanted),
        excess_removed=len(removed - wanted),
        queue_fit=len(wanted ^ old_queue.keys()) - len(wanted ^ new_queue.keys()),
        lost=len(lost),
        recovered=len(restored),
        regressions=len(regressed),
        labels_back=sum(new.get(k, (None,))[0] == base[k][0] for k in lost),
        new_errors=len(errors(new) - errors(old)),
        errors_before=len(errors(old)),
        outside_reference=sum(ref[k] not in BINARY for k in new.keys() - old.keys()),
        flags_missing=len(truth - old_flags),
        flags_back=len((new_flags - old_flags) & truth),
        flags_lost=len((old_flags - new_flags) & truth),
        false_flags_added=len(new_flags - old_flags - truth),
        false_flags_removed=len(old_flags - new_flags - truth),
    )


@dataclass
class Trial:
    fold: int
    block: tuple
    tie: str
    shape: tuple
    votes: Counter
    outcomes: dict


def simulate(logs, refs):
    order = sorted(logs, key=lambda cid: key("review85-fold", cid))
    for i, cid in enumerate(order):
        rows = logs[cid]
        uid = key(cid)
        clean = policy.assess(rows)
        ref = refs[uid]
        assert all(
            ref[k] == label and proof for k, (label, proof) in signatures(clean).items()
        )
        src = [source(e) for e in rows]
        full = tuple(range(len(rows)))
        cache = {full: observe(rows)}
        assert cache[full][0] == clean

        def view(positions, *, cache=cache, rows=rows):
            if positions not in cache:
                cache[positions] = observe([rows[j] for j in positions])
            return cache[positions]

        for family in FAMILIES:
            for seed in SEEDS:
                scores = [
                    int(
                        key(
                            "review85-mask",
                            family,
                            seed,
                            uid,
                            j if family == "event" else src[j],
                        )[:12],
                        16,
                    )
                    / 2**48
                    for j in full
                ]
                for rate in RATES:
                    seen = tuple(j for j in full if scores[j] >= rate / 100)
                    before, shape, votes = view(seen)
                    outcomes = {}
                    union = set(seen)
                    for s in SOURCES:
                        positions = tuple(j for j in full if j in seen or src[j] == s)
                        union.update(positions)
                        after = view(positions)[0]
                        delta = compare(clean, before, after, ref)
                        count = len(positions) - len(seen)
                        delta.update(
                            queries=1,
                            empty_delta=int(not count),
                            added_events=count,
                            source_rows=src.count(s),
                        )
                        if not count:
                            assert not delta["recovered"] and before == after
                        outcomes[s] = delta
                    assert tuple(sorted(union)) == full
                    assert policy.assess([rows[j] for j in sorted(union)]) == clean
                    yield Trial(
                        i % FOLDS,
                        (family, seed, rate),
                        key("review85-tie", seed, uid),
                        shape,
                        votes,
                        outcomes,
                    )
