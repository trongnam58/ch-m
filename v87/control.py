"""Development-only independent checks on the relaxed temporal matching test."""

import sqlite3
from collections import Counter
from contextlib import closing

from research.bpic86_limits import probe, robust, twins
from v5.graph import DAY, SENT
from v40.benchmark import targets
from v55 import policy


def sql_impossible(db, graph, code):
    """Generate feasible edges in SQL and use augmenting paths instead of greedy."""
    rule = graph.rules[code]
    reverse = rule.template.endswith("Precedence")
    activity = rule.b if reverse else rule.a
    events = graph.members(activity)
    owners = {e.owner for e in events}
    if not events or not all(owners) or len(events) != len(owners):
        return False
    db.execute("DELETE FROM points")
    db.executemany(
        "INSERT INTO points VALUES (?,?,?)",
        ((e.uid, e.act, e.time) for e in graph.events if e.act in {activity, SENT}),
    )
    edges = {e.uid: [] for e in events}
    interval = None if rule.days is None else rule.days * DAY
    for a, b in db.execute(
        """
        WITH edge AS (SELECT a.uid AS first, b.uid AS second,
            CASE WHEN ? THEN a.t-b.t ELSE b.t-a.t END AS dt
            FROM points a CROSS JOIN points b WHERE a.act=? AND b.act=?)
        SELECT first,second FROM edge WHERE dt>0 AND (? IS NULL OR dt<=?)
    """,
        (reverse, activity, SENT, interval, interval),
    ):
        edges[a].append(b)
    matched = {}

    def augment(x, seen):
        for y in edges[x]:
            if y in seen:
                continue
            seen.add(y)
            if y not in matched or augment(matched[y], seen):
                matched[y] = x
                return True
        return False

    return not all(augment(x, set()) for x in edges)


def controls(logs, results):
    """Only compare the extra dispatch filter, never attribute the whole workflow to it."""
    counts = Counter()
    with closing(sqlite3.connect(":memory:")) as db:
        db.execute("CREATE TABLE points(uid TEXT,act TEXT,t INTEGER)")
        for cid, r in results.items():
            rows = logs[cid]
            c = r["case"]
            for k in probe.conditional(c).keys() & set(probe.LOCAL):
                sql = sql_impossible(db, c.graph, k)
                if sql != robust.impossible(c.graph, k):
                    raise ValueError("Relational and graph matching disagree")
                counts["matching_checks"] += 1
                counts["matching_rejected"] += int(not sql)
            # Counterfactual twins hide a real completion or resend from the visible KG.
            # Only evaluation receives the extra records.
            local = r["checked"]["proposals"].keys() & set(probe.LOCAL)
            if local:
                expanded = twins.with_added(rows, twins.resend(rows, sorted(local)))
                alt = targets(expanded)
                before = targets(rows)
                counts["resend_checked"] += len(local)
                counts["resend_reversed"] += sum(
                    before[k] == policy.NO and alt[k] == policy.YES for k in local
                )
            if any(
                q.kind == "no_completed_call_since_opening"
                for q in r["checked"]["requests"]
            ):
                expanded = twins.with_added(rows, twins.call(rows))
                counts["call_checked"] += 1
                counts["call_reversed"] += int(
                    targets(rows)["R12"] == policy.NO
                    and targets(expanded)["R12"] == policy.YES
                    and policy.assess(expanded)["decisions"]["R12"] == policy.YES
                )
    return dict(counts)
