"""Pinned upstream trace classifier, local MiniLM ranking and seven blind controls."""

import sys
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from tempfile import TemporaryDirectory
from types import ModuleType

import pandas as pd

from src.kg import loan_encoder
from src.loan_v3 import common

from . import CODES, PLAN, engine
from . import model as m

DEFAULT = common.ROOT / "scratch/compare_1310a41_v37/upstream"
NAMESPACE = "_pinned_bp17_1310a41"


def read_upstream(folder):
    hierarchy = {
        "constraint_ast.py": "src/mde",
        "benchmark_rules_30.json": "data/processed",
    }
    files = {}
    for name, digest in PLAN["github"]["files"].items():
        p = folder / name
        if not p.is_file():
            p = folder / hierarchy.get(name, "src/evaluation") / name
        data = p.read_bytes().replace(b"\r\n", b"\n").strip()
        if sha256(data).hexdigest() != digest:
            raise ValueError(f"Upstream fingerprint mismatch {name}")
        files[name] = data
    return files


def upstream(folder=DEFAULT):
    """Import only the three verified modules from a private temporary directory."""
    files = read_upstream(Path(folder))
    with TemporaryDirectory() as d:
        target = Path(d)
        package = ModuleType(NAMESPACE)
        package.__path__ = [d]
        sys.modules[NAMESPACE] = package
        modules = {}
        for name in ("constraint_ast", "justification_tree", "trace_safety_classifier"):
            p = target / (name + ".py")
            p.write_bytes(files[p.name])
            spec = spec_from_file_location(NAMESPACE + "." + name, p)
            module = module_from_spec(spec)
            sys.modules[spec.name] = module
            spec.loader.exec_module(module)
            modules[name] = module
    import json

    gold = {r["rule_id"]: r for r in json.loads(files["benchmark_rules_30.json"])}
    asts = {}
    for k, rule in m.CONTRACTS.items():
        x = gold[k]
        if (
            x["template"],
            x["act_a"],
            x["act_b"],
            x["time_max"],
            x["article_id"].replace("Article ", "Art"),
        ) != (rule.template, rule.a, rule.b, rule.days, rule.clause) or (
            x["attr"],
            x["op"],
            x["val"],
        ) != (rule.guard or (None, None, None)):
            raise ValueError("Upstream rule drift")
        asts[k] = modules["constraint_ast"].DeclareConstraintAST(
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

    def github(events):
        frame = pd.DataFrame([e.raw() for e in events])
        raw = {
            k: modules["trace_safety_classifier"].evaluate_trace_safety_and_status(
                frame, asts[k], True, ""
            )
            for k in CODES
        }
        return {
            k: {
                "status": {
                    "ENTAILED": "SATISFIED",
                    "CONTRADICTED": "VIOLATION",
                    "BASELESS": "UNKNOWN",
                }[v["label"]],
                "reason": v["reason_type"],
                "details": v["details"],
            }
            for k, v in raw.items()
        }

    return github


VOCAB = (
    m.CREATE,
    m.CREATED,
    m.SENT,
    m.ONLINE,
    m.ACCEPT,
    m.CANCEL,
    "O_Returned",
    "O_Refused",
)


def similarities(encoder):
    rows = loan_encoder.rank(encoder, {k: k[2:] for k in VOCAB}, list(VOCAB))
    return {k: {x["activity"]: x["cosine"] for x in vals} for k, vals in rows.items()}


def ranked(rows, semantic=None):
    """Independent of gold. Order possible creation documents only for orphan events."""
    out = {}
    for e in rows:
        if e.act not in VOCAB or e.act == m.CREATE or e.offer or e.time is None:
            continue
        docs = [
            d
            for d in rows
            if d.act == m.CREATE
            and d.eid
            and d.life == "complete"
            and d.time is not None
            and d.time < e.time
        ]

        def priority(d, e=e):
            history = [
                t
                for t in rows
                if t.act in VOCAB
                and t.owner == d.eid
                and t.life == "complete"
                and t.time is not None
                and t.time < e.time
            ]
            score = (
                semantic[e.act][max(history, key=m.chronological).act]
                if semantic
                else 0
            )
            return (-score, -d.time, d.eid)

        out[e.pos] = [d.eid for d in sorted(docs, key=priority)]
    return out


def methods(github, semantic):
    def scope(rows, neural):
        proof = engine.object_panel(rows)
        return proof, ranked(rows, semantic if neural else None)

    return {
        "B1": lambda rows: (github(rows), {}),
        "B2": lambda rows: (engine.sql_panel(rows, False), {}),
        "B3": lambda rows: (engine.flat_panel(rows), {}),
        "B4": lambda rows: (engine.sql_panel(rows, True), {}),
        "B5": lambda rows: (engine.application_graph(rows), {}),
        "B6": lambda rows: scope(rows, False),
        "B7": lambda rows: scope(rows, True),
    }
