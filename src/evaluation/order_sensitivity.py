"""Exact binary DECLARE verdicts under permutations within equal timestamps."""

from collections import Counter
from functools import lru_cache
from itertools import groupby

from ..symbolic.constraint_set_checks import _accept, _init, _step


@lru_cache(maxsize=8192)
def _advance(template, state, symbols):
    """Reachable DFA states after consuming this multiset in every possible order."""
    if not symbols or state is None:
        return frozenset([state])
    if symbols[0] == symbols[-1]:
        for symbol in symbols:
            state = _step(template, state, *symbol)
        return frozenset([state])
    ends = set()
    for symbol in set(symbols):
        i = symbols.index(symbol)
        ends.update(_advance(template, _step(template, state, *symbol), symbols[:i] + symbols[i+1:]))
    return frozenset(ends)


def order_verdict(template, blocks):
    states = {_init(template)}
    for symbols in blocks:
        states = {end for q in states for end in _advance(template, q, symbols)}
    accepts = {_accept(template, q) for q in states}
    if len(accepts) == 2:
        return "order_dependent"
    return "always_satisfied" if True in accepts else "always_violated"


def timed_verdict(checker, constraint, rows):
    """For plain response/precedence and their negations, ordering all A before all B
    maximizes forward A-B pairs, and the reverse minimizes them. Distances stay fixed.
    The verdict is monotone in these pairs for each of the four templates."""
    if constraint["template"] not in {"Response", "Precedence", "Not Response", "Not Precedence"}:
        raise ValueError(f"Unsupported timed template: {constraint['template']}")
    results = set()
    for reverse in (False, True):
        events = []
        for ts, group in groupby(rows, key=lambda r: r[0]):
            for _, side in sorted(group, key=lambda r: r[1], reverse=reverse):
                events.append({"_ts_sec": ts, "concept:name": side})
        result = checker._check_single_trace(events, constraint, True)
        results.add(result.state == "Violated")
    if len(results) == 2:
        return "order_dependent"
    return "always_violated" if True in results else "always_satisfied"


def rule_bounds(frame, case_ids, ast, checker, constraint):
    """frame sorted by case/time, with case attributes joined and _ts_sec populated."""
    from ..mde.constraint_ast import activity_members
    from ..symbolic.constraint_set_checks import CHOICE_FAMILY, PRECEDENCE_FAMILY

    tpl = ast["template_name"]
    names_a = activity_members(ast["activation_activity"])
    names_b = activity_members(ast["target_activity"]) if ast.get("target_activity") else set()
    # Other events can interrupt adjacency or occupy the first position.
    keep_all = tpl.startswith("Chain ") or tpl == "Init"
    rows = frame if keep_all else frame[frame["concept:name"].isin(names_a | names_b)]
    a = rows["concept:name"].isin(names_a)
    b = rows["concept:name"].isin(names_b)
    active_a, active_b = a, b
    if ast.get("activation_attr"):
        import pandas as pd
        attrs = [ast["activation_attr"], *(c["attr"] for c in ast.get("extra_conditions") or [])]
        cols = {"_ts_sec", "case:year"}
        for attr in attrs:
            attr = attr.removeprefix("A.")
            cols.update({attr, "case:" + attr})
        guard = pd.Series([constraint["act_cond"](event) for event in
                           rows[sorted(cols & set(rows))].to_dict("records")], index=rows.index, dtype=bool)
        if tpl in PRECEDENCE_FAMILY or tpl in CHOICE_FAMILY:
            active_b = b & guard
        if tpl not in PRECEDENCE_FAMILY:
            active_a = a & guard
    timed = constraint["time_window"] is not None
    if timed:
        if names_a & names_b:
            raise ValueError("Timed bounds require disjoint A/B")
        projected = rows.loc[active_a | active_b, ["case:concept:name", "_ts_sec"]].copy()
        projected["side"] = active_a.loc[projected.index].map({True: "A", False: "B"})
        simple = {**constraint, "activities": ["A", "B"], "activity_sets": [{"A"}, {"B"}],
                  "act_cond": lambda ev: True}
        empty = timed_verdict(checker, simple, [])
    else:
        projected = rows[["case:concept:name", "_ts_sec"]].copy()
        projected["symbol"] = list(zip(active_a, active_b, a, b, strict=True))
        empty = order_verdict(tpl, ())
    counts = Counter()
    violated = set(case_ids) if empty == "always_violated" else set()
    for cid, group in groupby(projected.itertuples(index=False, name=None), key=lambda row: row[0]):
        if timed:
            sequence = [(ts, side) for _, ts, side in group]
            verdict = timed_verdict(checker, simple, sequence)
        else:
            sequence = [tuple(row[2] for row in same_time) for _, same_time in groupby(group, key=lambda row: row[1])]
            verdict = order_verdict(tpl, (tuple(sorted(block)) for block in sequence))
        bad = verdict == "always_violated"
        if verdict == "order_dependent":
            if timed:
                events = [{"_ts_sec": ts, "concept:name": side} for ts, side in sequence]
                bad = checker._check_single_trace(events, simple, True).state == "Violated"
            else:
                state = _init(tpl)
                for block in sequence:
                    for symbol in block:
                        state = _step(tpl, state, *symbol)
                bad = not _accept(tpl, state)
        if bad:
            violated.add(cid)
        else:
            violated.discard(cid)
        counts[verdict] += 1
    counts[empty] += len(case_ids) - sum(counts.values())
    return {k: counts[k] for k in ("always_violated", "order_dependent", "always_satisfied")}, violated
