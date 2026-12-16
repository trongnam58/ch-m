"""Application-level workflow controls. No output here is a legal verdict."""

from __future__ import annotations

import json
import math
import operator
from collections import defaultdict
from dataclasses import asdict, dataclass
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
CATALOG = ROOT / "configs/loan_workflow.json"
POLICY = ROOT / "data/processed/loan_policy_2008_48.json"
SENT = "O_Sent (mail and online)"
ONLINE = "O_Sent (online only)"
CHANNELS = ("mail_and_online", "either")
LABELS = ("ENTAILED", "CONTRADICTED", "BASELESS")
ACT, TIME, CASE = "concept:name", "time:timestamp", "case:concept:name"
OPS = {"==": operator.eq, ">": operator.gt, "<=": operator.le}
TEMPLATES = {
    "Precedence",
    "Chain Precedence",
    "Not Precedence",
    "Response",
    "Chain Response",
    "Not Response",
    "Not Co-Existence",
    "Existence",
}


@dataclass(frozen=True)
class Rule:
    clause: str
    template: str
    a: str
    b: str | None
    guard: tuple | None = None
    days: int | None = None

    def __post_init__(self):
        if self.template not in TEMPLATES or (self.template == "Existence") != (
            self.b is None
        ):
            raise ValueError("Unsupported workflow template or arity")
        if self.guard:
            attr, op, value = self.guard
            if not attr or op not in OPS or value is None:
                raise ValueError("Invalid workflow guard")
            object.__setattr__(self, "guard", tuple(self.guard))
        if self.days is not None and (type(self.days) is not int or self.days < 0):
            raise ValueError("Expected a non-negative day bound")

    @classmethod
    def proposal(cls, data):
        """Project a public candidate onto its predicates only."""
        guard = (data["attr"], data["op"], data["val"]) if data["attr"] else None
        return cls(
            data["article_id"].replace("Article ", "Art"),
            data["template"],
            data["act_a"],
            data["act_b"],
            guard,
            data["time_max"],
        )

    def signature(self):
        # Preserve boolean vs numeric constants (Python True == 1).
        obj = asdict(self)
        if self.guard and type(self.guard[2]) is float and self.guard[2].is_integer():
            obj["guard"] = [*self.guard[:2], int(self.guard[2])]
        return json.dumps(obj, sort_keys=True, allow_nan=False)


def compile_catalog():
    """A curated application KG overlay. Source references convey provenance only."""
    source = json.loads(POLICY.read_text(encoding="utf8"))
    config = json.loads(CATALOG.read_text(encoding="utf8"))
    policy = {n["id"] for n in source["policy"]["nodes"]}
    nodes, edges = {}, []
    for group, entries in config.items():
        for entry in entries:
            key = "workflow:" + entry["key"]
            rule = Rule(**{k: v for k, v in entry.items() if k != "key"})
            if key in nodes or rule.clause not in policy:
                raise ValueError(f"Duplicate workflow rule or missing source for {key}")
            nodes[key] = {
                "label": "WorkflowRule",
                "group": group,
                "template": rule.template,
            }
            nodes[rule.clause] = {"label": "Source", "policy_node": rule.clause}
            edges.append([key, "REFERENCES", rule.clause])
            for name, activity in (("A", rule.a), ("B", rule.b)):
                if activity is None:
                    continue
                if activity not in source["activities"]:
                    raise ValueError(f"Unknown activity {activity}")
                target = "activity:" + activity
                nodes[target] = {"label": "Activity", "name": activity}
                edges.append([key, name, target])
            if rule.guard:
                target = key + ":predicate"
                nodes[target] = {"label": "Predicate", "guard": list(rule.guard)}
                edges.append([key, "FILTER_A", target])
            if rule.days is not None:
                target = f"days:{rule.days}"
                nodes[target] = {"label": "Duration", "days": rule.days}
                edges.append([key, "WITHIN", target])
    return {
        "nodes": nodes,
        "edges": edges,
        "unit": "application",
        "legal_verdict": False,
    }


def plans(graph, group="application_controls"):
    """Compile typed graph edges once, independently of any trace or benchmark label."""
    out = defaultdict(dict)
    for src, rel, dst in graph["edges"]:
        out[src][rel] = dst
    nodes = graph["nodes"]
    rules = {}
    for key, links in out.items():
        node = nodes[key]
        if group is not None and node["group"] != group:
            continue
        rules[key.removeprefix("workflow:")] = Rule(
            links["REFERENCES"],
            node["template"],
            nodes[links["A"]]["name"],
            nodes[links["B"]]["name"] if "B" in links else None,
            nodes[links["FILTER_A"]]["guard"] if "FILTER_A" in links else None,
            nodes[links["WITHIN"]]["days"] if "WITHIN" in links else None,
        )
    return rules


def attributes(graph):
    return sorted({r.guard[0] for r in plans(graph, None).values() if r.guard})


class Application:
    """One application node with ordered HAS_EVENT and activity membership indexes."""

    def __init__(self, events):
        if not events or len({e.get(CASE) for e in events}) > 1:
            raise ValueError("Expected events from a single application")
        self.columns = set().union(*(e.keys() for e in events))
        self.nodes = {}
        self.has_event = []
        self.by_activity = defaultdict(list)
        self.undated = set()
        for row, event in enumerate(events):
            if not isinstance(event.get(ACT), str) or not event[ACT].strip():
                raise ValueError("Missing event activity")
            try:
                ts = pd.Timestamp(event[TIME])
                if pd.isna(ts) or ts.tzinfo is None:
                    raise ValueError("Ambiguous local timestamp")
                ts = ts.tz_convert("UTC")
            except (KeyError, TypeError, ValueError, OverflowError):
                self.undated.add(row)
                ts = None
            self.nodes[row] = (ts, event)
            self.has_event.append(row)
        self.has_event.sort(key=lambda row: (row in self.undated, self.nodes[row][0]))
        self.order = {row: i for i, row in enumerate(self.has_event)}
        for row in self.has_event:
            self.by_activity[self.nodes[row][1][ACT]].append(row)

    def members(self, activity, channel):
        rows = self.by_activity.get(activity, ())
        if activity == SENT and channel == "either":
            return sorted(
                [*rows, *self.by_activity.get(ONLINE, ())], key=self.order.get
            )
        return rows


def compatible(actual, expected):
    if isinstance(expected, str):
        return isinstance(actual, str) and bool(actual.strip())
    if isinstance(expected, (bool, str)):
        return type(actual) is type(expected)
    return type(actual) in (int, float) and math.isfinite(actual)


def refusal(reason, witness=None):
    return {
        "label": "BASELESS",
        "reason": reason,
        "active": False,
        "triggers": None,
        "violations": None,
        "witness_rows": witness or [],
    }


def evaluate(case, rule, channel):
    """Check a compiled, in-scope rule on all its triggers. Rows are zero-based source positions."""
    if channel not in CHANNELS:
        raise ValueError("Unrecognised delivery channel")
    tpl = rule.template
    backwards = tpl.endswith("Precedence")
    a, b = case.members(rule.a, channel), case.members(rule.b, channel)
    observed = a
    if case.undated and tpl not in ("Existence", "Not Co-Existence"):
        # Even an unrelated event can break adjacency for a Chain constraint.
        uncertain = (
            case.undated
            if tpl.startswith("Chain")
            else case.undated.intersection((*a, *b))
        )
        if uncertain:
            if tpl in ("Not Response", "Not Precedence"):
                # A witnessed forbidden pair cannot be repaired by a missing time elsewhere.
                for left in a:
                    for right in b:
                        if (
                            left not in uncertain
                            and right not in uncertain
                            and case.order[left] < case.order[right]
                        ):
                            return {
                                **decision(1, 1, [left, right]),
                                "partial_counts": True,
                            }
            return refusal("TIME_UNAVAILABLE", sorted(uncertain))
    if rule.guard:
        attr, op, value = rule.guard
        if attr not in case.columns:
            return refusal("FIELD_ABSENT")
        if not a and tpl.endswith("Response"):
            return refusal("NO_GUARDED_ACTIVITY")
        if not backwards or b:
            filtered, unknown = [], []
            for row in a:
                actual = case.nodes[row][1].get(attr)
                if not compatible(actual, value):
                    unknown.append(row)
                    continue
                if OPS[op](actual, value):
                    filtered.append(row)
            if unknown and not (tpl == "Existence" and filtered):
                return refusal("VALUE_UNAVAILABLE", unknown)
            a = filtered
    if tpl == "Existence":
        return decision(1, int(not a), list((a or observed)[:1]))
    if tpl == "Not Co-Existence":
        n = len(a) + len(b)
        return decision(n, n if a and b else 0, [*a[:1], *b[:1]])
    triggers, targets = (b, a) if backwards else (a, b)
    chain, negative = tpl.startswith("Chain"), tpl.startswith("Not ")
    max_gap = pd.Timedelta(days=rule.days) if rule.days is not None else None
    violations, witness = 0, []
    for trigger in triggers:
        match = None
        for target in targets:
            delta = case.order[target] - case.order[trigger]
            gap = -delta if backwards else delta
            if gap <= 0 or (chain and gap != 1):
                continue
            if max_gap is not None:
                elapsed = abs(case.nodes[target][0] - case.nodes[trigger][0])
                if elapsed > max_gap:
                    continue
            match = target
            break
        failed = (match is not None) == negative
        if not witness or (failed and violations == 0):
            witness = [trigger] if match is None else [trigger, match]
        violations += int(failed)
    return decision(len(triggers), violations, witness)


def decision(triggers, violations, witness):
    return {
        "label": "CONTRADICTED" if violations else "ENTAILED",
        "reason": "VIOLATION"
        if violations
        else ("SATISFIED" if triggers else "VACUOUS"),
        "active": bool(triggers),
        "triggers": triggers,
        "violations": violations,
        "witness_rows": witness,
    }


def paired(case, rule, allowed):
    """Admission uses only the predicate signature. No item ID, trace origin or gold."""
    compiled = allowed.get(rule.signature())
    if compiled is None:
        return {c: refusal("OUTSIDE_WORKFLOW_SCOPE") for c in CHANNELS}
    primary = evaluate(case, compiled, CHANNELS[0])
    second = (
        evaluate(case, compiled, CHANNELS[1])
        if SENT in (compiled.a, compiled.b)
        else primary
    )
    return dict(zip(CHANNELS, (primary, second)))


def assess(rule, result, *, in_scope=True, complete_history=False):
    """Interpret a finite-trace observation under a declared evidence boundary."""
    if type(in_scope) is not bool or type(complete_history) is not bool:
        raise ValueError("Scope and coverage must be explicit booleans")
    if not in_scope:
        return "OUT_OF_SCOPE"
    if result["label"] == "BASELESS":
        return "BASELESS"
    if not result["active"]:
        return "NOT_ACTIVATED"
    if complete_history:
        return result["label"]
    # Observed existence and an observed forbidden pair are monotonic.
    # Other universal trace claims can be overturned by missing events.
    if rule.template == "Existence" and result["label"] == "ENTAILED":
        return "ENTAILED"
    if rule.template.startswith("Not ") and result["label"] == "CONTRADICTED":
        return "CONTRADICTED"
    return "BASELESS"
