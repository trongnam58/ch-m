"""Finite-trace screening. No rule here establishes a legal verdict."""

from collections import defaultdict
from decimal import Decimal, InvalidOperation
from typing import Literal

import pandas as pd
from pydantic import BaseModel, ConfigDict, Field, model_validator

from src.kg.loan_reasoner import creation_owner


class Control(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True)
    id: str = Field(min_length=1)
    kind: Literal[
        "existence", "absence", "precedence", "response", "within", "positive_score"
    ]
    activity: str = Field(min_length=1)
    alternatives: list[str] = []
    trigger: str | None = None
    when: str | None = None
    unless: str | None = None
    seconds: int | None = Field(default=None, gt=0)

    @model_validator(mode="after")
    def check(self):
        temporal = self.kind in ("precedence", "response", "within")
        targets = [self.activity, *self.alternatives]
        selectors = [
            *targets,
            *(v for v in (self.trigger, self.when, self.unless) if v is not None),
        ]
        if (
            not all(selectors)
            or len(targets) != len(set(targets))
            or self.trigger in targets
        ):
            raise ValueError("Invalid activity selector")
        if temporal != bool(self.trigger) or (self.kind == "within") != (
            self.seconds is not None
        ):
            raise ValueError(
                "Temporal controls need a trigger, only within needs seconds"
            )
        if self.kind == "positive_score" and targets != ["O_Create Offer"]:
            raise ValueError("CreditScore is a creation attribute")
        return self


def controls(raw):
    result = [Control.model_validate(item) for item in raw]
    if len({c.id for c in result}) != len(result):
        raise ValueError("Duplicate observation ID")
    return result


def traces(graph, offers):
    """Use reviewed ownership edges, or BPIC's creation EventID convention for score rows."""
    per_offer = defaultdict(list)
    for owner, relation, key in graph["edges"]:
        if relation != "HAS_EVENT":
            continue
        node = graph["nodes"][key]
        if node["lifecycle"].lower() != "complete":
            continue
        offer = graph["nodes"][owner].get("offer_id")
        if node["activity"] == "O_Create Offer":
            inferred, basis = creation_owner(
                node.get("raw_offer_id"), node["event_id"], offers
            )
            if basis == "conflicting_identifiers" or (
                inferred and offer and inferred != offer
            ):
                offer = None
            else:
                offer = offer or inferred
        per_offer[offer].append((key, node))
    return per_offer


def evaluate(control, trace, unresolved):
    """No closed-world assumption. Report missing observations separately from contrary evidence."""
    targets = {control.activity, *control.alternatives}
    related = targets | {control.trigger, control.when, control.unless}
    selected = [(k, n) for k, n in trace if n["activity"] in related]
    uncertain = [k for k, n in unresolved if n["activity"] in related]
    seen = {n["activity"] for _, n in selected}
    refs = [k for k, _ in selected]
    facts = [(k, n) for k, n in selected if n["activity"] in targets]
    triggers = [(k, n) for k, n in selected if n["activity"] == control.trigger]

    def result(state, **extra):
        return {"state": state, "event_nodes": refs, "unassigned": uncertain, **extra}

    if control.unless in seen:
        return result("exception_observed")
    if uncertain or any(not n["event_id"] for _, n in selected):
        return result("unresolved")
    if (control.when and control.when not in seen) or (
        control.trigger and not triggers
    ):
        return result("no_trigger")
    if control.kind == "absence":
        return result("counterexample" if facts else "not_seen_in_trace")
    if not facts:
        return result("no_witness")
    if control.kind == "positive_score":
        try:
            scores = [Decimal(str(n.get("raw_credit_score"))) for _, n in facts]
        except InvalidOperation:
            return result("unresolved")
        if not all(s.is_finite() and s >= 0 for s in scores) or len(set(scores)) != 1:
            return result("unresolved")
        return result("observed" if scores[0] > 0 else "counterexample")
    if not control.trigger:
        return result("observed")
    checks = []
    for key, trigger in triggers:
        matches, ambiguous = [], []
        for fid, event in facts:
            if not event["timestamp"] or not trigger["timestamp"]:
                ambiguous.append(fid)
                continue
            delta = pd.Timestamp(event["timestamp"]) - pd.Timestamp(
                trigger["timestamp"]
            )
            if not delta:
                ambiguous.append(fid)
            elif control.kind == "precedence":
                if delta < pd.Timedelta(0):
                    matches.append(fid)
            elif delta > pd.Timedelta(0) and (
                control.seconds is None
                or delta <= pd.Timedelta(seconds=control.seconds)
            ):
                matches.append(fid)
        state = (
            "observed"
            if matches
            else "unresolved"
            if ambiguous
            else "no_ordered_witness"
        )
        checks.append(
            {
                "trigger": key,
                "witnesses": matches,
                "ambiguous": ambiguous,
                "state": state,
            }
        )
    states = {c["state"] for c in checks}
    return result(
        "unresolved"
        if "unresolved" in states
        else "no_ordered_witness"
        if "no_ordered_witness" in states
        else "observed",
        checks=checks,
    )


def screen(graph, offers, rules):
    by_offer = traces(graph, offers)
    return {
        offer: {r.id: evaluate(r, by_offer[offer], by_offer[None]) for r in rules}
        for offer in offers
    }
