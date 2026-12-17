"""Paired extensions to the frozen six-rule experiment. Only the scorer sees clean links."""

from collections import Counter, defaultdict
from dataclasses import replace

from src.loan_v3 import common as c
from v37 import screen
from v38 import benchmark as baseline
from v38 import engine, faults, metrics, oracle
from v38 import model as m

from . import PLAN, bridge, evidence, learning, reference, workflow


def mask(events):
    ordered = sorted(
        events, key=lambda x: (x.time is None, x.time or 0, c.key(x.signature()))
    )
    return tuple(replace(x, pos=i) for i, x in enumerate(ordered))


def decision(row):
    return {k: p["status"] for k, p in row.items()}


def policies(blind):
    kg = engine.object_panel(blind)
    sql = engine.sql_panel(blind, True)
    # For the matched absence ablation distinguish a real failed R18 guard
    # from simply not finding a passing one, including on the SQL arm.
    origins = defaultdict(list)
    for e in blind:
        if e.act == m.CREATE:
            origins[e.eid].append(e)
    for point in sql["R18"]["anchors"]:
        target = blind[point["anchor"]]
        nodes = origins[target.owner]
        if (
            point["status"] == "VIOLATION"
            and len(nodes) == 1
            and nodes[0].terms is not None
            and nodes[0].terms <= 0
        ):
            point["reason"] = "nonpositive_terms"
    return {
        "B4": decision(sql),
        "B6": decision(kg),
        "SQL_open": evidence.scoped(sql, blind, False),
        "KG_open": evidence.scoped(kg, blind, False),
        "KG_checked": evidence.scoped(kg, blind),
    }


def link_type(original, view, positions):
    times = {e.eid: e.time for e in original if e.act == m.CREATE}
    flags = {times[e.owner] < e.time for e in view if e.pos in positions}
    return "mixed" if len(flags) == 2 else "past" if True in flags else "future_or_tie"


def stress(logs, profile, ledger):
    base = {
        cid: (oracle.clean_labels(rows), decision(engine.flat_panel(rows)))
        for cid, rows in logs.items()
    }
    cache = {}
    report = {}
    for name, selected, total, count in baseline.scenario_stream(logs, profile):
        code = name.split("/")[0]
        stats = defaultdict(lambda: defaultdict(Counter))
        assignments = []
        for cid, rows in logs.items():
            positions = selected.get(cid, set())
            key = (cid, code if positions else "clean", tuple(sorted(positions)))
            if key not in cache:
                target, plain = base[cid]
                view = faults.apply(rows, code, positions)
                predictions = policies(mask(view))
                visible = oracle.surviving(rows, view)
                tag = (
                    link_type(rows, view, positions)
                    if code == "E12" and positions
                    else None
                )
                uid = c.key(*key)
                cache[key] = (
                    uid,
                    tag,
                    {
                        k: metrics.score(target, p, visible, plain)
                        for k, p in predictions.items()
                    },
                )
                ledger.write(
                    c.encode(
                        {
                            "case": c.key(cid),
                            "view": uid,
                            "target": target,
                            "output": predictions,
                            "supports": visible,
                            "type": tag,
                        }
                    )
                    + "\n"
                )
            uid, tag, values = cache[key]
            if positions or code == "clean":
                assignments.append((c.key(cid), uid, sorted(positions)))
            for method, v in values.items():
                stats["all"][method].update(v)
                if positions:
                    stats["affected"][method].update(v)
                    if tag:
                        stats[tag][method].update(v)
        ledger.write(
            c.encode({"scenario": name, "changed": assignments, "others": "clean"})
            + "\n"
        )
        report[name] = {
            "eligible": total,
            "changed": count,
            "affected_cases": len(selected),
            "groups": {
                group: metrics.aggregate(values) for group, values in stats.items()
            },
        }
    return {"views": len(cache), "scenarios": report}


def compare_baseline(extension, original):
    if set(extension["scenarios"]) != set(original["scenarios"]):
        raise ValueError("Mismatched experiment grid")
    for label, row in extension["scenarios"].items():
        baseline_row = original["scenarios"][label]
        if row["changed"] != baseline_row["changed_events"]:
            raise ValueError("Intervention drift")
        for name in ("B4", "B6"):
            counts = row["groups"]["all"][name]
            if any(
                counts[k] != baseline_row["all"][name][k]
                for k in (
                    "decisions",
                    "wrong",
                    "active",
                    "false_support",
                    "unverified_pass",
                    "avoidable",
                )
            ):
                raise ValueError(
                    f"Different scoped baseline outcomes for {name} {label}"
                )


def bridge_cases(rows, truth):
    yield "clean", rows
    # Additional bridge stress tests change one element of a viable path at a time.
    paths = [
        d["path"]
        for d in truth["R14"]["anchors"]
        if len(d["path"]) == 3 and d["witness"] is not None
    ]
    if len(paths) != 1:
        return
    _, child, origin = paths[0]
    by = {e["_position"]: e for e in rows}

    def rewrite(pos, **fields):
        return [e | fields if e["_position"] == pos else e for e in rows]

    yield "missing_acceptance", [e for e in rows if e["_position"] != child]
    yield "missing_link", rewrite(child, OfferID=None)
    yield (
        "hidden_attributes",
        rewrite(origin, OfferedAmount=None, CreditScore=None, Selected=None),
    )
    yield "tie", rewrite(child, **{m.wf.TIME: by[origin][m.wf.TIME]})
    choices = [
        e
        for e in rows
        if e[m.wf.ACT] == m.CREATE
        and e["_position"] != origin
        and e[m.wf.TIME] < by[child][m.wf.TIME]
        and e.get("EventID")
    ]
    if choices:
        returns = {
            e["_position"]
            for e in rows
            if e[m.wf.ACT] == "O_Returned"
            and e.get("OfferID") == by[origin]["EventID"]
            and e[m.wf.TIME] < by[child][m.wf.TIME]
        }
        yield "missing_returns", [e for e in rows if e["_position"] not in returns]
        yield (
            "simultaneous_returns",
            [
                e | {m.wf.TIME: by[child][m.wf.TIME]}
                if e["_position"] in returns
                else e
                for e in rows
            ],
        )
        for target in choices:
            changed = rewrite(child, OfferID=target["EventID"])
            yield "plausible_wrong_link", changed
            if returns:
                yield (
                    "wrong_link_without_return",
                    [e for e in changed if e["_position"] not in returns],
                )
                yield (
                    "joint_wrong_link",
                    [
                        e | {"OfferID": target["EventID"]}
                        if e["_position"] in returns
                        else e
                        for e in changed
                    ],
                )


def bridges(logs, ledger):
    totals = defaultdict(lambda: defaultdict(lambda: defaultdict(Counter)))
    paired = []
    disagreements = 0
    for cid, rows in logs.items():
        truth = reference.labels(rows)
        mismatch = False
        kg_bad = False
        for scenario, changed in bridge_cases(rows, truth):
            # The application baseline only asks if an eligible creation exists.
            app = workflow.legacy(screen.graph(changed), "blind", m.MAIN)
            kg = bridge.evaluate(changed)
            sql = bridge.sql(changed)
            events = workflow.observations(changed)
            guard = evidence.pending_alerts(events)
            checks = evidence.corroboration(events)
            audit = []
            for code in PLAN["bridge"]:
                gold = truth[code]
                if kg[code] != sql[code]:
                    disagreements += 1
                for method, panel in (
                    ("application", app),
                    ("SQL", sql),
                    ("KG", kg),
                    ("KG_checked", kg),
                    ("KG_return", kg),
                ):
                    points = {x["anchor"]: x for x in panel[code]["anchors"]}
                    s = totals[scenario][code][method]
                    if not gold["anchors"]:
                        s["inactive"] += 1
                        continue
                    for g in gold["anchors"]:
                        if g["status"] not in ("SATISFIED", "VIOLATION"):
                            s["unresolved"] += 1
                            continue
                        p = points.get(g["anchor"])
                        observed = p["status"] if p else "INACTIVE"
                        if p and method in ("KG_checked", "KG_return"):
                            observed = evidence.pending_gate(code, p, guard)
                            check = evidence.return_check(p, checks)
                            if (
                                method == "KG_return"
                                and check
                                and not check["consistent"]
                                and observed in ("SATISFIED", "VIOLATION")
                            ):
                                observed = "UNKNOWN"
                        asserted = observed in ("SATISFIED", "VIOLATION")
                        proof = p.get("witness") if p else None
                        compare = (
                            asserted
                            and proof is not None
                            and (method != "application" or observed == "SATISFIED")
                        )
                        bad = bool(compare and proof != g["witness"])
                        path_wrong = bool(
                            asserted
                            and method != "application"
                            and p["path"] != g["path"]
                        )
                        s.update(
                            activated=1,
                            decisions=int(asserted),
                            wrong=int(asserted and observed != g["status"]),
                            abstentions=int(not asserted),
                            witnesses=int(compare),
                            other_offer=int(bad),
                            correct_label_wrong_witness=int(
                                bad and observed == g["status"]
                            ),
                            wrong_path=int(path_wrong),
                            complete_proof=int(
                                asserted
                                and method != "application"
                                and p["path"] == g["path"]
                                and observed == g["status"]
                            ),
                        )
                        if scenario == "clean":
                            if method == "application":
                                mismatch |= bad
                            if method == "KG":
                                kg_bad |= bad
                        audit.append(
                            [
                                method,
                                code,
                                g["anchor"],
                                g["status"],
                                g["witness"],
                                observed,
                                proof,
                                p.get("path") if p else None,
                            ]
                        )
            ledger.write(
                c.encode({"case": c.key(cid), "bridge": scenario, "checks": audit})
                + "\n"
            )
        if any(
            a["status"] in ("SATISFIED", "VIOLATION") for a in truth["R14"]["anchors"]
        ):
            paired.append((mismatch, kg_bad))
    if disagreements:
        raise ValueError(f"Bridge vs SQL implementation drift ({disagreements})")
    return {
        "counts": totals,
        "sql_disagreements": disagreements,
        "paired_other_offer": metrics.paired(paired, {})["primary"]
        | {
            "unit": "applications with a cited offer different from the reference",
            "B5_only_definition": "application only",
            "B6_only_definition": "decision bridge only",
        },
    }


def cohort(dev, logs, same_split):
    """Comparable population after removing aliases of dev and previously retained traces."""
    eval_logs = {k: workflow.observations(r) for k, r in logs.items()}
    if same_split:
        return eval_logs, 0
    seen = {learning.group_key(x) for x in dev.values()}
    final = {}
    for cid, rows in eval_logs.items():
        shape = learning.group_key(rows)
        if cid not in dev and shape not in seen:
            seen.add(shape)
            final[cid] = rows
    if not final:
        raise ValueError("No independent cases remaining")
    return final, len(eval_logs) - len(final)
