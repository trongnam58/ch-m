"""Offline CAP diagnostics on deadlines, event proxies, discriminating traces and tied timestamps."""

import argparse
import json
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.run_cap_conformance import INTERIM, TIMEZONE, decl_line
from scripts.score_cap import DEFAULT_GOLD, load_gold
from src.evaluation.cap_scoring import compare_ast
from src.evaluation.atomic_json import write_json_atomic
from src.evaluation.order_sensitivity import rule_bounds
from src.evaluation.run_inputs import fingerprint
from src.kg.process_graph_builder import with_composite_activity
from src.mde.constraint_ast import activity_members
from src.symbolic.declare4py_verifier import Declare4Py

CID = "case:concept:name"
ACT = "concept:name"
TS = "time:timestamp"
PAY = "Payment application / Application / "
ENT = "Entitlement application / Main / "
ART32, ART33, ART22 = "R1307:Art32(1)", "R1307:Art33(1)", "R809:Art22(1)"


def contrast_cases(golds):
    """Expected binary violation labels fixed independently of the observed engine results."""
    precedence, declaration, deadline = (golds[k] for k in (ART32, ART33, ART22))
    a, b = ENT + "initialize", ENT + "decide"
    response = dict(article_id="probe", template_name="Response", activation_activity=a, target_activity=b,
                    time_max=1, time_unit="d")
    exclusion = dict(article_id="probe", template_name="Not Co-Existence", activation_activity=a, target_activity=b,
                     activation_attr="date", activation_op="==", activation_val="2016-05-13")
    friday = "2016-05-13T12:00:00+02:00"
    monday = "2016-05-16T12:00:00+02:00"
    trace = [(a, friday), (b, monday)]
    return [
        ("direction", precedence, dict(template_name="Response"),
         [(sorted(activity_members(precedence["activation_activity"]))[0], friday)], {}, [False, True]),
        ("case_guard", declaration, dict(activation_attr=None, activation_op=None, activation_val=None),
         [(declaration["activation_activity"], friday)], {"case:basic payment": False}, [False, True]),
        ("cutoff", deadline, dict(activation_val="year-05-17"),
         [(deadline["activation_activity"], monday)], {"case:year": "2016"}, [True, False]),
        ("calendar", response, dict(time_max=24, time_unit="h"), trace, {}, [False, True]),
        ("guard_side", exclusion, dict(activation_activity=b, target_activity=a), trace, {}, [True, False]),
        ("equivalent_units", {**response, "time_max": 7}, dict(time_max=1, time_unit="w"), trace, {}, [False, False]),
    ]


def sensitivity(events, cases, pred_dir, configs, golds):
    checker = Declare4Py(timezone=TIMEZONE, calendar_periods=True)
    by_case = cases.set_index(CID)
    if not by_case.index.is_unique or set(events[CID]) != set(by_case.index):
        raise ValueError("Case IDs in events and case attributes differ")
    pred_docs = {cfg: json.loads((pred_dir / f"predictions_{cfg}.json").read_text(encoding="utf8"))
                 for cfg in configs}
    if any(d.get("dataset", "cap") != "cap" for d in pred_docs.values()):
        raise ValueError("Use CAP predictions")
    rules = {cfg: {k: p["ast"] for k, p in doc["predictions"].items() if p["outcome"] == "RULE"}
             for cfg, doc in pred_docs.items()}
    frame = events.sort_values([CID, TS], kind="stable").reset_index(drop=True)
    frame["_ts_sec"] = (frame[TS] - pd.Timestamp("1970-01-01", tz="UTC")).dt.total_seconds()
    # Join only case columns actually used by guards.
    attrs = {"case:year", "case:basic payment"}
    for group in rules.values():
        for ast in group.values():
            attrs.update(c["attr"] for c in ast.get("extra_conditions") or [])
            if ast.get("activation_attr"):
                attrs.add(ast["activation_attr"])
    for attr in {a.removeprefix("A.") for a in attrs}:
        col = attr if attr in by_case else "case:" + attr
        if col in by_case:
            frame[col] = frame[CID].map(by_case[col])

    # Independent check of the projected DFA against the normal engine on real cases.
    sample = pd.concat([group.sort_index().sample(min(32, len(group)), random_state=2018)
                        for _, group in by_case.groupby("case:year")])
    sample_ids = set(sample.index)
    reference = Declare4Py(events.loc[events[CID].isin(sample_ids)], cases=sample.reset_index(),
                           timezone=TIMEZONE, calendar_periods=True)
    memo = {}

    def evaluate(ast):
        line = decl_line(ast)
        if line not in memo:
            constraint, = checker.parse_decl_lines([line])
            bounds, observed = rule_bounds(frame, by_case.index, ast, checker, constraint)
            original = {cid for cid, verdict, _ in reference.case_results(constraint) if verdict.state == "Violated"}
            if original != sample_ids.intersection(observed):
                raise AssertionError(f"Case-level engine disagreement on {line}")
            memo[line] = bounds, observed
        return memo[line]

    ties = frame.duplicated([CID, TS], keep=False)
    out = {"cases": len(cases), "events": len(frame), "tied_events": int(ties.sum()),
           "cases_with_ties": int(frame.loc[ties, CID].nunique()), "order": {}, "benchmark": [],
           "proxy_sensitivity": {}, "deadline_by_year": {}}
    for cfg, group in {"gold": golds, **rules}.items():
        records = {}
        for nid, ast in group.items():
            bounds, observed = evaluate(ast)
            records[nid] = {"line": decl_line(ast), **bounds, "observed_violated": len(observed)}
        out["order"][cfg] = records
        print(f"{cfg}: {len(records)} rules", flush=True)

    for name, ast, changes, trace, shared, expected in contrast_cases(golds):
        other = {**ast, **changes}
        events_witness = [{"concept:name": activity, "_ts_sec": pd.Timestamp(ts).timestamp(), "_case": shared}
                          for activity, ts in trace]
        def witness_bad(rule):
            constraint, = checker.parse_decl_lines([decl_line(rule)])
            return checker._check_single_trace(events_witness, constraint, True).state == "Violated"
        actual = [witness_bad(ast), witness_bad(other)]
        if actual != expected:
            raise ValueError(f"Witness {name}: expected {expected}, got {actual}")
        _, a = evaluate(ast)
        _, b = evaluate(other)
        out["benchmark"].append({"id": name, "source": ast["article_id"], "reference": ast, "variant": other,
                                 "events": trace, "case_attributes": shared, "expected_violated": expected,
                                 "engine_violated": actual, "structural_class": compare_ast(other, ast),
                                 "log_disagreements": len(a ^ b), "log_cases": len(cases)})

    scenarios = [(ART32, "target_activity", PAY + "finish payment"),
                 (ART33, "activation_activity", PAY + "mail valid"),
                 (ART22, "activation_activity", ENT + "insert document")]
    for nid, key, value in scenarios:
        ast = golds[nid]
        _, base = evaluate(ast)
        _, alternative = evaluate({**ast, key: value})
        with_base = set(frame.loc[frame[ACT].isin(activity_members(ast[key])), CID])
        with_alt = set(frame.loc[frame[ACT] == value, CID])
        out["proxy_sensitivity"][nid] = {"field": key, "alternative": value, "by_year": {
            str(year): {"cases": len(year_cases), "with_base_event": len(with_base.intersection(year_cases.index)),
                        "with_alternative_event": len(with_alt.intersection(year_cases.index)),
                        "base_only": len(base.difference(alternative).intersection(year_cases.index)),
                        "alternative_only": len(alternative.difference(base).intersection(year_cases.index)),
                        "both": len((base & alternative).intersection(year_cases.index))}
            for year, year_cases in by_case.groupby("case:year")}}
    for year, year_cases in by_case.groupby("case:year"):
        latest = frame.loc[(frame[ACT] == golds[ART22]["activation_activity"]) & frame[CID].isin(year_cases.index)
                           ].groupby(CID)[TS].max().dt.tz_convert(TIMEZONE).dt.date
        out["deadline_by_year"][str(year)] = {"cases": len(year_cases), "with_proxy": len(latest),
            **{day: int((latest > pd.Timestamp(f"{year}-{day}").date()).sum()) for day in ("05-15", "05-17", "06-15")}}

    # Probe stricter order semantics using the same activities as the precedence gold.
    out["order_probes"] = {}
    for template in ("Alternate Precedence", "Chain Precedence"):
        ast = {**golds[ART32], "template_name": template}
        bounds, observed = evaluate(ast)
        out["order_probes"][template] = {"line": decl_line(ast), **bounds, "observed_violated": len(observed)}
    # Data-derived positive control: select the most frequent tied block with two
    # distinct activities, independent of their verdicts, with lexical tie-breaking.
    signatures = frame.loc[ties].groupby([CID, TS])[ACT].agg(lambda s: tuple(sorted(set(s))))
    pairs = signatures[signatures.map(len) == 2].value_counts()
    out["tied_blocks"] = len(signatures)
    out["tied_blocks_multiple_activities"] = int((signatures.map(len) > 1).sum())
    if not pairs.empty:
        pair = min(pairs[pairs == pairs.max()].index)
        ast = dict(article_id="probe", template_name="Precedence", activation_activity=pair[0], target_activity=pair[1])
        bounds, observed = evaluate(ast)
        out["order_probes"]["frequent_tied_pair"] = {"line": decl_line(ast), "blocks": int(pairs.max()),
                                                     **bounds, "observed_violated": len(observed)}
    out["engine_crosscheck"] = {"sample_cases": len(sample), "random_state": 2018, "unique_lines": len(memo),
                                "case_rule_comparisons": len(sample) * len(memo), "disagreements": 0}
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pred-dir", type=Path, default=ROOT / "results/cap_official")
    parser.add_argument("--configs", nargs="+", default=["X", "Y"])
    parser.add_argument("--out", type=Path, default=ROOT / "results/cap_audit/sensitivity.json")
    args = parser.parse_args()
    inputs = {"gold": DEFAULT_GOLD, "events": INTERIM / "bpic2018_events.parquet",
              "cases": INTERIM / "bpic2018_cases.parquet",
              **{cfg: args.pred_dir / f"predictions_{cfg}.json" for cfg in args.configs}}
    digests = fingerprint(inputs)
    clauses = load_gold(DEFAULT_GOLD, False)["clauses"]
    golds = {}
    for nid, clause in clauses.items():
        if clause["kind"] == "positive":
            ast, = clause["gold"]  # this study uses the published three single-reference CAP labels
            golds[nid] = ast
    events = with_composite_activity(pd.read_parquet(inputs["events"]))
    result = sensitivity(events, pd.read_parquet(inputs["cases"]), args.pred_dir, args.configs, golds)
    if digests != fingerprint(inputs):
        raise RuntimeError("Inputs changed during the analysis")
    if not write_json_atomic(args.out, {"input_sha256": digests, **result}, indent=2):
        raise OSError(f"Could not replace {args.out}")
    print(args.out)


if __name__ == "__main__":
    main()
