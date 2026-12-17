"""Explore retrieval limits on synthetic cases only, using the v3.1 document interface.

Run python -m qa.probe_loan_v32_design. No real inputs needed. Optional --dev
audits the v3.1 sample review projection, without reading official test data.
"""

import argparse
from collections import Counter, defaultdict
from dataclasses import dataclass
from functools import cache
from itertools import combinations, product
from typing import NamedTuple

from src.loan_v3 import common, d4
from src.loan_v31 import acquisition as acq

R, B, S, X, Y = (
    "acceptance_record",
    "transaction_bridge",
    "signed_offer",
    "creation/x",
    "creation/y",
)
ACTIONS = (R, B, S, X, Y)
T = "2016-01-01T00:00:00Z"
END = "2016-01-02T00:00:00Z"
VIEW = [d4.record(d4.CREATE, T, k) for k in ("x", "y")] + [
    d4.record(d4.ACCEPT, END, "a")
]


@dataclass(frozen=True)
class World:
    owner: str
    x: str
    y: str
    available: frozenset[str]

    def reply(self, action):
        if action not in self.available:
            return None
        if action == R:
            return {"event_id": "a", "time": END, "offer_id": self.owner}
        if action == B:
            return {"event_id": "a", "transaction_id": "tx"}
        if action == S:
            return {"transaction_id": "tx", "offer_id": self.owner}
        assert action in (X, Y)
        return {
            "event_id": action[-1],
            "time": T,
            "score": self.x if action == X else self.y,
        }

    def proved(self, asked):
        # Independent certificate for this fixture only. All present sources agree.
        seen = self.available.intersection(asked)
        return (R in seen or {B, S} <= seen) and "creation/" + self.owner in seen


def panel():
    return tuple(
        World(
            owner,
            x,
            y,
            frozenset(a for a, bit in zip(ACTIONS, bits, strict=True) if bit),
        )
        for owner, x, y, bits in product(
            "xy", ("0", "700"), ("0", "700"), product((0, 1), repeat=5)
        )
    )


class Outcome(NamedTuple):
    solved: int
    reads: int

    def key(self):
        return self.solved, -self.reads


def online_bound(worlds, budget, first=None):
    """Exact best decision tree for equally weighted cases, with no access to hidden replies."""

    @cache
    def best(group, asked):
        solved = sum(w.proved(asked) for w in group)
        # A certificate is always observable. Hidden truth cannot determine stopping.
        assert solved in (0, len(group))
        if solved or len(asked) == budget:
            return Outcome(solved, 0)
        choices = [Outcome(0, 0)]  # refer without wasting an additional read
        for action in ACTIONS:
            if not asked and first is not None and action != first:
                continue
            if action in asked:
                continue
            children = defaultdict(list)
            for w in group:
                reply = w.reply(action)
                observed = None if reply is None else tuple(sorted(reply.items()))
                children[observed].append(w)
            outcomes = [best(tuple(g), asked | {action}) for g in children.values()]
            choices.append(
                Outcome(
                    sum(p.solved for p in outcomes),
                    len(group) + sum(p.reads for p in outcomes),
                )
            )
        return max(choices, key=Outcome.key)

    return best(worlds, frozenset())


def limits(worlds, budget):
    """Bracket the optimal online completion count, with all calls costing one."""
    options = list(combinations(ACTIONS, budget))
    fixed = max(sum(w.proved(seq) for w in worlds) for seq in options)
    hindsight = sum(any(w.proved(seq) for seq in options) for w in worlds)
    online = online_bound(worlds, budget)
    assert fixed <= online.solved <= hindsight
    return fixed, online, hindsight


class Reader:
    """Charge per opening including absence. Record only public replies."""

    def __init__(self, world, budget):
        self._world = world
        self.budget = budget
        self.history = {}

    def get(self, action):
        assert (
            action in ACTIONS
            and action not in self.history
            and len(self.history) < self.budget
        )
        reply = self._world.reply(action)
        self.history[action] = reply
        return reply


def branching_checklist(read, budget):
    """A fixed rule with fallback. Reserve one read to prove the score."""
    if budget < 2:
        return
    receipt = read(R)
    if receipt is None:
        if budget < 4 or read(B) is None:
            return
        receipt = read(S)
        if receipt is None:
            return
    read("creation/" + receipt["offer_id"])


def compare(worlds, budget):
    # The checklist shares the certificate and menu, without access to the vault.
    checklist, adaptive = [0, 0], [0, 0]
    for w in worlds:
        reader = Reader(w, budget)
        branching_checklist(reader.get, budget)
        checklist[0] += w.proved(reader.history)
        checklist[1] += len(reader.history)

        reader = Reader(w, budget)
        result = acq.session(VIEW, reader, budget, alternatives=True)
        assert [h["request"] for h in result["history"]] == list(reader.history)
        assert result["cost"] == len(reader.history)
        proved = w.proved(reader.history)
        assert (result["stop"] == "resolved") == proved
        if proved:
            p = result["proof"]
            assert p["confirmed"] == w.owner
            score = w.x if w.owner == "x" else w.y
            assert p["status"] == ("ZERO" if score == "0" else "POSITIVE")
        adaptive[0] += proved
        adaptive[1] += len(reader.history)
    return Outcome(*checklist), Outcome(*adaptive)


def special_cases(missing):
    return tuple(
        World(owner, "700", "0", frozenset(ACTIONS) - {absent})
        for absent, owner in product(missing, "xy")
    )


def source_groups():
    """A public source profile affects availability, never the offer owner."""
    groups = {first: special_cases((R, first)) for first in (B, S)}

    def total(outcomes):
        outcomes = list(outcomes)
        return Outcome(sum(p.solved for p in outcomes), sum(p.reads for p in outcomes))

    same_first = max(
        (
            total(online_bound(g, 3, first) for g in groups.values())
            for first in ACTIONS
        ),
        key=Outcome.key,
    )
    by_source = total(online_bound(g, 3) for g in groups.values())
    typed, receipt_first = [], []
    for first, cases in groups.items():
        receipt_first.append(compare(cases, 3)[0])
        for w in cases:
            reader = Reader(w, 3)
            if reader.get(first) is None:
                receipt = reader.get(R)
            else:
                reader.get(S if first == B else B)
                receipt = reader.history[S]
            reader.get("creation/" + receipt["offer_id"])
            typed.append(Outcome(int(w.proved(reader.history)), len(reader.history)))
    assert total(typed) == by_source == (8, 24)
    assert same_first.solved == 6 and total(receipt_first) == (4, 12)
    print(
        "Source profiles, budget 3, n=8. Receipt first",
        total(receipt_first),
        "best common first",
        same_first,
        "profile checklist",
        total(typed),
    )


def hidden_conflict():
    """Two vaults coincide on every read but disagree about a cross-check."""
    results = []
    for owner in "xy":
        w = World("x", "700", "0", frozenset(ACTIONS))
        docs = {a: w.reply(a) for a in ACTIONS}
        docs[S]["offer_id"] = owner
        result = acq.session(VIEW, docs, 4, alternatives=True)
        results.append(result)
        assert [h["request"] for h in result["history"]] == [R, X]
    assert results[0] == results[1]
    print(
        "Matching vs contradictory unopened signed offer. Same local stop",
        results[0]["stop"],
        results[0]["proof"]["status"],
    )


def identity_pairs():
    """Hide just the two creation EventIDs. No position-based rule can distinguish twins."""
    from src.loan_v31 import benchmark

    # Fixed ranking fixture. Tests proof invariance, not any neural model's accuracy.
    ranks = {"create": {d4.CREATE: 1.0}, "support": {d4.RETURN: 1.0}}
    n = opposite = 0
    correct = Counter()
    for left, right, returned, accepted in product(
        ("0", "700"), ("0", "700"), "xy", "xy"
    ):
        masked = []
        for order in ("xy", "yx"):
            events = [
                d4.record(d4.CREATE, T, order[0], score=left),
                d4.record(d4.CREATE, "2016-01-01T00:01:00Z", order[1], score=right),
            ]
            for activity, owners in (
                ("O_Created", "xy"),
                ("O_Sent (mail and online)", "xy"),
                (d4.RETURN, "xy" if returned == "x" else "yx"),
                (d4.ACCEPT, accepted),
            ):
                for owner in owners:
                    i = len(events)
                    events.append(
                        d4.record(
                            activity, f"2016-01-01T00:{i:02d}:00Z", f"e{i}", owner
                        )
                    )
            masked.append(
                common.encode(
                    [
                        dict(e, event_id=None) if e["activity"] == d4.CREATE else e
                        for e in events
                    ]
                )
            )
            target = order.index(accepted)
            expected = "ZERO" if (left, right)[target] == "0" else "POSITIVE"
            refs = {f"row:{target}", f"row:{len(events) - 1}"}
            methods = benchmark.predict_one(events, ranks)
            for key in ("B5", "B6", "sql_guard"):
                p = methods[key]
                correct[key] += (
                    p["confirmed"] == accepted
                    and p["status"] == expected
                    and (key == "sql_guard" or set(p["witnesses"]) == refs)
                )
            n += 1
        assert masked[0] == masked[1]
        opposite += left != right
    assert n == 32 and opposite == 8
    print(
        "EventID swaps. Cases, opposite-sign pairs, correct (SQL without witnesses)",
        n,
        opposite,
        dict(correct),
    )


def at_decision(events, cutoff):
    """Small event-only projection for the dated, single-trigger dev sample.

    Use raw OfferID. Do not copy row IDs, aliases, summaries or prior assistance.
    A real packet still needs source versions and an independent visibility policy.
    """
    from src.loan_v3.reasoning import timestamp

    result = []
    for e in events:
        if e["time"] and timestamp(e["time"]) <= cutoff:
            result.append(
                d4.record(
                    e["activity"],
                    e["time"],
                    e["event_id"],
                    e["raw_offer_id"],
                    e["score"],
                    e["lifecycle"],
                )
            )
    return result


def audit_dev():
    from src.loan_v3 import human
    from src.loan_v3.reasoning import timestamp
    from src.loan_v31 import evidence, release

    cases, excluded = human._source(
        common.lines(release.BASE / "sample/review/queue.jsonl")
    )
    activity = Counter()
    tails = cancelled = identified = stable = unchanged = 0
    for raw, case in cases:
        (anchor,) = raw["triggers"]
        events = raw["events"]
        cutoff = timestamp(events[anchor]["time"])
        after = [e for e in events if e["time"] and timestamp(e["time"]) > cutoff]
        changed = [
            dict(e, activity="tail_change", raw_offer_id="unseen", score="900")
            if e["time"] and timestamp(e["time"]) > cutoff
            else e
            for e in events
        ]
        view = at_decision(events, cutoff)
        stable += common.encode(view) == common.encode(at_decision(changed, cutoff))
        (current,) = evidence.assess(view)
        (reference,) = case["assistance"]
        unchanged += current["status"] == reference["status"]
        tails += bool(after)
        activity.update(e["activity"] for e in after)
        prior = {
            e["event_id"]
            for e in events
            if e["activity"] == d4.CREATE
            and e["time"]
            and timestamp(e["time"]) < cutoff
            and e["event_id"]
        }
        removed = {
            e["raw_offer_id"]
            for e in after
            if e["activity"] == "O_Cancelled" and e["raw_offer_id"]
        }
        if removed:
            cancelled += 1
            identified += len(prior) > 1 and prior - removed == {
                events[anchor]["raw_offer_id"]
            }
    print(
        "Dev review input. Eligible, excluded, after-cutoff cases, later cancellations, unique match",
        len(cases),
        excluded,
        tails,
        cancelled,
        identified,
        dict(activity),
    )
    print(
        "Event-only projection. Identical after tail mutation, same technical status",
        stable,
        unchanged,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dev", action="store_true")
    args = parser.parse_args()
    assert set(acq.menu(VIEW, alternatives=True)) == set(ACTIONS)
    worlds = panel()
    assert len(set(worlds)) == 256
    print(
        "Synthetic panels. Cells show solved / total reads. Bounds apply to each panel only."
    )
    print("panel n budget fixed_max checklist v31_adaptive online_best hindsight_max")
    for name, cases in [
        ("uniform", worlds),
        ("one_missing", special_cases((R, B, S))),
    ]:
        for budget in (2, 3, 4):
            fixed, online, hindsight = limits(cases, budget)
            checklist, adaptive = compare(cases, budget)
            assert max(checklist.key(), adaptive.key()) <= online.key()
            cells = [f"{p.solved}/{p.reads}" for p in (checklist, adaptive, online)]
            print(name, len(cases), budget, fixed, *cells, hindsight)
    source_groups()
    hidden_conflict()
    identity_pairs()
    if args.dev:
        audit_dev()


if __name__ == "__main__":
    main()
