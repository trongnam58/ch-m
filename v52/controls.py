"""Run fixed rule definitions on the same visible events. No reference labels here."""

import json
import sqlite3
import sys
from collections import Counter

import pandas as pd

from v5 import neural
from v5.graph import (
    ACT,
    CREATE,
    DAY,
    LIFE,
    TIME,
    Graph,
    catalog,
    identifier,
    key,
    scalar,
)
from v5.pipeline import run
from v38 import comparators
from v401 import CODES

ARMS = (
    "github",
    "sql_flat",
    "sql_object",
    "kg_trace",
    "kg_observed",
    "kg_symbolic",
    "kg_neuro_symbolic",
)
YES, NO, UNK, OFF = "SATISFIED", "VIOLATION", "UNKNOWN", "INACTIVE"


def github():
    """The upstream classifier receives its original AST, with fixed round-trip success."""
    files = comparators.read_upstream(comparators.DEFAULT)
    # The frozen loader imports only hash-checked files in a private package.
    comparators.upstream(comparators.DEFAULT)
    pkg = comparators.NAMESPACE
    ast = sys.modules[pkg + ".constraint_ast"].DeclareConstraintAST
    classifier = sys.modules[
        pkg + ".trace_safety_classifier"
    ].evaluate_trace_safety_and_status
    defs = {r["rule_id"]: r for r in json.loads(files["benchmark_rules_30.json"])}
    asts = {}
    for code in CODES:
        x, r = defs[code], catalog()[code]
        if (
            x["template"],
            x["act_a"],
            x["act_b"],
            x["time_max"],
            x["article_id"].replace("Article ", "Art"),
            x["attr"],
            x["op"],
            x["val"],
        ) != (r.template, r.a, r.b, r.days, r.clause, *(r.guard or (None, None, None))):
            raise ValueError("Upstream rule mismatch " + code)
        asts[code] = ast(
            article_id=x["article_id"],
            template_name=x["template"],
            activation_activity=x["act_a"],
            target_activity=x["act_b"],
            activation_attr=x["attr"],
            activation_op=x["op"],
            activation_val=x["val"],
            time_min=0,
            time_max=x["time_max"],
            time_unit="d",
        )
    mapping = {"ENTAILED": YES, "CONTRADICTED": NO, "BASELESS": UNK}

    def evaluate(rows):
        frame = pd.DataFrame(rows)
        if not frame.empty:
            frame[TIME] = pd.to_datetime(frame[TIME], utc=True, errors="coerce")
        return {
            k: mapping[classifier(frame, a, True, "")["label"]] for k, a in asts.items()
        }

    return evaluate


def timestamp(value):
    dt = pd.to_datetime(value, errors="coerce")
    return None if pd.isna(dt) or dt.tzinfo is None else int(dt.value)


def visible(rows):
    def order(r):
        t = timestamp(r.get(TIME))
        return (
            t is None,
            t or 0,
            str(r.get("EventID")),
            str(r.get(LIFE)),
            str(r.get(ACT)),
        )

    return sorted(
        ({k: v for k, v in row.items() if k != "_position"} for row in rows), key=order
    )


def sql_record(row):
    def numeric(name):
        value = scalar(row.get(name))
        return value if type(value) in (int, float) else None

    act = row[ACT]
    eid = identifier(row.get("EventID"))
    owner = eid if act == CREATE else identifier(row.get("OfferID"))
    selected = scalar(row.get("Selected"))
    return (
        act,
        timestamp(row.get(TIME)),
        eid,
        owner,
        (identifier(row.get(LIFE)) or "").lower(),
        numeric("OfferedAmount"),
        numeric("CreditScore"),
        numeric("NumberOfTerms"),
        selected if type(selected) is bool else None,
        numeric("case:RequestedAmount"),
        numeric("MonthlyCost"),
        identifier(row.get("case:ApplicationType")),
    )


def statement(k, r, scoped):
    """Generate SQL from the frozen 22-rule catalog. Only fixed identifiers enter SQL."""
    if k in ("R20", "R21"):
        col = "requested" if k == "R20" else "cost"
        return (
            f"SELECT CASE WHEN life='complete' THEN {col}>0 END FROM ev WHERE act=?",
            (r.a,),
        )
    if k == "R10":
        return (
            """SELECT CASE WHEN life!='complete' THEN NULL ELSE
            NOT EXISTS(SELECT 1 FROM ev y WHERE y.act IN (?,?) AND y.act!=x.act AND y.life='complete')
            END FROM ev x WHERE act IN (?,?)""",
            (r.a, r.b, r.a, r.b),
        )
    rev = r.template.endswith("Precedence")
    a, b = (r.b, r.a) if rev else (r.a, r.b)
    delta = "x.t-y.t" if rev else "y.t-x.t"
    relation = f"({delta})>0"
    if r.days:
        relation += f" AND ({delta})<={r.days * DAY}"
    if r.template.startswith("Chain"):
        relation += " AND NOT EXISTS(SELECT 1 FROM ev z WHERE z.t>min(x.t,y.t) AND z.t<max(x.t,y.t))"
    source = "ev x"
    activation = "x.act=:a"
    known = "x.t IS NOT NULL AND x.life='complete'"
    if k == "R13":
        activation += " AND (x.kind='Limit raise' OR x.kind IS NULL)"
        known += " AND x.kind IS NOT NULL"
    target = "y.act=:b"
    if k == "R12":
        target += " AND y.life='complete'"
    if scoped:
        if k in {"R04", "R05", "R07", "R09", "R16", "R18"}:
            known += " AND x.owner IS NOT NULL AND (SELECT count(*) FROM ev c WHERE c.act='O_Create Offer' AND c.id=x.owner AND c.life='complete' AND c.t<=x.t)=1"
            target += " AND y.owner=x.owner"
        elif k in {"R06", "R14", "R17", "R19"}:
            use = "p.act='O_Accepted' AND p.life='complete' AND p.t<x.t"
            known += f" AND (SELECT count(*) FROM ev p WHERE {use})=1 AND (SELECT p.owner FROM ev p WHERE {use}) IS NOT NULL"
            target += f" AND y.owner=(SELECT p.owner FROM ev p WHERE {use})"
        elif k in {"R11", "R22"}:
            source += " CROSS JOIN ev c"
            activation += """ AND c.act='O_Create Offer' AND (c.t<=x.t OR c.t IS NULL OR x.t IS NULL)
              AND NOT EXISTS(SELECT 1 FROM ev z WHERE z.owner=c.id AND z.life='complete'
              AND z.act IN ('O_Accepted','O_Refused','O_Cancelled') AND z.t<x.t)"""
            known += " AND c.id IS NOT NULL AND c.t<x.t AND c.life='complete'"
            target += " AND y.owner=c.id"
    guard = {
        "R14": "y.amount>0",
        "R17": "y.score>0",
        "R18": "y.terms>0",
        "R19": "y.chosen=1",
    }.get(k, "1")
    yes = int(not r.template.startswith("Not "))
    return (
        f"""SELECT CASE WHEN NOT coalesce(({known}),0) THEN NULL
      WHEN EXISTS(SELECT 1 FROM ev y WHERE {target} AND {relation} AND y.life='complete' AND {guard}) THEN {yes}
      WHEN EXISTS(SELECT 1 FROM ev y WHERE {target} AND
        (y.t IS NULL OR y.t=x.t OR (({relation}) AND (y.life!='complete' OR ({guard}) IS NULL)))) THEN NULL
      ELSE {1 - yes} END FROM {source} WHERE {activation}""",
        {"a": a, "b": b},
    )


def sql(rows, scoped):
    if not rows:
        return dict.fromkeys(CODES, OFF)
    db = sqlite3.connect(":memory:")
    try:
        db.execute(
            "CREATE TABLE ev(act,t,id,owner,life,amount,score,terms,chosen,requested,cost,kind)"
        )
        db.executemany(
            "INSERT INTO ev VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", map(sql_record, rows)
        )
        out = {}
        for k, r in catalog().items():
            states = {v for (v,) in db.execute(*statement(k, r, scoped))}
            if k == "R20":
                out[k] = YES if 1 in states else UNK if None in states else NO
            else:
                out[k] = (
                    NO
                    if 0 in states
                    else UNK
                    if None in states
                    else YES
                    if states
                    else OFF
                )
        return out
    finally:
        db.close()


def kg(rows, neural_enabled):
    if not rows:
        return None
    graph = Graph.build(rows, key("blind-view"))
    return run(graph, rank=neural.rank if neural_enabled else None)


def infer(data, upstream):
    rows = visible(data)
    predictions = {
        "github": upstream(rows),
        "sql_flat": sql(rows, False),
        "sql_object": sql(rows, True),
    }
    base = kg(rows, False)
    assisted = kg(rows, True)
    cost = Counter()
    if base is None:
        predictions.update({arm: dict.fromkeys(CODES, OFF) for arm in ARMS[3:]})
    else:
        if base["rules"] != assisted["rules"] or assisted["history"]:
            raise ValueError("Unverified proposal affected a verdict")
        for arm, scope in zip(
            ARMS[3:], ("status", "observed", "supported", "supported"), strict=True
        ):
            record = assisted if arm == "kg_neuro_symbolic" else base
            predictions[arm] = {k: record["rules"][k][scope] for k in CODES}
        plan = assisted["review"]
        cost.update(
            joint_cost=plan["joint_cost"],
            independent_cost=plan["independent_cost"],
            documents=len(plan["documents"]),
            requests=len(plan["demands"]),
            suggestions=len(assisted["suggestions"]),
            conflicts=len(assisted["conflicts"]),
        )
    diagnostics = (
        {k: v["decision"] for k, v in assisted["probes"].items()}
        if assisted
        else dict.fromkeys(("R25", "R29", "R30"), UNK)
    )
    return {"predictions": predictions, "cost": dict(cost), "probes": diagnostics}
