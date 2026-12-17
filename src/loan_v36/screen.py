"""Observed workflow evidence. Preserve the original event indices for inspection."""

from collections import Counter, defaultdict
from copy import copy
from itertools import permutations, product
from math import factorial

import pandas as pd
import pyarrow.parquet as pq

from src.kg import loan_workflow as wf
from src.loan_v3 import d4

from . import PROTOCOL

CONFIG = PROTOCOL["screen"]
CALL = CONFIG["activity"]
PRIMARY = CONFIG["primary"]


def _view(case, **changes):
    result = copy(case)
    result.__dict__.update(changes)
    return result


def _consensus(outcomes, reason, uncertain):
    first = next(outcomes)
    fields = ("label", "reason", "active", "triggers", "violations")
    for other in outcomes:
        if any(first.get(k) != other.get(k) for k in fields):
            return wf.refusal(reason, sorted(uncertain))
    return first


def evaluate(case, rule, channel):
    """Reuse the frozen predicate engine, varying only unobserved within-time order."""
    if rule.template in ("Existence", "Not Co-Existence"):
        return wf.evaluate(case, rule, channel)
    left = set(case.members(rule.a, channel))
    right = set(case.members(rule.b, channel))
    chain = rule.template.startswith("Chain")
    bands = defaultdict(list)
    for i in case.has_event:
        if i not in case.undated and (chain or i in left or i in right):
            bands[case.nodes[i][0]].append(i)
    triggers = right if rule.template.endswith("Precedence") else left
    groups = []
    for band in bands.values():
        if len(band) < 2:
            continue
        if chain:
            # Only a trigger or its immediate neighbour can change adjacency.
            pos = case.order[band[0]]
            delta = len(band) if rule.template.endswith("Precedence") else -1
            neighbor = pos + delta
            if not triggers.intersection(band) and not (
                0 <= neighbor < len(case.has_event)
                and triggers.intersection(
                    bands.get(case.nodes[case.has_event[neighbor]][0], ())
                )
            ):
                continue
        elif not (left.intersection(band) and right.intersection(band)):
            continue
        groups.append(band)
    if not groups:
        return wf.evaluate(case, rule, channel)
    uncertain = {i for group in groups for i in group}
    limit = CONFIG["tie_limit"]
    for group in groups:
        if len(group) > limit or factorial(len(group)) > limit:
            return wf.refusal("TIME_TIE_LIMIT", sorted(uncertain))
        limit //= factorial(len(group))

    def outcomes():
        for assignment in product(*(permutations(group) for group in groups)):
            order = dict(case.order)
            for group, perm in zip(groups, assignment, strict=True):
                for old, new in zip(group, perm, strict=True):
                    order[new] = case.order[old]
            by = {k: sorted(v, key=order.get) for k, v in case.by_activity.items()}
            yield wf.evaluate(_view(case, order=order, by_activity=by), rule, channel)

    return _consensus(outcomes(), "TIME_TIE", uncertain)


def _observed(rule, result):
    return dict(result, open_world=wf.assess(rule, result))


def calls(case, rule):
    """A schedule, an initiated task and a completed task have different scopes."""
    if not case.by_activity.get(rule.b):
        return {
            name: _observed(rule, wf.decision(0, 0, [])) for name in CONFIG["policies"]
        }
    states = {}
    for i in case.by_activity.get(CALL, ()):
        life = case.nodes[i][1].get(d4.LIFE)
        states[i] = life.strip().lower() if isinstance(life, str) else None
    unknown = {i for i, s in states.items() if s not in CONFIG["known_lifecycles"]}

    def result(allowed, include_unknown):
        hits = [
            i
            for i, s in states.items()
            if allowed is None or s in allowed or (include_unknown and i in unknown)
        ]
        return evaluate(
            _view(case, by_activity={**case.by_activity, CALL: hits}),
            rule,
            wf.CHANNELS[0],
        )

    panel = {}
    for name, allowed in CONFIG["policies"].items():
        variants = (False, True) if unknown and allowed is not None else (False,)
        outcome = _consensus(
            (result(allowed, v) for v in variants), "LIFECYCLE_UNKNOWN", unknown
        )
        panel[name] = _observed(rule, outcome)
    return panel


def rows(frame):
    graph = wf.compile_catalog()
    rules = wf.plans(graph)
    if len(rules) != CONFIG["controls"] or (
        rules["R12"].a,
        rules["R12"].b,
        rules["R12"].template,
    ) != (CALL, CONFIG["anchor"], "Precedence"):
        raise ValueError("Workflow catalog drift")
    if (
        frame.empty
        or frame[wf.CASE].isna().any()
        or frame[wf.CASE].astype(str).str.strip().eq("").any()
    ):
        raise ValueError("Missing application identifiers")
    for case_id, group in frame.groupby(wf.CASE, sort=False, observed=True):
        case = wf.Application(group.to_dict("records"))
        for key, rule in rules.items():
            row = {
                "case_id": str(case_id),
                "rule_id": key,
                "clause": rule.clause,
                "event_count": len(group),
            }
            if key == "R12":
                panel = calls(case, rule)
                row.update(
                    call_evidence=panel,
                    content=CONFIG["content"]
                    if case.by_activity.get(rule.b)
                    else "NOT_ACTIVATED",
                    activated=bool(case.by_activity.get(rule.b)),
                )
                row.update({ch: panel[PRIMARY] for ch in wf.CHANNELS})
            else:
                for ch in wf.CHANNELS:
                    row[ch] = _observed(rule, evaluate(case, rule, ch))
            yield row


def referral(row):
    """One request per active application, never a legal verdict."""
    if row["rule_id"] != "R12" or not row["activated"]:
        return None
    panel = row["call_evidence"]
    completed = panel[PRIMARY]
    if completed["label"] == "BASELESS":
        request = "verify_call_time_and_lifecycle"
    elif completed["label"] == "ENTAILED":
        request = "obtain_contact_content"
    else:
        request = "obtain_completed_contact_record_and_content"
    strength = next(
        (
            name
            for name in ("completed", "initiated", "scheduled")
            if panel[name]["label"] == "ENTAILED"
        ),
        None,
    )
    return {
        "case_id": row["case_id"],
        "rule_id": "R12",
        "clause": row["clause"],
        "request": request,
        "observed_stage": strength,
        "basis": {
            name: {"reason": item["reason"], "rows": item["witness_rows"]}
            for name, item in panel.items()
        },
        "open_world": completed["open_world"],
        "legal_status": "REVIEW",
    }


def load(path):
    fields = [wf.CASE, wf.ACT, wf.TIME]
    schema = pq.read_schema(path).names
    fields.extend(
        k for k in [d4.LIFE, *wf.attributes(wf.compile_catalog())] if k in schema
    )
    return pd.read_parquet(path, columns=fields)


def summary(records):
    seen = set()
    counts = defaultdict(
        lambda: {
            ch: {"observed": Counter(), "open_world": Counter()} for ch in wf.CHANNELS
        }
    )
    changed = active = events = 0
    policies = defaultdict(Counter)
    for row in records:
        key = row["rule_id"]
        for ch in wf.CHANNELS:
            counts[key][ch]["observed"][row[ch]["reason"]] += 1
            counts[key][ch]["open_world"][row[ch]["open_world"]] += 1
        if key != "R12":
            continue
        if row["case_id"] in seen:
            raise ValueError("Duplicate application")
        seen.add(row["case_id"])
        events += row["event_count"]
        panel = row["call_evidence"]
        active += int(row["activated"])
        changed += int(panel["any"]["label"] != panel[PRIMARY]["label"])
        for name, outcome in panel.items():
            policies[name][outcome["reason"]] += 1
    if (
        not seen
        or len(counts) != CONFIG["controls"]
        or any(
            sum(pair[wf.CHANNELS[0]]["observed"].values()) != len(seen)
            for pair in counts.values()
        )
    ):
        raise ValueError("Incomplete control panel")
    return {
        "applications": len(seen),
        "events": events,
        "controls": dict(counts),
        "r12": {
            "active": active,
            "changed_vs_any": changed,
            "policies": dict(policies),
            "open_world": counts["R12"][wf.CHANNELS[0]]["open_world"],
            "content": "REVIEW",
        },
        "legal_accuracy": "not assessed",
        "human_effect": "not assessed",
    }
