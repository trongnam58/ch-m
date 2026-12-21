"""Post-hoc development diagnostic. Evaluate proof publication, not legal accuracy."""

import json
from collections import Counter
from dataclasses import replace
from itertools import product
from math import prod

from v5.graph import key
from v52.release import load
from v60.policy import Grant
from v80.core import STABLE, Case
from v80.explain import project


def disclosed(case, grant, packet):
    """Map public aliases back to their event IDs on the trusted side only."""
    if packet["kind"] != "exact":
        return None
    index = {f"E{i}": e.eid for i, e in enumerate(case.allowed(grant), 1)}
    return frozenset(index[row["ref"]] for path in packet["evidence"] for row in path)


def compare():
    cases, _ = load("dev", False)
    rates = (25, 50, 75)
    stats = {
        rate: Counter(binary=0, fixed=0, reselected=0, nonminimal=0) for rate in rates
    }
    gains = {rate: Counter() for rate in rates}
    multiple = Counter()
    controls = Counter(
        eligible_pairs=0, trials=0, recovered_trials=0, recovered_pairs=0
    )
    distinct = set()
    distinct_recovered = set()
    lost = Counter()
    for cid, rows in sorted(cases.items()):
        case = Case(rows)
        ids = frozenset(e.eid for e in case.graph.events if e.eid)
        grant = Grant(cid, "auditor", "audit", True, False, False, ids)
        buckets = {i: int(key("v80-scope", cid, i), 16) % 4 for i in ids}
        masks = {
            25: frozenset(i for i in ids if buckets[i] == 0),
            50: frozenset(i for i in ids if buckets[i] % 2 == 0),
            75: frozenset(i for i in ids if buckets[i] != 3),
        }
        for code, state in case.record["decisions"].items():
            if state not in STABLE:
                continue
            groups = case.paths(code)
            if any(len(g) > 1 for g in groups):
                multiple[code] += 1
            full = disclosed(case, grant, project(case, code, grant))
            # Diagnostic only. Hide a single member of the preselected proof,
            # one at a time. These targeted denials do not estimate prevalence.
            if full and any(len(g) > 1 for g in groups):
                distinct.add(cid)
                controls["eligible_pairs"] += 1
                recovered = False
                for event in sorted(full):
                    restricted = replace(grant, events=ids - {event})
                    answer = project(case, code, restricted)
                    fresh = disclosed(case, restricted, answer)
                    controls["trials"] += 1
                    if fresh is not None:
                        if (
                            event in fresh
                            or answer["status"] != state
                            or not all(
                                any(p and set(p) <= fresh for p in g) for g in groups
                            )
                        ):
                            raise ValueError("Bad alternative proof")
                        recovered = True
                        controls["recovered_trials"] += 1
                if recovered:
                    distinct_recovered.add(cid)
                    controls["recovered_pairs"] += 1
            for rate, mask in masks.items():
                limited = replace(grant, events=mask)
                fixed = full is not None and full <= mask
                picked = disclosed(case, limited, project(case, code, limited))
                allowed = {
                    e.eid for e in case.allowed(limited) if not case.graph.issue(e)
                }
                choices = [[p for p in g if p and set(p) <= allowed] for g in groups]
                possible = bool(choices) and all(choices)
                if (picked is not None) != possible or (
                    picked is not None and not picked <= allowed
                ):
                    raise ValueError("Projector differs from allowed candidate paths")
                tally = stats[rate]
                tally["binary"] += 1
                tally["fixed"] += int(fixed)
                tally["reselected"] += int(possible)
                if fixed and not possible:
                    raise ValueError("Lost previously available explanation")
                if possible and not fixed:
                    gains[rate][code] += 1
                if not possible:
                    continue
                if prod(map(len, choices)) > 100000:
                    raise ValueError("Exhaustive comparison exceeded its budget")
                best = min(len(set().union(*paths)) for paths in product(*choices))
                tally["nonminimal"] += int(len(picked) != best)
                if len(picked) != best:
                    lost[(rate, code)] += 1
    return {
        "dev_cases": len(cases),
        "binary_pairs_with_multiple_paths_in_some_group": multiple,
        "single_event_denial_control": dict(
            controls, cases=len(distinct), cases_recovered=len(distinct_recovered)
        ),
        "by_visibility_pct": stats,
        "extra_complete_by_rule": gains,
        "size_mismatch_by_rule": {f"{r}-{c}": n for (r, c), n in sorted(lost.items())},
    }


if __name__ == "__main__":
    print(json.dumps(compare(), sort_keys=True, indent=2))
