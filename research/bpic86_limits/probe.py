"""Exploratory, conditional predictions. No operator records are updated."""

import json
from collections import Counter, defaultdict
from pathlib import Path

from v5.graph import ACCEPT, CREATE, LINKABLE, ONLINE, PENDING, SENT, check_link, key
from v5.symbolic import close_in_time, guard
from v55 import engine, policy
from v80.core import Case
from v83 import benchmark, release
from v85 import baseline, controls

BINARY = {policy.NO, policy.YES}
LOCAL = ("R05", "R07", "R09", "R16")


def unique_send(g, owner):
    sends = [e for e in g.offers.get(owner, ()) if e.act in (SENT, ONLINE)]
    if len(sends) != 1 or not policy.valid_dispatch(g, sends[0]):
        return None
    return sends[0]


def clean_links(g):
    return all(
        not g.issue(e, True) and not check_link(g, e, e.owner, confirm=True)
        for e in g.events
        if e.act in LINKABLE
    ) and all(not g.issue(e) for e in g.members(CREATE))


def conditional(case, *, either=False):
    """Evaluate assumptions on the visible KG only, without labels or fault metadata."""
    g = case.graph
    pending = case.record["pending"]
    out = {}
    if not clean_links(g):
        return out
    for code in LOCAL:
        item = pending.get(code)
        if not item or item["state"] != policy.UNK or not item["trace_flag"]:
            continue
        rule = g.rules[code]
        reverse = rule.template.endswith("Precedence")
        for trigger in g.members(rule.b if reverse else rule.a):
            s = unique_send(g, trigger.owner)
            if not s or g.issue(trigger, True):
                continue
            if (reverse and s.time >= trigger.time) or (
                not reverse and s.time <= trigger.time
            ):
                continue
            channel = s.act == ONLINE and not either
            late = code == "R16" and not close_in_time(s, trigger, rule)
            if channel or late:
                out[code] = (policy.NO, "late" if late else "channel")
                break

    item = pending.get("R15")
    if item and item["state"] == policy.UNK and item["trace_flag"]:
        rule = g.rules["R15"]
        for cancel in g.members(rule.b):
            if g.issue(cancel):
                continue
            offers = [e for e in g.members(CREATE) if e.time < cancel.time]
            sends = [unique_send(g, o.eid) for o in offers]
            if sends and all(
                s
                and s.time < cancel.time
                and (
                    (s.act == ONLINE and not either)
                    or not close_in_time(s, cancel, rule)
                )
                for s in sends
            ):
                out["R15"] = (policy.NO, "inventory_and_send")
                break

    item = pending.get("R14")
    if (
        item
        and item["state"] == policy.UNK
        and any(t["source"] == "link_register" for t in item["tasks"])
    ) and len(g.members(PENDING)) == len(g.members(ACCEPT)) == 1:
        accept, terminal = g.members(ACCEPT)[0], g.members(PENDING)[0]
        if not g.issue(terminal) and accept.time < terminal.time:
            candidates = [o for o in g.members(CREATE) if o.time < accept.time]
            if candidates and all(guard(o, g.rules["R14"]) is True for o in candidates):
                out["R14"] = (policy.YES, "all_candidates")
    return out


def infer(rows):
    if not rows:
        return {}, {}, {}
    case = Case(rows)
    return case.record["decisions"], conditional(case), conditional(case, either=True)


def count(out, truth, decisions, extra, either):
    for code, label in truth.items():
        state = decisions.get(code)
        if label in BINARY:
            out["scorable"] += 1
            if state in BINARY:
                out["base"] += 1
                out["base_errors"] += int(state != label)
        if code not in extra:
            continue
        assert state == policy.UNK
        proposed, reason = extra[code]
        for name in ("all", code, reason, "local" if code in LOCAL else "inventory"):
            if label not in BINARY:
                out[name + "_ungraded"] += 1
                continue
            out[name + "_extra"] += 1
            out[name + "_errors"] += int(proposed != label)
            out[name + "_either_retained"] += int(code in either)
            out[name + "_false_pass"] += int(
                proposed == policy.YES and proposed != label
            )


def run():
    logs, data = baseline.inputs()
    cache = {}
    views = {}
    for name, chosen, _, docs in engine.scenarios(logs, "dev"):
        if docs:
            continue
        assert name not in views
        views[name] = []
        for cid, (uid, rows) in chosen.items():
            if uid not in cache:
                cache[uid] = infer(rows)
            views[name].append((cid, uid))
    assert len(views) == 226
    truth = controls.references(
        release._paths("dev")[1], data["stress"]["audit"]["ledger"]
    )
    assert set(truth) == set(map(key, logs))
    results = defaultdict(Counter)
    for name, group in views.items():
        family = name.split("/")[0]
        main = "common" if family in benchmark.COMMON else "extended"
        for cid, uid in group:
            for target in [family] if family == "clean" else [family, main]:
                count(results[target], truth[cid], *cache[uid])
    assert results["clean"]["base"] == 1029 and results["clean"]["scorable"] == 1708
    assert (
        results["common"]["base"] == 30557 and results["common"]["scorable"] == 106144
    )
    output = {
        "scenarios": len(views),
        "unique_views": len(cache),
        "metrics": dict(results),
    }
    Path(__file__).with_name("conditional.json").write_text(
        json.dumps(output, sort_keys=True, indent=2) + "\n", encoding="utf8"
    )
    for group in ("clean", "common", "extended"):
        print(group, results[group])


if __name__ == "__main__":
    run()
