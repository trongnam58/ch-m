"""Paired technical stress tests with sealed references outside the prediction path."""

from collections import Counter, defaultdict

from src.loan_v3 import common as c
from src.loan_v3 import d4
from v37 import policy
from v38 import metrics, oracle
from v38 import model as m
from v39 import evidence as ev
from v39 import reference as pending
from v39 import workflow as prior

from . import CODES, PLAN, reference, workflow
from . import provenance as pv

CLAIMS = {"SATISFIED", "VIOLATION"}
ACTIONS = ("W_Call incomplete files", "W_Call after offers")
TERMS = ("MonthlyCost", "CreditScore", "OfferedAmount", "Selected", "NumberOfTerms")
ARMS = ("trace", "supported", "external_coverage_simulation")


def targets(rows):
    labels = oracle.clean_labels(prior.observations(rows))
    for part in (pending.labels(rows), reference.labels(rows)):
        labels.update({k: v["status"] for k, v in part.items()})
    for k, rule in prior.catalog().items():
        if k in labels:
            continue
        trigger = rule.b if rule.template.endswith("Precedence") else rule.a
        names = set(m.activities(trigger, m.MAIN))
        if rule.template == "Not Co-Existence":
            names.add(rule.b)
        active = [e for e in rows if e[d4.ACT] in names]
        if (
            k == "R13"
            and active
            and all(
                isinstance(e.get("case:ApplicationType"), str)
                and e["case:ApplicationType"].strip()
                and e.get("case:ApplicationType") != "Limit raise"
                for e in active
            )
        ):
            active = []
        if not active and rule.template != "Existence":
            labels[k] = "INACTIVE"
            continue
        try:
            verdict = policy.reference(rule, rows, True)
        except ValueError:
            labels[k] = "UNKNOWN"
        else:
            labels[k] = "SATISFIED" if verdict == "ENTAILED" else "VIOLATION"
    if set(labels) != set(CODES):
        raise ValueError("Incomplete technical reference")
    return labels


def candidates(rows, code):
    """Eligible unit is an event except F8 (accepted offer)."""
    acts = {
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


def mutate(rows, fault, selected):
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
        elif (
            fault == "F9"
            and act == m.CREATE
            and r["EventID"] in {x[0] for x in swaps.values()}
        ):
            r = r | dict.fromkeys(TERMS)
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
                eligible, key=lambda i: c.key(field, changed[i]["EventID"])
            )[: len(selected)]:
                changed[i] = changed[i] | {field: None}
    return changed


def predict(rows, *, audit=False):
    # Observable input only. Remove chronological offsets and holes before checking.
    def order(r):
        dt = r[d4.TIME]
        return (
            dt is None,
            dt.value if dt is not None else 0,
            str(r.get("EventID")),
            str(r.get(d4.LIFE)),
        )

    visible = [r | {"_position": i} for i, r in enumerate(sorted(rows, key=order))]
    if not visible:
        output = {a: dict.fromkeys(CODES, "INACTIVE") for a in ARMS}
        return (output, {}, []) if audit else output
    panel = workflow.combine(visible, "blind", m.MAIN)["rules"]
    output = {
        "trace": {k: r["status"] for k, r in panel.items()},
        "supported": {k: r["supported"] for k, r in panel.items()},
        "external_coverage_simulation": {
            k: ev.summarize(workflow.supported(k, d, True) for d in r["anchors"])
            for k, r in panel.items()
        },
    }
    if audit:
        return output, panel, [r["_position"] for r in sorted(rows, key=order)]
    return output


def score(labels, predicted):
    counts = Counter()
    for k, label in labels.items():
        pred = predicted[k]
        claim = pred in CLAIMS
        if label not in CLAIMS:
            counts["inactive" if label == "INACTIVE" else "unresolved"] += 1
            counts["unscored_claims"] += int(claim)
            continue
        counts.update(
            active=1,
            decisions=int(claim),
            wrong=int(claim and pred != label),
            correct=int(pred == label),
            false_support=int(pred == "SATISFIED" and pred != label),
            false_alarm=int(pred == "VIOLATION" and pred != label),
            withheld=int(not claim),
            lost_activation=int(pred == "INACTIVE"),
        )
    return counts


def report(counter):
    s = Counter(
        dict.fromkeys(
            (
                "active",
                "decisions",
                "wrong",
                "correct",
                "withheld",
                "false_alarm",
                "false_support",
                "lost_activation",
                "inactive",
                "unresolved",
                "unscored_claims",
            ),
            0,
        )
    )
    s.update(counter)
    return {
        **s,
        "coverage": metrics.ratio(s["decisions"], s["active"]),
        "risk": metrics.ratio(s["wrong"], s["decisions"]),
        "correct_per_active": metrics.ratio(s["correct"], s["active"]),
    }


def witness_counts(truth, actual, positions=None):
    def original(i):
        return positions[i] if positions is not None and i is not None else i

    out = {}
    for code, row in truth.items():
        predicted = actual.get(code, {"anchors": [], "n": 0})

        def identity(d, remap=lambda i: i, code=code):
            # Two conflicting creations can share an offer ID under F6.
            origin = (
                (d["owner"], remap(d["path"][0])) if code in ("R11", "R22") else None
            )
            return (remap(d["anchor"]), origin)

        observed = {identity(d, original): d for d in predicted["anchors"]}
        if len(observed) != predicted["n"]:
            raise ValueError("Duplicate evidence key")
        stats = Counter(
            required=len(row["anchors"]),
            predicted=len(observed),
            required_witness=sum(x.get("witness") is not None for x in row["anchors"]),
            predicted_witness=sum(
                x.get("witness") is not None for x in predicted["anchors"]
            ),
        )
        for d in row["anchors"]:
            got = observed.get(identity(d))
            if not got:
                continue
            choices = d.get("alternatives") or [d["witness"]]
            valid = (
                got.get("witness") is not None
                and original(got["witness"]) in choices
                and got["status"] == d["status"]
                and got.get("owner") == d.get("owner")
            )
            stats.update(
                matched=1,
                status_match=int(got["status"] == d["status"]),
                valid_witness=int(valid),
                exact_path=int(
                    valid and list(map(original, got.get("path", []))) == d["path"]
                ),
                same_status_bad_evidence=int(
                    d.get("witness") is not None
                    and got["status"] == d["status"]
                    and not valid
                ),
            )
        out[code] = stats
    return out


def recoverable(labels, output):
    """Conditional upper bound. Original masked values never enter the predictor."""
    missed = [
        k
        for k, y in labels.items()
        if y in CLAIMS and output["supported"][k] not in CLAIMS
    ]
    return Counter(
        withheld=len(missed),
        recovered_with_receipt=sum(
            output["external_coverage_simulation"][k] == labels[k] for k in missed
        ),
        trace_correct_but_unsupported=sum(
            output["trace"][k] == labels[k] for k in missed
        ),
    )


def evaluate(logs, ledger, clean_records):
    gold = {cid: targets(x) for cid, x in logs.items()}
    proofs = {cid: reference.labels(x, m.MAIN) for cid, x in logs.items()}
    refs = {ch: defaultdict(Counter) for ch in PLAN["channels"]}
    clean = {k: {a: Counter() for a in ARMS} for k in CODES}
    for rec in clean_records:
        cid, ch = rec["case"], rec["channel"]
        labels = reference.labels(logs[cid], ch)
        for k, s in witness_counts(labels, rec["rules"]).items():
            refs[ch][k].update(s)
    receipts = {cid: pv.trace(rows) for cid, rows in logs.items()}
    cache = {}
    scenarios = {}
    for label, selected, total in grid(logs):
        fault = label.split("/")[0]
        stats = {a: Counter() for a in ARMS}
        affected = {a: Counter() for a in ARMS}
        evidence = Counter()
        missed = Counter()
        selection = []
        for cid, rows in logs.items():
            chosen = selected.get(cid, {})
            key = (cid, fault if chosen else "clean", tuple(sorted(chosen.items())))
            if key not in cache:
                view = mutate(rows, fault, chosen)
                output, panel, positions = predict(view, audit=True)
                quality = Counter()
                for values in witness_counts(proofs[cid], panel, positions).values():
                    quality.update(values)
                # This separate comparator has more information than the other two.
                # The simulated receipt binds the full multiset, never gives a missing ID.
                ok = receipts[cid] == pv.trace(view)
                if not ok:
                    output["external_coverage_simulation"] = {
                        k: "UNKNOWN" if s in CLAIMS else s
                        for k, s in output["external_coverage_simulation"].items()
                    }
                uid = c.key(*key)
                counts = {a: score(gold[cid], p) for a, p in output.items()}
                cache[key] = (uid, counts, quality, recoverable(gold[cid], output))
                ledger.write(
                    c.encode(
                        {
                            "case": c.key(cid),
                            "view": uid,
                            "reference": gold[cid],
                            "predictions": output,
                            "simulated_integrity_match": ok,
                            "extended_evidence": quality,
                        }
                    )
                    + "\n"
                )
                if label == "clean":
                    for k, v in clean.items():
                        for a in ARMS:
                            v[a].update(score({k: gold[cid][k]}, output[a]))
            uid, counts, quality, losses = cache[key]
            if chosen or label == "clean":
                evidence.update(quality)
                missed.update(losses)
                selection.append([c.key(cid), uid, sorted(chosen.items())])
            for a in ARMS:
                stats[a].update(counts[a])
                if chosen:
                    affected[a].update(counts[a])
        ledger.write(
            c.encode({"scenario": label, "selection": selection, "others": "clean"})
            + "\n"
        )
        scenarios[label] = {
            "eligible": total,
            "selected": sum(map(len, selected.values())),
            "affected_cases": len(selected),
            "all": {a: report(x) for a, x in stats.items()},
            "affected": {a: report(x) for a, x in affected.items()},
            "extended_evidence_selected": evidence,
            "abstention_selected": {
                **missed,
                "share_recoverable_with_receipt": metrics.ratio(
                    missed["recovered_with_receipt"], missed["withheld"]
                ),
            },
        }
    return {
        "applications": len(logs),
        "views": len(cache),
        "scenarios": scenarios,
        "clean_by_rule": {
            k: {a: report(x) for a, x in v.items()} for k, v in clean.items()
        },
        "extended_evidence": refs,
        "scope": "Technical, not legal. The simulated independent export arm requires additional information.",
    }
