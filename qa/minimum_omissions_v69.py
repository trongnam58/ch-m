"""Post-score sensitivity under unrestricted omissions in the case language.

Count the fewest additional roles that could reverse the current Boolean
case predicate. Do not generate traces or read labels. Independent of inference.
This is not an estimate of how many events were actually lost.
"""
from collections import Counter
import csv

from v5.graph import CREATE, catalog
from v66.audit import restrict
from v66.bounds import YES, NO, MAYBE, POS, NEG, Projection, guard
from v66.run import read, require, as_csv
from v69 import SOURCE, DEST

DAY = 86_400_000_000_000


def intervals_needed(points, days, reverse):
    # Each uncovered anchor admits a new witness in a closed ns interval.
    # Greedy right endpoints hit all intervals with the minimum number of
    # points: each selected end belongs to a new disjoint interval.
    if not points:
        return 0
    if days is None:
        return 1
    require(days > 0, "Empty time window")
    windows = [(x - DAY * days, x - 1) if reverse else (x + 1, x + DAY * days)
               for x in points]
    count, last = 0, None
    for start, finish in sorted(windows, key=lambda w: w[1]):
        if last is None or start > last:
            count += 1
            last = finish
    return count


def bound(t, r):
    left, right = t.by[r.a], t.by[r.b]
    require(None not in t.times and r.a != r.b, "Unsupported timestamp or template")
    if r.template == "Existence":
        states = [guard(t.rows[i], r.guard) for i in left]
        require(left and MAYBE not in states, "Ambiguous attribute")
        if r.a == CREATE and r.guard[0] == "MonthlyCost":
            return (NEG, None) if NO in states else (POS, 1)
        return (POS, None) if YES in states else (NEG, 1)
    if r.template.startswith("Not "):
        require(not r.guard and not r.days, "Unsupported prohibition")
        pairs = [YES if r.template == "Not Co-Existence" else t.before(i, j)
                 for i in left for j in right]
        if YES in pairs:
            return NEG, None
        require(MAYBE not in pairs, "Tied pair")
        return POS, 1 if left or right else 2
    reverse = r.template.endswith("Precedence")
    chain = r.template.startswith("Chain ")
    triggers, witnesses = (right, left) if reverse else (left, right)
    uncovered = []
    for a in triggers:
        enabled = YES if reverse else guard(t.rows[a], r.guard)
        require(enabled != MAYBE, "Unknown trigger")
        if enabled == NO:
            continue
        choices = []
        for b in witnesses:
            i, j = (b, a) if reverse else (a, b)
            choices.append(min(guard(t.rows[i], r.guard), t.before(i, j, r.days, chain)))
        if YES in choices:
            continue
        require(MAYBE not in choices, "Uncertain witness")
        uncovered.append(a)
    if not uncovered:
        return POS, 1
    if chain:
        # Each new direct neighbor repairs at most one trigger. The free
        # positions are distinct even if two affected triggers are consecutive.
        require(all(abs(t.times[i] - y) > 1 for i in triggers for j, y in enumerate(t.times)
                    if i != j), "No free adjacent time slot")
        return NEG, len(uncovered)
    return NEG, intervals_needed([t.times[i] for i in uncovered], r.days, reverse)


def main():
    seen = restrict()
    prior = list(csv.DictReader((DEST / "items.csv").read_text(encoding="utf-8").splitlines()))
    results = []
    for i, (q, row) in enumerate(zip(read(), prior, strict=True), 1):
        r = catalog().get(q["rule_id"])
        if not r:
            continue
        label, distance = bound(Projection(q["events"]), r)
        require(row["row"] == str(i) and row["rule"] == r.key and row["observed"] == label,
                "Observation mismatch")
        if distance is None:
            require(row["strict"] == label, "Missing invariant proof")
        else:
            require(row["strict"] == "UNRESOLVED" and 0 < distance <= int(row["upper_bound"]),
                    "Contradiction with certificate or bound")
        results.append(dict(row=i, rule=r.key, case_value=label,
                            minimum_omissions="invariant" if distance is None else distance))
    require(seen == {SOURCE}, "Dataset mismatch")
    data = as_csv(results)
    path = DEST / "minimum_omissions.csv"
    if path.exists():
        require(path.read_text(encoding="utf-8") == data, "Sensitivity changed")
    else:
        with path.open("x", encoding="utf-8", newline="\n") as f:
            f.write(data)
    print("Omission sensitivity", len(results), Counter(x["minimum_omissions"] for x in results))


if __name__ == "__main__":
    main()
