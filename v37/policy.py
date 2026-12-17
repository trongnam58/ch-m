"""Compile the KG contracts and independently evaluate complete, unambiguous UTC traces."""

import math
from dataclasses import asdict
from datetime import UTC, datetime, timedelta

from src.kg import loan_workflow as wf
from src.loan_v3 import common, d4
from src.loan_v36 import PROTOCOL as prior

from . import HOME, PROTOCOL


def catalog():
    rules = wf.plans(wf.compile_catalog())
    contracts = common.read(HOME / PROTOCOL["contracts"])
    if (
        set(rules) != set(contracts)
        or len(rules) != 22
        or list(wf.CHANNELS) != PROTOCOL["channels"]
    ):
        raise ValueError("Catalog mismatch")
    for k, r in rules.items():
        trigger = (
            "trace"
            if r.template == "Existence"
            else "either"
            if r.template == "Not Co-Existence"
            else r.b
            if r.template.endswith("Precedence")
            else r.a
        )
        expected = dict(
            asdict(r),
            unit="application",
            trigger=trigger,
            coverage="open",
            witness="source_event",
            lifecycle=prior["screen"]["policies"] if k == "R12" else "as logged",
        )
        if common.encode(expected) != common.encode(contracts[k]):
            raise ValueError(f"Unverified rule contract {k}")
    return rules


def reference(rule, events, complete, channel="mail_and_online"):
    """Deliberately reject missing fields, ties and predicates outside the declared oracle."""
    rules = catalog()
    if (
        rule not in rules.values()
        or not events
        or complete is not True
        or channel not in wf.CHANNELS
        or len({e.get(wf.CASE) for e in events}) != 1
    ):
        raise ValueError("Outside complete-trace oracle")

    def stamp(e):
        t = datetime.fromisoformat(str(e.get(wf.TIME)))
        if t.tzinfo is None:
            raise ValueError("Unzoned timestamp")
        return t.astimezone(UTC)

    ordered = sorted(events, key=stamp)
    times = list(map(stamp, ordered))
    if len(set(times)) != len(times):
        raise ValueError("Oracle needs distinct timestamps")

    def match(e, name):
        return name is not None and (
            e[wf.ACT] == name
            or name == wf.SENT
            and channel == "either"
            and e[wf.ACT] == wf.ONLINE
        )

    def eligible(e):
        if rule == rules["R12"]:
            state = str(e.get(d4.LIFE)).strip().lower()
            if state not in (
                "start",
                "schedule",
                "complete",
                "resume",
                "suspend",
                "ate_abort",
            ):
                raise ValueError("Unclassified call")
            return state == "complete"
        if rule.guard:
            field, op, bound = rule.guard
            x = e.get(field)
            if (
                type(bound) in (int, float)
                and (type(x) not in (int, float) or not math.isfinite(x))
            ) or (
                type(bound) in (str, bool)
                and (type(x) != type(bound) or not str(x).strip())
            ):
                raise ValueError("Missing guard value")
            return {
                "==": lambda: x == bound,
                ">": lambda: x > bound,
                "<=": lambda: x <= bound,
            }[op]()
        return True

    a = [i for i, e in enumerate(ordered) if match(e, rule.a) and eligible(e)]
    b = [i for i, e in enumerate(ordered) if match(e, rule.b)]

    def valid(i, j):
        return (
            i < j
            and (not rule.template.startswith("Chain") or j == i + 1)
            and (rule.days is None or times[j] - times[i] <= timedelta(days=rule.days))
        )

    table = {
        "Existence": lambda: bool(a),
        "Not Co-Existence": lambda: not (a and b),
        "Not Precedence": lambda: not any(valid(i, j) for i in a for j in b),
        "Not Response": lambda: not any(valid(i, j) for i in a for j in b),
        "Response": lambda: all(any(valid(i, j) for j in b) for i in a),
        "Chain Response": lambda: all(i + 1 in b for i in a),
        "Precedence": lambda: all(any(valid(i, j) for i in a) for j in b),
        "Chain Precedence": lambda: all(j - 1 in a for j in b),
    }
    return "ENTAILED" if table[rule.template]() else "CONTRADICTED"
