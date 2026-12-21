"""Keep a conditional claim only if even arbitrary offer reassignment cannot overturn it."""

import json
from collections import Counter, defaultdict
from pathlib import Path

from v5.graph import ONLINE, SENT, key
from v5.symbolic import close_in_time
from v55 import engine
from v80.core import Case
from v83 import benchmark, release
from v85 import baseline, controls

from .probe import BINARY, LOCAL, conditional


def impossible(g, code, *, either=False):
    """Relax ownership, but a physical dispatch can serve only one distinct offer.

    With fixed window lengths, lower and upper bounds are both non-decreasing.
    Greedily assigning the earliest available witness preserves any feasible matching.
    A false return is inconclusive. Completeness of sends is a separate prerequisite.
    """
    rule = g.rules[code]
    reverse = rule.template.endswith("Precedence")
    triggers = sorted(g.members(rule.b if reverse else rule.a), key=lambda e: e.time)
    if (
        not triggers
        or not all(t.owner for t in triggers)
        or len({t.owner for t in triggers}) != len(triggers)
    ):
        return False
    sends = sorted(
        (s for s in g.events if s.act == SENT or (either and s.act == ONLINE)),
        key=lambda e: e.time,
    )
    for t in triggers:
        for i, s in enumerate(sends):
            if close_in_time(s, t, rule) if reverse else close_in_time(t, s, rule):
                sends.pop(i)
                break
        else:
            return True
    return False


def candidates(rows):
    if not rows:
        return {}, {}, set()
    c = Case(rows)
    proposed = conditional(c)
    survive = {
        k: v for k, v in proposed.items() if k not in LOCAL or impossible(c.graph, k)
    }
    # Sensitivity of the filter only. No rescoring under a new legal/channel target.
    both = {
        k
        for k in conditional(c, either=True)
        if k in survive and (k not in LOCAL or impossible(c.graph, k, either=True))
    }
    return proposed, survive, both


def run():
    logs, data = baseline.inputs()
    cache = {}
    groups = {}
    for name, chosen, _, docs in engine.scenarios(logs, "dev"):
        if docs:
            continue
        assert name not in groups
        groups[name] = []
        for cid, (uid, rows) in chosen.items():
            if uid not in cache:
                cache[uid] = candidates(rows)
            groups[name].append((cid, uid))
    assert len(groups) == 226
    ref = controls.references(
        release._paths("dev")[1], data["stress"]["audit"]["ledger"]
    )
    assert set(ref) == set(map(key, logs))
    results = defaultdict(Counter)
    errors = defaultdict(set)
    for name, group in groups.items():
        family = name.split("/")[0]
        main = "common" if family in benchmark.COMMON else "extended"
        for cid, uid in group:
            proposed, kept, both = cache[uid]
            for k, (label, _) in proposed.items():
                truth = ref[cid][k]
                for scope in [family] if family == "clean" else [family, main]:
                    s = results[scope]
                    if truth not in BINARY:
                        s["ungraded"] += 1
                        continue
                    if label != truth:
                        errors[scope].add(cid)
                    s.update(before=1, errors_before=int(label != truth))
                    if k not in kept:
                        continue
                    s.update(
                        kept=1,
                        errors=int(label != truth),
                        either=int(k in both),
                        either_errors=int(k in both and label != truth),
                    )
                    s[k] += 1
    for name, s in results.items():
        s["original_error_cases"] = len(errors[name])
    report = {"dev_only": True, "views": len(cache), "metrics": dict(results)}
    Path(__file__).with_name("robust.json").write_text(
        json.dumps(report, sort_keys=True, indent=2) + "\n", encoding="utf8"
    )
    for name in ("clean", "common", "extended", "F18"):
        print(name, results[name])


if __name__ == "__main__":
    run()
