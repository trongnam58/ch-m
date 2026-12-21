"""Offline diagnostic of archived policy QA and simulated BPIC dev disclosures.

Outputs contain aggregates and synthetic examples only. No run of the reserved cohort.
"""

import csv
import json
import sqlite3
from collections import Counter
from contextlib import closing
from dataclasses import replace
from unittest.mock import patch

from v5 import graph
from v52.release import load
from v55.policy import assess
from v60.policy import Grant
from v62.questions import node
from v63.engine import Plan, execute, roots, symbolic
from v64.parser import normalize
from v80 import explain
from v80.core import Case
from v80.test_explain import fixture
from v81.assistant import ask
from v83.integration import evaluate_case


def require(ok, message):
    if not ok:
        raise ValueError(message)


def relational(db, text, raw):
    """Read at most four distinct adjacency rows; same plan and answer engine as v6.4."""
    plan = Plan.parse(text, raw)
    if plan is None:
        return execute((), None, {})
    start = roots(text)
    wanted = list(dict.fromkeys(start))
    # All two-step programs in this grammar are RR or RM.
    for root, path in zip(start, plan.paths(), strict=True):
        if len(path) == 2:
            require(path in ("RR", "RM"), "Unexpected plan")
            for (target,) in db.execute(
                "SELECT b FROM edge WHERE a=? AND op='R' ORDER BY b", (root,)
            ):
                if target not in wanted:
                    wanted.append(target)
    docs = {}
    for source in wanted[:4]:
        if db.execute("SELECT 1 FROM clause WHERE id=?", (source,)).fetchone():
            record = {}
            for op, target in db.execute(
                "SELECT op,b FROM edge WHERE a=? ORDER BY op,b", (source,)
            ):
                record.setdefault(op, []).append(target)
            docs[source] = record
    return execute(start, plan, docs)


def qa():
    policy = graph.sources()[1]["policy"]
    table = graph.ROOT / "research/iciit2027/v64/answers.csv"
    with table.open(encoding="utf-8-sig") as stream:
        items = [
            r
            for r in csv.DictReader(stream)
            if r["arm"] == "v64" and r["supported"] == "1" and r["split"] == "new"
        ]
    require(
        len({r["id"] for r in items}) == len(items) == 96, "Unexpected supported bank"
    )
    results = {}
    with closing(sqlite3.connect(":memory:")) as db:
        db.execute("CREATE TABLE clause(id TEXT PRIMARY KEY)")
        db.execute("CREATE TABLE edge(a TEXT, op TEXT, b TEXT, PRIMARY KEY(a,op,b))")
        db.executemany(
            "INSERT INTO clause VALUES(?)",
            [
                (node(n["id"]),)
                for n in policy["nodes"]
                if not n["id"].startswith("Concept:")
            ],
        )
        ops = {"REFERS_TO": "R", "MENTIONS": "M"}
        db.executemany(
            "INSERT OR IGNORE INTO edge VALUES(?,?,?)",
            [
                (node(e["source"]), ops[e["type"]], node(e["target"]))
                for e in policy["edges"]
                if e["type"] in ops
            ],
        )
        for row in items:
            text = normalize(row["text"])
            plan = row["prediction"]
            raw = (
                {}
                if plan == "invalid"
                else dict(
                    zip(("left", "right", "join", "form"), plan.split(), strict=True)
                )
            )
            by_graph = symbolic(text, raw)
            flat = symbolic(text, raw, "lookup")
            sql = relational(db, text, raw)

            # Only now read labels and the archived score.
            def match(proof, row=row):
                return int(
                    proof.answer == row["gold_answer"]
                    and "|".join(proof.sources) == row["gold_sources"]
                )

            require(
                (match(by_graph), match(flat))
                == (int(row["joint"]), int(row["lookup"])),
                "Archived score drift",
            )
            paths = set(row["gold"].split()[:2]) & {"RR", "RM"}
            require(len(paths) <= 1, "Overlapping categories")
            group = next(iter(paths), "single_step")
            for key in (group, "all"):
                stat = results.setdefault(key, Counter())
                stat.update(
                    n=1,
                    graph=match(by_graph),
                    lookup=match(flat),
                    sql=match(sql),
                    different_proofs=int(by_graph != sql),
                )
    return results


def synthetic():
    case, g = fixture()
    rows = [dict(e.values) for e in case.graph.events]
    limited = replace(g, events=g.events - {"call"})
    variants = {
        "operator": replace(g, role="operator", purpose="status"),
        "reviewer": replace(g, role="reviewer", purpose="reconcile"),
        "auditor": g,
        "missing_call_permission": limited,
        "other_case": replace(g, case="another"),
        "other_purpose": replace(g, purpose="status"),
        "revoked": replace(g, revoked=True),
        "unassigned": replace(g, assigned=False),
        "auditor_acted": replace(g, acted=True),
    }
    statuses = {}
    for name, grant in variants.items():
        packet = explain.project(case, "R12", grant)
        exact = ask(case, grant, "Xem đầy đủ bằng chứng R12", None)
        statuses[name] = [packet["kind"], exact["kind"]]
        expected = (
            "exact"
            if name == "auditor"
            else "status"
            if name in {"operator", "reviewer", "missing_call_permission"}
            else "withheld"
        )
        require(
            statuses[name] == [expected, "exact" if name == "auditor" else "withheld"],
            "Recipient policy drift",
        )
        for p in (packet, exact):
            require(("evidence" in p) == (expected == "exact"), "Unexpected release")
            for path in p.get("evidence", []):
                require(
                    all(set(e) == {"ref", "activity"} for e in path),
                    "Unexpected evidence fields",
                )
    twin = Case([r for r in rows if r["EventID"] != "call"])
    require(
        [dict(e.values) for e in case.allowed(limited)]
        == [dict(e.values) for e in twin.allowed(limited)],
        "Different allowed events",
    )
    state_pair = [explain.project(c, "R12", limited)["status"] for c in (case, twin)]
    change_actor = Case([r | {"org:resource": "synthetic_alternative"} for r in rows])
    return {
        "views_v80_and_v81_exact_request": statuses,
        "same_visible_rows_status": state_pair,
        "fixed_grant_same_after_actor_change": explain.project(case, "R12", g)
        == explain.project(change_actor, "R12", g),
        "minimum_more_events": explain.release_plan(case, "R12", limited)["minimum"],
    }


def dev():
    logs, _ = load("dev", False)
    codes = list(graph.catalog())
    context = {code: explain.policy_context(code) for code in codes}
    originals = {}
    access = Counter()
    changed = Counter()
    same_status_without_path = Counter()
    for cid, rows in sorted(logs.items()):
        originals[cid] = evaluate_case(rows)["rules"]
        case = Case(rows)
        # Same simulated event visibility as v80.evaluation.evaluate_case.
        allowed = frozenset(
            e.eid
            for e in case.graph.events
            if e.eid and int(graph.key("v80-scope", cid, e.eid), 16) % 2 == 0
        )
        grant = Grant(cid, "auditor", "audit", True, False, False, allowed)
        subset = [r for r in rows if r.get("EventID") in allowed]
        partial = assess(subset)["decisions"] if subset else {}
        access["empty_subsets"] += int(not subset)
        for code, entry in originals[cid].items():
            state = entry["decision"]
            p = explain.project(case, code, grant)
            require(p["status"] == state, "Publication changed status")
            access["pairs"] += 1
            if code in partial:
                access["comparable"] += 1
                access["different_after_recheck"] += int(partial[code] != state)
                access["new_satisfied_after_recheck"] += int(
                    partial[code] == "SATISFIED" and state != "SATISFIED"
                )
                access["lost_satisfied_after_recheck"] += int(
                    partial[code] != "SATISFIED" and state == "SATISFIED"
                )
                if partial[code] == state == "SATISFIED":
                    access["retained_satisfied"] += 1
                    if p["kind"] != "exact":
                        same_status_without_path[code] += 1
            if state in {"SATISFIED", "VIOLATION"}:
                access["binary"] += 1
                access["exact"] += int(p["kind"] == "exact")
                plan = explain.release_plan(case, code, grant)
                access["one_more"] += int(plan.get("minimum") == 1)
    config, legal = graph.sources()
    policy = legal["policy"]
    filtered = [e for e in policy["edges"] if e["type"] != "REFERS_TO"]
    new_legal = legal | {"policy": policy | {"edges": filtered}}
    # Only substitute the policy view in this process. Keep rule definitions, log
    # and all documents fixed. No release lock, manifest or source file changes.
    with patch.object(graph, "sources", return_value=(config, new_legal)):
        graph.catalog.cache_clear()
        explain.catalog.cache_clear()
        try:
            after = {k: explain.policy_context(k) for k in codes}
            require(
                not any(x["references"] for x in after.values()),
                "Reference edges not removed",
            )
            for cid, rows in sorted(logs.items()):
                replay = evaluate_case(rows)["rules"]
                for code, item in originals[cid].items():
                    for field in (
                        "decision",
                        "screen",
                        "technical_certificate",
                        "proof",
                    ):
                        changed[field] += int(item[field] != replay[code][field])
        finally:
            graph.catalog.cache_clear()
            explain.catalog.cache_clear()
    require(
        context == {c: explain.policy_context(c) for c in codes},
        "Original view not restored",
    )
    return {
        "cases": len(logs),
        "access": access,
        "retained_satisfied_without_full_authorized_path": same_status_without_path,
        "reference_edges": len(policy["edges"]) - len(filtered),
        "rules_with_direct_refs": sum(bool(x["references"]) for x in context.values()),
        "policy_contexts_changed": sum(context[k] != after[k] for k in codes),
        "technical_changes_without_refs": changed,
    }


if __name__ == "__main__":
    print(
        json.dumps(
            {"v64": qa(), "fixture": synthetic(), "dev": dev()},
            sort_keys=True,
            indent=2,
        )
    )
