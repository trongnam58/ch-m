"""Run from the repository root with python -m research.bpic85_review.study."""

import json
from collections import Counter, defaultdict
from pathlib import Path

from v5.graph import key
from v83 import release
from v85 import baseline, controls

from .replay import FAMILIES, FOLDS, RATES, SEEDS, SLOTS, SOURCES, simulate


def fit(trials, held_fold, target="recovered"):
    # Only event masking is used to fit. The entire source-drop family is unseen.
    count, gained = Counter(), Counter()
    for t in trials:
        if t.fold == held_fold or t.block[0] != "event":
            continue
        for s in SOURCES:
            for x in ((), t.shape, t.shape[1:]):
                count[s, x] += 1
                gained[s, x] += t.outcomes[s][target]
    prior = {s: gained[s, ()] / count[s, ()] for s in SOURCES}

    def expected(s, x):
        return (gained[s, x] + 10 * prior[s]) / (count[s, x] + 10)

    return expected


def predict(shape, votes, tie, models):
    """Scoring deliberately has no access to the before/after result table."""
    model, screen, joint, queue = models
    orphan, created, child, accepted, pending, started = shape
    gaps = {
        "application": int(not started),
        "origin": 3 * int(orphan),
        "follow": 2 * int((created and not child) or (pending and not accepted)),
        "work": 0,
    }
    return {
        "random": {s: key("random", tie, s) for s in SOURCES},
        "requests": {s: votes[s] for s in SOURCES},
        "gaps": gaps,
        "source_mean": {s: model(s, ()) for s in SOURCES},
        "activities": {s: model(s, shape[1:]) for s in SOURCES},
        "with_link": {s: model(s, shape) for s in SOURCES},
        "screen": {s: screen(s, shape) for s in SOURCES},
        "joint": {s: joint(s, shape) for s in SOURCES},
        "queue": {s: queue(s, shape) for s in SOURCES},
    }


def evaluate(trials):
    out = defaultdict(lambda: defaultdict(Counter))
    models = [
        tuple(
            fit(trials, f, target)
            for target in ("recovered", "screen_net", "joint", "queue_fit")
        )
        for f in range(FOLDS)
    ]
    blocks = defaultdict(list)
    for t in trials:
        blocks[t.fold, t.block].append(t)
    assert len(blocks) == FOLDS * len(FAMILIES) * len(SEEDS) * len(RATES)
    for (fold, (family, seed, rate)), group in blocks.items():
        assert len(group) == 25
        pool = defaultdict(list)
        totals = Counter()
        for i, t in enumerate(group):
            scores = predict(t.shape, t.votes, t.tie, models[fold])
            scores["oracle"] = {s: d["recovered"] for s, d in t.outcomes.items()}
            for name, values in scores.items():
                s = max(SOURCES, key=lambda x: (values[x], key(t.tie, x)))
                pool[name].append((values[s], t.tie, i, s))
            totals.update(
                {
                    x: t.outcomes[SOURCES[0]][x]
                    for x in (
                        "lost",
                        "flags_missing",
                        "false_flags_before",
                        "errors_before",
                    )
                }
            )
        for name, ranked in pool.items():
            actual = Counter()
            for _, _, i, s in sorted(ranked, reverse=True)[:SLOTS]:
                actual.update(group[i].outcomes[s])
                actual["query_" + s] += 1
            for x in totals:
                del actual[x]
            assert actual["queries"] == SLOTS
            assert actual["queue_fit"] == (
                actual["pending_restored"]
                - actual["pending_lost"]
                + actual["excess_removed"]
                - actual["excess_added"]
            )
            assert actual["screen_net"] == (
                actual["flags_back"]
                - actual["flags_lost"]
                + actual["false_flags_removed"]
                - actual["false_flags_added"]
            )
            for scope in ("all", f"rate_{rate}", f"seed_{seed}"):
                out[family, scope][name].update(actual)
        for scope in ("all", f"rate_{rate}", f"seed_{seed}"):
            out[family, scope]["population"].update(totals)
    for table in out.values():
        assert table["population"]["lost"] >= table["oracle"]["recovered"]
        assert (
            max(c["recovered"] for c in table.values()) == table["oracle"]["recovered"]
        )
    return {f: {s: v for (m, s), v in out.items() if m == f} for f in FAMILIES}


def main():
    logs, data = baseline.inputs()
    ref = controls.references(
        release._paths("dev")[1], data["stress"]["audit"]["ledger"]
    )
    assert set(ref) == set(map(key, logs))
    trials = list(simulate(logs, ref))
    output = {
        "dev_cases": len(logs),
        "case_views": len(trials),
        "seeds": SEEDS,
        "rates": RATES,
        "folds": FOLDS,
        "queries_per_fold": SLOTS,
        "replay": evaluate(trials),
    }
    path = Path(__file__).with_name("replay.json")
    path.write_text(
        json.dumps(output, sort_keys=True, indent=2) + "\n", encoding="utf-8"
    )
    for family in FAMILIES:
        for name, stats in output["replay"][family]["all"].items():
            print(
                family,
                name,
                {
                    k: stats[k]
                    for k in (
                        "lost",
                        "recovered",
                        "screen_net",
                        "pending_reduction",
                        "new_errors",
                    )
                },
            )


if __name__ == "__main__":
    main()
