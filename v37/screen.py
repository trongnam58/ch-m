"""Object-scoped predicates over the application KG, with trace-local and open-world evidence."""

from collections import Counter, defaultdict

import pandas as pd

from src.kg import loan_workflow as wf
from src.loan_v3 import common, d4
from src.loan_v36 import screen as previous

from . import PROTOCOL, VERSION, policy
from .evidence import requests


def identity(e):
    return d4.clean(e.get("EventID"))


def graph(records):
    """Collapse only exact source duplicates. Retain all physical row positions."""
    canonical = {}
    repeated = defaultdict(list)
    ids = defaultdict(list)
    keep = []
    for i, e in enumerate(records):
        key = identity(e)
        raw = tuple(
            (k, type(v).__name__, str(v))
            for k, v in sorted(e.items())
            if k != "_position"
        )
        if key and raw in canonical:
            repeated[canonical[raw]].append(e["_position"])
            continue
        canonical[raw] = i
        keep.append(i)
        if key:
            ids[key].append(i)
    conflict = {i for group in ids.values() if len(group) > 1 for i in group}
    case = wf.Application([records[i] for i in keep])
    case.conflicts = {n for n, i in enumerate(keep) if i in conflict}
    case.original = keep
    case.duplicates = repeated
    return case


def ref(case, i, source):
    row = case.nodes[i][1]
    origin = case.original[i]
    key = [source, VERSION, str(row[wf.CASE]), identity(row), row["_position"]]
    return {
        "uid": common.key(*key),
        "event_id": key[3],
        "source_row": key[4],
        "case_row": origin,
        "duplicate_rows": case.duplicates.get(origin, []),
    }


def guard(case, i, rule, stage):
    e = case.nodes[i][1]
    if stage is not None:
        allowed = previous.CONFIG["policies"][stage]
        life = str(e.get(d4.LIFE)).strip().lower()
        if allowed is None:
            return True
        return life in allowed if life in previous.CONFIG["known_lifecycles"] else None
    if rule.guard:
        field, op, bound = rule.guard
        value = e.get(field)
        return wf.OPS[op](value, bound) if wf.compatible(value, bound) else None
    return True


def point(case, rule, t, candidates, stage, same):
    reverse = rule.template.endswith("Precedence")
    negative = rule.template.startswith("Not ")
    anchor = case.nodes[t][1]
    if t in case.conflicts:
        return "CONFLICT", [t], ["resolve_conflict"]
    if same:
        owner = d4.clean(anchor.get("OfferID"))
        if not owner or not identity(anchor):
            return "IDENTITY_UNKNOWN", [t], ["identity"]
        candidates = [
            i
            for i in candidates
            if owner
            in (identity(case.nodes[i][1]), d4.clean(case.nodes[i][1].get("OfferID")))
        ]
        if not candidates:
            return "UNLINKED", [t], ["creation", "identity"]
        e = case.nodes[candidates[0]][1]
        if (
            len(candidates) > 1
            or identity(e) != owner
            or d4.clean(e.get("OfferID")) not in (None, owner)
        ):
            return "CONFLICT", [t, *candidates], ["resolve_conflict"]
        if any(str(r.get(d4.LIFE)).strip().lower() != "complete" for r in (e, anchor)):
            return "LIFECYCLE_UNKNOWN", [t, *candidates], ["lifecycle"]
    maybe = []
    for i in candidates:
        x, y = (i, t) if reverse else (t, i)
        a, b = case.nodes[x][0], case.nodes[y][0]
        if (
            a is not None
            and b is not None
            and (
                a > b
                or (rule.days is not None and b - a > pd.Timedelta(days=rule.days))
            )
        ):
            continue
        if i in case.conflicts:
            maybe.append((i, ["resolve_conflict"]))
            continue
        value = guard(case, i, rule, stage) if reverse else True
        if value is False:
            continue
        needs = []
        if a is None or b is None or a == b:
            needs.append("chronology")
        if value is None:
            needs.append("lifecycle" if stage else "attribute")
        if needs:
            maybe.append((i, needs))
        else:
            return ("VIOLATION" if negative else "SATISFIED"), [x, y], []
    if maybe:
        issues = sorted({k for _, parts in maybe for k in parts})
        reason = {
            "resolve_conflict": "CONFLICT",
            "chronology": "TIME_UNKNOWN",
            "lifecycle": "LIFECYCLE_UNKNOWN",
            "attribute": "VALUE_UNAVAILABLE",
        }
        return (
            next(v for k, v in reason.items() if k in issues),
            [t, *[i for i, _ in maybe]],
            issues,
        )
    return ("SATISFIED" if negative else "VIOLATION"), [t], []


def evaluate(case, rule, channel, source, stage=None, same=False, affinity=None):
    a, b = case.members(rule.a, channel), case.members(rule.b, channel)
    reverse = rule.template.endswith("Precedence")
    triggers, targets = (b, a) if reverse else (a, b)
    details = []

    def detail(t, reason, rows, needs):
        if stage == "completed":
            needs = [*needs, "contact_content" if reason == "SATISFIED" else "contact"]
        details.append(
            {
                "anchor": ref(case, t, source) if t is not None else None,
                "observed": reason,
                "witnesses": [ref(case, i, source) for i in rows],
                "requests": requests(needs, affinity),
                "_rows": rows,
            }
        )
        if reason == "VALUE_UNAVAILABLE" and set(needs) == {"attribute"}:
            # At a fixed anchor only existence of a qualifying value matters.
            # The two extreme assignments are exact for this monotone predicate.
            missing = [i for i in rows if i != t]
            field, op, bound = rule.guard
            facts = [ref(case, i, source)["uid"] for i in missing]
            details[-1]["completions"] = {
                "scope": "fixed events and order, guard truth values only",
                "predicate": [field, op, bound],
                "SATISFIED": dict.fromkeys(facts, True),
                "VIOLATION": dict.fromkeys(facts, False),
                "request_one_at_a_time": facts,
                "stop": "first qualifying value or all candidates ruled out",
            }

    if rule.template == "Existence":
        good = [i for i in a if i not in case.conflicts and guard(case, i, rule, None)]
        missing = [
            i for i in a if i in case.conflicts or guard(case, i, rule, None) is None
        ]
        if good:
            detail(None, "SATISFIED", good[:1], [])
        elif missing:
            conflict = case.conflicts.intersection(missing)
            detail(
                None,
                "CONFLICT" if conflict else "VALUE_UNAVAILABLE",
                missing,
                ["resolve_conflict" if conflict else "attribute"],
            )
        else:
            detail(None, "VIOLATION", list(a[:1]), [])
    elif rule.template == "Not Co-Existence":
        for i in [*a, *b]:
            other = b if i in a else a
            if case.conflicts.intersection([*a, *b]):
                detail(i, "CONFLICT", [i], ["resolve_conflict"])
            else:
                detail(i, "VIOLATION" if other else "SATISFIED", [i, *other[:1]], [])
    elif rule.template.startswith("Chain"):
        for t in triggers:
            # A tied band can change adjacency even when it contains unrelated events.
            view = previous._view(
                case,
                by_activity={**case.by_activity, (rule.b if reverse else rule.a): [t]},
            )
            result = previous.evaluate(view, rule, channel)
            rows = result["witness_rows"]
            if case.conflicts:
                detail(
                    t, "CONFLICT", sorted(case.conflicts | {t}), ["resolve_conflict"]
                )
            elif result["label"] == "BASELESS":
                detail(t, result["reason"], rows, ["review_sequence"])
            else:
                if len(rows) > 1:
                    stamp = case.nodes[rows[1]][0]
                    rows = [t, *[i for i in targets if case.nodes[i][0] == stamp]]
                detail(t, result["reason"], rows, [])
    else:
        for t in triggers:
            if not reverse and rule.guard:
                accepted = guard(case, t, rule, None)
                if t in case.conflicts:
                    detail(t, "CONFLICT", [t], ["resolve_conflict"])
                    continue
                if accepted is False:
                    continue
                if accepted is None:
                    detail(t, "ACTIVATION_UNKNOWN", [t], ["attribute"])
                    continue
            detail(t, *point(case, rule, t, targets, stage, same))
    failed = [d for d in details if d["observed"] == "VIOLATION"]
    unsure = [d for d in details if d["observed"] not in ("VIOLATION", "SATISFIED")]
    selected = failed or unsure or details
    witness = selected[0]["_rows"] if selected else []
    if unsure and not failed:
        result = wf.refusal(unsure[0]["observed"], witness)
    else:
        result = wf.decision(len(details), len(failed), witness)
        if unsure:
            result["partial_counts"] = True
    for d in details:
        del d["_rows"]
    unknown = sum(d["observed"] == "ACTIVATION_UNKNOWN" for d in details)
    active = len(details) - unknown
    result.update(
        activation="ACTIVE" if active else "UNKNOWN" if unknown else "NOT_ACTIVATED",
        active=bool(active),
        observed=result["reason"],
        triggers=active,
        uncertain_activations=unknown,
        evidence=details,
        witness_rows=[case.original[i] for i in witness],
        witnesses=[ref(case, i, source) for i in witness],
    )
    result["open_world"] = wf.assess(rule, result)
    return result


def cases(frame):
    if (
        frame.empty
        or frame[wf.CASE].isna().any()
        or frame[wf.CASE].astype(str).str.strip().eq("").any()
    ):
        raise ValueError("Missing application identifiers")
    if "_position" in frame:
        raise ValueError("Reserved source column")
    for cid, group in frame.assign(_position=range(len(frame))).groupby(
        wf.CASE, sort=False, observed=True
    ):
        for field in ("source", "version"):
            if field in group and group[field].nunique(dropna=False) > 1:
                raise ValueError("Mixed source or version within one application")
        yield str(cid), group.to_dict("records")


def rows(frame, source="synthetic", affinity=None):
    rules = policy.catalog()
    for cid, records in cases(frame):
        case = graph(records)
        for k, rule in rules.items():
            row = {
                "case_id": cid,
                "rule_id": k,
                "clause": rule.clause,
                "event_count": len(records),
                "source": source,
                "version": VERSION,
                "legal_status": "REVIEW",
            }
            if k == "R12":
                panel = {
                    name: evaluate(
                        case, rule, wf.CHANNELS[0], source, name, affinity=affinity
                    )
                    for name in previous.CONFIG["policies"]
                }
                outcome = panel[PROTOCOL["screen"]["primary_call"]]
                row.update(
                    call_evidence=panel,
                    activated=outcome["active"],
                    content="REVIEW" if outcome["active"] else "NOT_ACTIVATED",
                )
                row.update({c: outcome for c in wf.CHANNELS})
            else:
                for c in wf.CHANNELS:
                    row[c] = evaluate(case, rule, c, source)
                if k == "R18":
                    row["same_offer"] = {
                        c: evaluate(case, rule, c, source, same=True)
                        for c in wf.CHANNELS
                    }
            yield row


def referral(row):
    result = previous.referral(row)
    if result:
        result.update(
            source=row["source"],
            version=VERSION,
            anchors=row[wf.CHANNELS[0]]["evidence"],
        )
        for k, v in result["basis"].items():
            v["witnesses"] = row["call_evidence"][k]["witnesses"]
    return result


def summary(records, expected=None):
    rules = policy.catalog()
    seen = defaultdict(set)
    counts = {}
    totals = defaultdict(Counter)

    def checked():
        for row in records:
            k, cid = row["rule_id"], row["case_id"]
            if (
                k not in rules
                or k in seen[cid]
                or row["event_count"] != counts.setdefault(cid, row["event_count"])
            ):
                raise ValueError("Repeated or inconsistent case/rule")
            seen[cid].add(k)
            for c in wf.CHANNELS:
                for key, panel in [(k, row)] + (
                    [("R18_same_offer", row["same_offer"])] if k == "R18" else []
                ):
                    value = panel.get(c)
                    if (
                        not value
                        or value["label"] not in wf.LABELS
                        or value["open_world"] not in (*wf.LABELS, "NOT_ACTIVATED")
                    ):
                        raise ValueError("Missing or invalid channel")
                    bucket = totals[key + "/" + c]
                    bucket.update(
                        applications=1,
                        triggers=value["triggers"],
                        active_applications=int(value["active"]),
                        unknown_activation=value["uncertain_activations"],
                    )
                    bucket[value["reason"]] += 1
                    for point in value["evidence"]:
                        bucket["anchor_" + point["observed"]] += 1
            yield row

    report = previous.summary(checked())
    if any(s != set(rules) for s in seen.values()) or (
        expected is not None and counts != expected
    ):
        raise ValueError("Incomplete case/rule matrix")
    report["channels"] = dict(totals)
    return report
