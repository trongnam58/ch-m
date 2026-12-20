"""Post-hoc symbolic sensitivity of the case predicate to an omitted observation.

The insertion positions are mathematical witnesses under unrestricted omissions.
No event is created, no label is used and no trace is edited or rescored.
"""
from collections import Counter

from v5.graph import CREATE, catalog
from v66.audit import restrict
from v66.bounds import POS, NEG, YES, NO, Projection, guard
from v66.run import read, require, as_csv
from v67.policy import classify as previous
from v68 import DEST, SOURCE


def analyze(t, r, observed):
    require(all(x is not None for x in t.times), "Missing time")
    require(r.template in ("Response", "Precedence", "Chain Precedence"),
            "Unsupported obligation")
    reverse = r.template.endswith("Precedence")
    anchors = t.by[r.b if reverse else r.a]
    others = t.by[r.a if reverse else r.b]
    require(anchors, "Expected at least one observed trigger")
    chain = r.template.startswith("Chain ")
    covered = 0
    for a in anchors:
        candidates = []
        for b in others:
            i, j = (b, a) if reverse else (a, b)
            candidates.append(min(guard(t.rows[i], r.guard), t.before(i, j, r.days, chain)))
        value = max(candidates, default=NO)
        require(value in (NO, YES), "Unresolved pair cannot be used here")
        covered += int(value == YES)
    require(observed == (POS if len(anchors) == covered else NEG), "Unexpected trace semantics")
    if observed == POS and reverse:
        # For precedence, a right endpoint earlier than every known event
        # cannot have a qualifying predecessor in that extension.
        role, position, opposite = r.b, "before_all", NEG
    elif observed == POS:
        require(not r.guard, "Cannot guarantee enabling a guarded trigger")
        role, position, opposite = r.a, "after_all", NEG
    else:
        # A single guarded creation can repair this one pending obligation
        # at case level. This says nothing about true object ownership.
        require(reverse and not chain and r.a == CREATE and r.days is None
                and len(anchors) == 1 and not others
                and r.guard in (("OfferedAmount", ">", 0), ("Selected", "==", True)),
                "No supported one-observation repair")
        role, position, opposite = r.a, "guard_true_before_trigger", POS
    return dict(observed=observed, triggers=len(anchors), covered_in_record=covered,
                fixed_trigger_witnesses_persist=int(covered == len(anchors) and not chain),
                omitted_role=role, possible_position=position, alternative=opposite,
                minimum_omissions_to_flip_case_predicate=1)


def main():
    seen = restrict()
    result = []
    for n, q in enumerate(read(), 1):
        a = previous(q["events"], q["rule_id"], q["retrieved_chunk"].get("text", ""))
        if not a.gap or a.conditional != a.open_inventory:
            continue
        r = catalog()[q["rule_id"]]
        result.append(dict(row=n, rule=r.key, **analyze(Projection(q["events"]), r, a.projected)))
    require(seen == {SOURCE}, "Unexpected dataset")
    path = DEST / "ambiguity.csv"
    data = as_csv(result)
    if path.exists():
        require(path.read_text(encoding="utf-8") == data, "Changed sensitivity table")
    else:
        with path.open("x", encoding="utf-8", newline="\n") as out:
            out.write(data)
    print("One-omission sensitivity", len(result), Counter(x["possible_position"] for x in result))


if __name__ == "__main__":
    main()
