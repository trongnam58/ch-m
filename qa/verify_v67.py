"""Post-scoring audit only. Check published v6.6/v6.7 tables and enumerate mappings
a second way for both splits. No saved prediction reaches a scoring function.
"""
import csv
from collections import Counter

from v5.graph import ACT, catalog
from v66.audit import restrict
from v66.bounds import Projection, YES, NO, MAYBE, POS, NEG, GAP, guard
from v66.run import read, require
from v67 import ROOT, SOURCE
from v67.test_v67 import brute_force


def csv_rows(name):
    path = ROOT / "research/iciit2027" / name
    return list(csv.DictReader(path.read_text(encoding="utf8").splitlines()))


def check_mapping(trace, rule, pairs):
    """Direct obligation oracle for the rules in the 29 eligible disagreements."""
    owner = dict(pairs)
    forward = rule.template == "Response"
    require(forward or rule.template in ("Precedence", "Chain Precedence"),
            "Unexpected relation")
    src = trace.by[rule.a]
    dst = trace.by[rule.b]
    if rule.b == "A_Pending":
        pending = []
        for d in dst:
            if all(trace.before(s, d) == NO or guard(trace.rows[s], rule.guard) == NO
                   for s in src):
                return NEG
            eligible = [i for i in trace.by["O_Accepted"] if trace.before(i, d) != NO]
            values = {min(trace.before(owner[i], i), guard(trace.rows[owner[i]], rule.guard))
                      if trace.before(i, d) == YES else MAYBE for i in eligible}
            pending.append(next(iter(values)) if len(values) == 1 else MAYBE)
        return {YES: POS, NO: NEG}.get(min(pending, default=YES), GAP)
    values = []
    for anchor in src if forward else dst:
        candidates = []
        for other in dst if forward else src:
            s, d = (anchor, other) if forward else (other, anchor)
            if owner[s] == owner[d]:
                candidates.append(min(guard(trace.rows[s], rule.guard),
                                      trace.before(s, d, rule.days,
                                                   rule.template == "Chain Precedence")))
        values.append(max(candidates, default=NO))
    return {YES: POS, NO: NEG}.get(min(values, default=YES), GAP)


def main():
    seen = restrict()
    items = read()
    old, new = csv_rows("v66/items.csv"), csv_rows("v67/items.csv")
    gaps = [r for r in new if r["gap"] == "1"]
    require(gaps == csv_rows("v67/gaps.csv"), "Wrong subset")
    totals = Counter()
    for index, (a, b, q) in enumerate(zip(old, new, items, strict=True), 1):
        require(a["row"] == b["row"] == str(index) and
                a["rule"] == b["rule"] == q["rule_id"] and
                a["split"] == b["split"] == q["dataset_split"] and
                a["gold"] == b["gold"] == q["ground_truth_label"], "Join mismatch")
        require((a["v66"], a["robust"]) == (b["v66_trace"], b["v66_robust"]),
                "v6.6 mismatch")
        gap = a["v66"] != a["robust"]
        require(gap == (b["gap"] == "1"), "Different gap definition")
        label = a["robust"]
        if gap:
            trace, rule = Projection(q["events"]), catalog()[q["rule_id"]]
            counts = Counter(r[ACT] for r in trace.rows)
            n = counts["O_Create Offer"]
            terminal = sum(counts[k] for k in ("O_Accepted", "O_Cancelled", "O_Refused"))
            if rule.a.startswith("W_"):
                require(b["reason"] == "completion_unobserved", "Unexpected completion")
            elif not n or n != counts["O_Created"] or n != terminal:
                require(b["reason"] == "unbalanced_inventory", "Inventory mismatch")
            else:
                totals["cases"] += 1
                votes = []
                for arm in ("once", "repeat"):
                    results = Counter(check_mapping(trace, rule, pairs) for pairs in
                                      brute_force(trace, rule, arm == "repeat"))
                    counts_csv = [int(b[arm + "_" + key]) for key in ("yes", "no", "unknown")]
                    require([results[x] for x in (POS, NEG, GAP)] == counts_csv,
                            "World counts or outcomes differ")
                    totals[arm] += results.total()
                    votes.append(set(results) == {a["v66"]})
                if all(votes):
                    label = a["v66"]
        require(label == b["v67"] and int(b["changed"]) == int(label != a["robust"]),
                "Unexpected promotion")
        totals["correct"] += label == q["ground_truth_label"]
    require(seen == {SOURCE}, "Unexpected dataset")
    print("Baseline replay matches", len(old), "rows. Gap audit:", len(gaps), dict(totals))


if __name__ == "__main__":
    main()
