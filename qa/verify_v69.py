"""Post-scoring audit of all rows. Does not invoke v6.9 prediction or proof code."""
from collections import Counter
from csv import DictReader
from math import isfinite

from v5.graph import ACT, CREATE, CREATED, PENDING, SENT, TIME, catalog
from v66.audit import restrict
from v66.bounds import POS, NEG, GAP, stamp
from v66.run import read, require
from v69 import ROOT, SOURCE

NONE = "UNRESOLVED"
DAY = 86_400_000_000_000


def table(name):
    with (ROOT / "research/iciit2027" / name).open(encoding="utf-8", newline="") as f:
        return list(DictReader(f))


def numeric(x):
    return type(x) in (float, int) and isfinite(x)


def independently_prove(rows, r):
    strict = fixed = other = NONE
    if r is None:
        return strict, fixed, other
    lhs = [x for x in rows if x[ACT] == r.a]
    rhs = [x for x in rows if x[ACT] == r.b]
    if r.template == "Not Co-Existence" and lhs and rhs:
        strict = NEG
    if r.template in ("Not Response", "Not Precedence") and any(
            stamp(a[TIME]) < stamp(b[TIME]) for a in lhs for b in rhs):
        strict = NEG
    if r.template == "Existence" and r.a == CREATE:
        values = [x.get("MonthlyCost") for x in lhs]
        if any(numeric(v) and v <= 0 for v in values):
            strict = NEG
        if any(numeric(v) and v > 0 for v in values):
            other = POS
        return strict, strict, other
    if r.template == "Existence" and any(numeric(a.get("case:RequestedAmount"))
                                         and a["case:RequestedAmount"] > 0 for a in lhs):
        strict = POS
    fixed = strict
    if r.guard and r.guard[0].startswith("case:"):
        values = {x.get(r.guard[0]) for x in rows}
        if len(values) == 1:
            v = next(iter(values))
            if r.template == "Existence" and numeric(v) and v <= 0:
                fixed = NEG
            if r.template == "Response" and isinstance(v, str) and v.strip() and v != "Limit raise":
                fixed = POS
    return strict, fixed, strict


def residual(rows, r):
    order = sorted((stamp(x[TIME]), i, x[ACT]) for i, x in enumerate(rows))
    def times(role):
        return [t for t, _, kind in order if kind == role]
    if r.a == SENT and r.days and times(r.b):
        if all(any(0 < b - s <= r.days * DAY and s < m < b
                   for s in times(SENT) for m in times("O_Returned")) for b in times(r.b)):
            return POS
    if r.b == PENDING and r.a == CREATE:
        counts = Counter(t for t, _, _ in order)
        for p in times(PENDING):
            if any(c <= p for c in times(CREATE)):
                continue
            for (u, _, prev), (v, _, now) in zip(order, order[1:]):
                if (now == CREATED and prev != CREATE and u < v and counts[u] == counts[v] == 1
                        and any(v < s < p for s in times(SENT))):
                    return NEG
    return GAP


def main():
    seen = restrict()
    items = read()
    prior, new = table("v68/items.csv"), table("v69/items.csv")
    require([x for x in new if x["remaining"] == "1"] == table("v69/remaining.csv"),
            "Incorrect residual export")
    totals = Counter()
    for i, (q, a, b) in enumerate(zip(items, prior, new, strict=True), 1):
        require(a["row"] == b["row"] == str(i) and q["rule_id"] == a["rule"] == b["rule"]
                and q["dataset_split"] == a["split"] == b["split"]
                and q["ground_truth_label"] == a["gold"] == b["gold"], "Join mismatch")
        require(a["v68"] == b["v68"] and a["certificate"] == b["v68_cert"]
                and a["trace_only"] == b["trace_only"], "Changed baseline")
        r = catalog().get(q["rule_id"])
        strict, fixed, other = independently_prove(q["events"], r)
        require((strict, fixed, other) == (b["strict"], b["fixed"], b["existential"]),
                "Invalid proof")
        prediction = a["v68"]
        gap = r is not None and prediction == GAP
        require(int(b["remaining"]) == gap, "Wrong subgroup")
        if gap:
            prediction = residual(q["events"], r)
            totals["prior_gaps"] += 1
            totals["gap_hits"] += prediction == q["ground_truth_label"]
        require(prediction == b["v69"], "Independent prediction mismatch")
        if r and strict == NONE:
            require({b["observed"], b["alternative"]} == {POS, NEG}
                    and int(b["upper_bound"]) > 0, "Missing ambiguity check")
            totals["ambiguous_core"] += 1
        totals["strict"] += strict != NONE
        totals["fixed_case"] += fixed != NONE
        totals["correct"] += prediction == q["ground_truth_label"]
    require(seen == {SOURCE}, "Unexpected input")
    print("Paired and independently checked", len(new), "rows", dict(totals))


if __name__ == "__main__":
    main()
