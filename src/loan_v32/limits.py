"""Exact information limits for the registered finite panels. Never run on a real cohort."""

from collections import defaultdict
from dataclasses import dataclass
from functools import cache
from itertools import combinations, product
from typing import NamedTuple

from src.loan_v3 import d4
from src.loan_v31 import acquisition as legacy

from . import PROTOCOL, acquisition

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
        if solved not in (0, len(group)):
            raise ValueError("Stopping would depend on unopened evidence")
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
    if type(budget) is not int or not 0 <= budget <= len(ACTIONS) or not worlds:
        raise ValueError("Expected a nonempty finite panel and a valid opening budget")
    options = list(combinations(ACTIONS, budget))
    fixed = max(sum(w.proved(seq) for w in worlds) for seq in options)
    hindsight = sum(any(w.proved(seq) for seq in options) for w in worlds)
    online = online_bound(worlds, budget)
    if not fixed <= online.solved <= hindsight:
        raise ValueError("Inconsistent information bounds")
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
    results = {}
    for method, engine in (("checklist", None), ("v31", legacy), ("v32", acquisition)):
        solved = reads = 0
        decisions = {}
        for w in worlds:
            reader = Reader(w, budget)
            if engine is None:
                branching_checklist(reader.get, budget)
            else:
                result = engine.session(VIEW, reader, budget, alternatives=True)
                proof = result["proof"]
                resolved = result["stop"] == "resolved"
                if (
                    [h["request"] for h in result["history"]] != list(reader.history)
                    or result["cost"] != len(reader.history)
                    or resolved != w.proved(reader.history)
                ):
                    raise ValueError(f"Inconsistent certificate or ledger for {method}")
                if resolved:
                    score = w.x if w.owner == "x" else w.y
                    if proof["confirmed"] != w.owner or proof["status"] != (
                        "ZERO" if score == "0" else "POSITIVE"
                    ):
                        raise ValueError("Incorrect simulated confirmation")
            # Non-anticipation includes the decision to stop. Public replies only.
            history = ()
            for action, reply in [*reader.history.items(), ("stop", None)]:
                if decisions.setdefault(history, action) != action:
                    raise ValueError("Choice depends on hidden vault state")
                history += (
                    (action, None if reply is None else tuple(sorted(reply.items()))),
                )
            solved += w.proved(reader.history)
            reads += len(reader.history)
        results[method] = Outcome(solved, reads)
    return results


def panel_metrics(cases, budget):
    fixed, optimal, hindsight = limits(cases, budget)
    methods = compare(cases, budget)
    possible = sum(w.proved(ACTIONS) for w in cases)
    if any(p.key() > optimal.key() for p in methods.values()):
        raise ValueError("Apparent result exceeds the attainable bound")
    # These mutually exclusive losses telescope in aggregate, not per individual case.
    return {
        "n": len(cases),
        "budget": budget,
        "fixed_max_solved": fixed,
        "hindsight_max_solved": hindsight,
        "online_optimum": optimal._asdict(),
        "missing_from_all_sources": len(cases) - possible,
        "insufficient_budget_even_with_hindsight": possible - hindsight,
        "hidden_information_gap": hindsight - optimal.solved,
        "methods": {
            k: dict(
                v._asdict(),
                policy_gap=optimal.solved - v.solved,
                excess_reads_at_optimal_yield=v.reads - optimal.reads
                if v.solved == optimal.solved
                else None,
            )
            for k, v in methods.items()
        },
    }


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
        receipt_first.append(compare(cases, 3)["checklist"])
        for w in cases:
            reader = Reader(w, 3)
            if reader.get(first) is None:
                receipt = reader.get(R)
            else:
                reader.get(S if first == B else B)
                receipt = reader.history[S]
            reader.get("creation/" + receipt["offer_id"])
            typed.append(Outcome(int(w.proved(reader.history)), len(reader.history)))

    return {
        "n": 8,
        "budget": 3,
        "same_first_optimum": same_first._asdict(),
        "public_profile_optimum": by_source._asdict(),
        "profile_checklist": total(typed)._asdict(),
        "receipt_first": total(receipt_first)._asdict(),
    }


def report():
    if set(acquisition.menu(VIEW, alternatives=True)) != set(ACTIONS):
        raise ValueError("Unexpected simulation menu")
    return {
        "scope": "synthetic_only",
        "cost_per_attempt": 1,
        "uniform": [panel_metrics(panel(), b) for b in PROTOCOL["synthetic_budgets"]],
        "one_missing": [
            panel_metrics(special_cases((R, B, S)), b)
            for b in PROTOCOL["synthetic_budgets"]
        ],
        "public_source_profiles": source_groups(),
    }
