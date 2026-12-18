"""Paired stress views. Labels and original positions are available only to the scorer."""

from collections import Counter, defaultdict

from src.loan_v3 import common as c
from src.loan_v3 import d4
from v38 import model as m
from v40 import benchmark as legacy
from v40 import provenance as pv
from v40 import reference
from v40.benchmark import ACTIONS, TERMS

from . import CODES, PLAN, TRAPS, workflow
from .metrics import ARMS, CLAIMS, clustered, counts, summary


def candidates(rows, code):
    """Eligible unit is an event except F8 (accepted offer)."""
    acts = {
        "A_Concept",
        "A_Denied",
        "A_Create Application",
        m.CREATE,
        m.CREATED,
        m.ACCEPT,
        m.CANCEL,
        m.SENT,
        m.ONLINE,
        "O_Refused",
        "O_Returned",
        "A_Validating",
        "A_Accepted",
        "A_Cancelled",
        "A_Pending",
        *ACTIONS,
    }
    sources = {r["EventID"]: r[d4.TIME] for r in rows if r[d4.ACT] == m.CREATE}
    for row in rows:
        act = row[d4.ACT]
        if act not in acts:
            continue
        owner = d4.clean(row.get("OfferID"))
        if code == "F3" and (act not in ACTIONS or row[d4.LIFE].lower() != "complete"):
            continue
        if code == "F5" and act != m.CREATE:
            continue
        if code in ("F2", "F8", "F9"):
            if not owner or owner not in sources:
                continue
            if code != "F2" and act != m.ACCEPT:
                continue
            group = (
                [row]
                if code == "F2"
                else [
                    t
                    for t in rows
                    if d4.clean(t.get("OfferID")) == owner
                    and t[d4.ACT] == "O_Returned"
                    and t[d4.TIME] < row[d4.TIME]
                    and t[d4.LIFE].lower() == "complete"
                ]
            )
            if not group:
                continue
            cutoff = min(t[d4.TIME] for t in [row, *group])
            other = sorted(k for k, t in sources.items() if k != owner and t < cutoff)
            if not other:
                continue
            yield row["_position"], tuple(other)
        else:
            yield row["_position"], ()


def grid(logs):
    yield "clean", {}, 0
    for fault in PLAN["faults"]:
        pool = [
            (cid, i, options)
            for cid, x in logs.items()
            for i, options in candidates(x, fault)
        ]
        for seed in PLAN["stress_seeds"]:
            order = sorted(pool, key=lambda item: c.key(seed, fault, item[0], item[1]))
            for rate in PLAN["levels"]:
                subset = defaultdict(dict)
                for cid, i, options in order[: (len(order) * rate + 50) // 100]:
                    subset[cid][i] = (
                        options[int(c.key(seed, cid, i)[:8], 16) % len(options)]
                        if options
                        else None
                    )
                yield f"{fault}/{rate}/{seed}", dict(subset), len(pool)


def mutate(rows, fault, selected, seed):
    if not selected:
        return rows
    changed = []
    swaps = (
        {
            d4.clean(r.get("OfferID")): (selected[r["_position"]], r[d4.TIME])
            for r in rows
            if r["_position"] in selected
        }
        if fault in ("F8", "F9")
        else {}
    )
    offset = max(r["_position"] for r in rows) + 1
    for r in rows:
        pos = r["_position"]
        act = r[d4.ACT]
        if pos in selected:
            if fault in ("F1", "F7"):
                continue
            if fault in ("F2", "F8", "F9"):
                r = r | {"OfferID": selected[pos]}
            elif fault == "F3":
                r = r | {d4.LIFE: "schedule"}
            elif fault == "F4":
                r = r | {d4.TIME: None}
            elif fault == "F5":
                r = r | dict.fromkeys(TERMS)
            elif fault == "F6":
                changed.append(r)
                r = r | {
                    "_position": offset,
                    d4.LIFE: "complete"
                    if r[d4.LIFE].lower() != "complete"
                    else "suspend",
                }
                offset += 1
            else:
                raise ValueError("Bad intervention")
        elif (
            act == "O_Returned"
            and d4.clean(r.get("OfferID")) in swaps
            and r[d4.TIME] < swaps[d4.clean(r["OfferID"])][1]
            and r[d4.LIFE].lower() == "complete"
        ):
            if fault == "F9":
                continue
            r = r | {"OfferID": swaps[d4.clean(r["OfferID"])][0]}
        changed.append(r)
    if fault == "F7" and changed:
        for field, eligible in (
            (
                "OfferID",
                [i for i, t in enumerate(changed) if d4.clean(t.get("OfferID"))],
            ),
            (d4.TIME, list(range(len(changed)))),
        ):
            for i in sorted(
                eligible, key=lambda i: c.key(seed, field, changed[i]["EventID"])
            )[: len(selected)]:
                changed[i] = changed[i] | {field: None}
    return changed


def predict(rows):
    def order(r):
        dt = r[d4.TIME]
        return (
            dt is None,
            dt.value if dt is not None else 0,
            str(r.get("EventID")),
            str(r.get(d4.LIFE)),
        )

    ordered = sorted(rows, key=order)
    visible = [r | {"_position": i} for i, r in enumerate(ordered)]
    if not visible:
        return (
            {a: dict.fromkeys(CODES, "INACTIVE") for a in ARMS},
            {},
            [],
            dict.fromkeys(TRAPS, "UNKNOWN"),
        )
    record = workflow.combine(visible, "blind", m.MAIN)
    panel = record["rules"]
    output = {
        arm: {k: row[field] for k, row in panel.items()}
        for arm, field in zip(ARMS, ("status", "observed", "supported"), strict=True)
    }
    return (
        output,
        panel,
        [r["_position"] for r in ordered],
        {k: x["decision"] for k, x in record["probes"].items()},
    )


def probes(rows, predicted):
    # Eligibility uses raw trigger and terms only. The clean oracle rejects
    # missing timestamps and duplicate IDs by design.
    sends = [r for r in rows if r[d4.ACT] == m.SENT]
    terms = [m.number(r.get("NumberOfTerms")) for r in rows if r[d4.ACT] == m.CREATE]
    targets = {
        "R25": True,
        "R29": all(
            (x := m.number(r.get("case:RequestedAmount"))) is not None and x <= 0
            for r in sends
        ),
        "R30": not terms
        or (None in terms and not any(x is not None and x > 0 for x in terms)),
    }
    return {
        k: Counter(
            eligible=int(targets[k]),
            refused=int(targets[k] and predicted[k] not in CLAIMS),
            other=int(not targets[k]),
        )
        for k in TRAPS
    }


def evaluate(logs, ledger):
    gold = {
        cid: {k: y for k, y in legacy.targets(rows).items() if k in CODES}
        for cid, rows in logs.items()
    }
    truths = {
        cid: {k: v for k, v in reference.labels(rows).items() if k in CODES}
        for cid, rows in logs.items()
    }
    clean = {}
    cache = {}
    groups = {}
    scenarios = {}
    unique = Counter()
    by_rule = defaultdict(Counter)
    for name, selection, total in grid(logs):
        split = name.split("/")
        fault = split[0]
        seed = int(split[-1]) if selection else 0
        tag = "/".join(split[:2])
        pooled = groups.setdefault(tag, {})
        sums = {a: Counter() for a in ARMS}
        impacted = {a: Counter() for a in ARMS}
        traps = {k: Counter() for k in TRAPS}
        evidence = Counter()
        chosen_views = []
        for cid, rows in logs.items():
            chosen = selection.get(cid, {})
            key = (
                cid,
                fault if chosen else "clean",
                tuple(sorted(chosen.items())),
                seed if chosen and fault == "F7" else 0,
            )
            if key not in cache:
                view = mutate(rows, fault, chosen, seed)
                uid = c.key(cid, pv.trace(view))
                pred, panel, positions, diagnostic = predict(view)
                if name == "clean":
                    clean[cid] = pred
                    for k, y in gold[cid].items():
                        by_rule[k].update({a + "_" + pred[a][k]: 1 for a in ARMS})
                        by_rule[k]["determinate"] += int(y in CLAIMS)
                stats = {a: counts(gold[cid], pred, clean[cid], a) for a in ARMS}
                trap = probes(view, diagnostic)
                audit = Counter()
                for s in legacy.witness_counts(truths[cid], panel, positions).values():
                    audit.update(s)
                cache[key] = (uid, stats, trap, audit)
                unique[uid] += 1
                if unique[uid] == 1:
                    ledger.write(
                        c.encode(
                            {
                                "case": c.key(cid),
                                "view": uid,
                                "reference": gold[cid],
                                "predictions": pred,
                                "probes": diagnostic,
                                "probe_counts": trap,
                                "evidence": audit,
                            }
                        )
                        + "\n"
                    )
            uid, stats, trap, audit = cache[key]
            for a in ARMS:
                sums[a].update(stats[a])
            if chosen or name == "clean":
                chosen_views.append([c.key(cid), uid, sorted(chosen.items())])
                group = pooled.setdefault(cid, {a: Counter() for a in ARMS})
                for a in ARMS:
                    impacted[a].update(stats[a])
                    group[a].update(stats[a])
                for k in TRAPS:
                    traps[k].update(trap[k])
                evidence.update(audit)
        ledger.write(
            c.encode({"scenario": name, "selection": chosen_views, "others": "clean"})
            + "\n"
        )
        scenarios[name] = {
            "eligible": total,
            "selected": sum(map(len, selection.values())),
            "affected_cases": len(selection),
            "all": {k: summary(v, name == "clean") for k, v in sums.items()},
            "selected_cases": {
                k: summary(v, name == "clean") for k, v in impacted.items()
            },
            "primary_extended_evidence_selected": evidence,
            "traps_selected": traps,
        }
    return {
        "cases": len(logs),
        "unique_views": len(unique),
        "scenarios": scenarios,
        "clean_by_rule": by_rule,
        "pooled_selected": {tag: clustered(group) for tag, group in groups.items()},
    }


def regressions(logs, ledger):
    """Reconstruct and re-predict the exact v4.0 failures, not just the new masks."""
    bad = {}
    for row in c.lines(c.check_sha(ledger, PLAN["legacy_ledger"])):
        if "view" in row:
            errors = [
                k
                for k, y in row["reference"].items()
                if y == "VIOLATION"
                and row["predictions"]["supported"][k] == "SATISFIED"
            ]
            if errors:
                bad[row["view"]] = errors
    tested = Counter()
    for label, selected, _ in legacy.grid(logs):
        fault = label.split("/")[0]
        for cid, chosen in selected.items():
            key = c.key(cid, fault, tuple(sorted(chosen.items())))
            if key not in bad:
                continue
            view = legacy.mutate(logs[cid], fault, chosen)
            pred, _, _, trap = predict(view)
            for k in bad.pop(key):
                if k in TRAPS:
                    if trap[k] in CLAIMS:
                        raise ValueError("Probe made a claim")
                elif (
                    pred["strict"][k] != "UNKNOWN" or pred["observed"][k] != "SATISFIED"
                ):
                    raise ValueError("Unresolved deletion regression")
                tested[k] += 1
    if bad or tested != {"R05": 9, "R09": 10, "R16": 2, "R25": 17}:
        raise ValueError("Incomplete v4.0 replay")
    return dict(tested)
