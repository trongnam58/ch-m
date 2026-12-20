"""Post-score only. Verify all pairs and recompute existence of disjoint paths
by an independent Cartesian expansion on the 35 original open-inventory gaps.
"""
from collections import Counter
import csv
from itertools import product

from v5.graph import (ACT, CREATE, CREATED, ACCEPT, SENT, CANCEL, ONLINE, PENDING,
                      TERMINAL, catalog)
from v66.audit import restrict
from v66.bounds import Projection, guard, YES, NO, POS, NEG, GAP
from v66.run import read, require
from v68 import ROOT, SOURCE


def table(name):
    with (ROOT / "research/iciit2027" / name).open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def independent(t, r):
    by = t.by
    def ordered(*path):
        return all(t.before(i, j) == YES for i, j in zip(path, path[1:]))

    def pair(i, j):
        return (guard(t.rows[i], r.guard) == YES and
                t.before(i, j, r.days, r.template == "Chain Precedence") == YES)

    if r.b == PENDING:
        for p in by[PENDING]:
            possible = [c for c in by[CREATE] if t.before(c, p) != NO]
            if not possible and any(ordered(p, c, d) for c in by[CREATE] for d in by[CREATED]):
                return NEG
            if (possible and all(guard(t.rows[c], r.guard) == NO for c in possible)
                    and any(ordered(c, x, p) for c in possible for x in by[CANCEL])):
                return NEG
        candidates = [(c, a, p) for c, a, p in product(by[CREATE], by[ACCEPT], by[PENDING])
                      if ordered(c, a, p) and pair(c, p)]
    elif r.a.startswith("W_"):
        candidates = [(a, b, v, p) for a, b, v, p in
                      product(by[r.a], by[r.a], by["W_Validate application"], by[r.b])
                      if ordered(a, b, v, p) and pair(b, p)]
    elif r.b == ACCEPT:
        candidates = [(s, ret, a) for s, ret, a in product(by[SENT], by["O_Returned"], by[ACCEPT])
                      if ordered(s, ret, a) and pair(s, a)]
    elif r.b == CANCEL:
        candidates = [(d, s, x) for d, s, x in product(by[CREATED], by[SENT], by[CANCEL])
                      if ordered(d, s, x) and pair(s, x)]
    else:
        candidates = []
        for c, d, s in product(by[CREATE], by[CREATED], by[SENT] + by[ONLINE]):
            if not ordered(c, d, s):
                continue
            path = (c, d, s)
            if any(t.rows[i][ACT] == r.a and t.rows[j][ACT] == r.b and pair(i, j)
                   for i in path for j in path):
                candidates.append(path)

    anchors = by[r.a if r.template == "Response" else r.b]
    if not anchors:
        return GAP
    choices = [[path for path in candidates if i in path] for i in anchors]
    if r.b in TERMINAL and r.a == SENT:
        for i, row in enumerate(t.rows):
            if row[ACT] in TERMINAL and row[ACT] != r.b:
                available = [(j, i) for j in by[SENT] + by[ONLINE] if t.before(j, i) != NO]
                if available:
                    choices.append(available)
    for paths in product(*choices):
        used = [i for path in paths for i in path]
        if len(set(used)) == len(used):
            return POS
    return GAP


def main():
    seen = restrict()
    items = read()
    old = table("v67/items.csv")
    rows = table("v68/items.csv")
    residuals = [r for r in rows if int(r["residual"])]
    require(residuals == table("v68/remaining.csv"), "Residual export differs")
    totals = Counter()
    for i, (q, a, b) in enumerate(zip(items, old, rows, strict=True), 1):
        require(str(i) == a["row"] == b["row"] and q["rule_id"] == a["rule"] == b["rule"]
                and q["ground_truth_label"] == a["gold"] == b["gold"]
                and q["dataset_split"] == a["split"] == b["split"], "Bad join")
        require((a["v67"], a["v66_robust"], a["v66_trace"], a["gap"]) ==
                (b["v67"], b["v67_open"], b["trace_only"], b["gap"]), "Baseline changed")
        require(int(b["residual"]) == (a["gap"] == "1" and a["v67"] == GAP),
                "Wrong residual definition")
        t = Projection(q["events"])
        r = catalog().get(q["rule_id"])
        expected = a["v66_robust"]
        if int(a["gap"]):
            totals["verified_gaps"] += 1
            outcome = independent(t, r)
            expected = outcome if outcome == a["v66_trace"] else GAP
            require(b["certificate"] == "UNRESOLVED", "Overstated confidence")
        require(b["v68"] == expected, "Path result mismatch")
        cert = "UNRESOLVED"
        if r and r.template == "Existence" and r.a != CREATE:
            if any(guard(t.rows[j], r.guard) == YES for j in t.by[r.a]):
                cert = POS
        if r and r.template.startswith("Not ") and any(
                r.template == "Not Co-Existence" or t.before(j, k, r.days) == YES
                for j in t.by[r.a] for k in t.by[r.b]):
            cert = NEG
        require(cert == b["certificate"], "Wrong certificate")
        totals["certified"] += cert != "UNRESOLVED"
        totals["correct"] += expected == b["gold"]
        totals["residual_hits"] += int(b["residual"]) and expected == b["gold"]
        totals["prior_gains_kept"] += a["v67"] != a["v66_robust"] and expected == a["v67"]
    require(seen == {SOURCE}, "Dataset mismatch")
    print("Matched", len(rows), "v6.7 rows. Prior residuals", len(residuals), dict(totals))


if __name__ == "__main__":
    main()
