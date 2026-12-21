"""Compare risk at increasingly permissive levels on the frozen multi-method ledger."""

from collections import Counter, defaultdict

from .metrics import BINARY, rate


def policies(values):
    trace = values["kg_trace"]
    sql = values["sql_object"]
    gh = values["github"]
    return {
        "three_agree": trace if trace == sql == gh else "UNKNOWN",
        "kg_sql_agree": trace if trace == sql else "UNKNOWN",
        "trace": trace,
        "B5_neural": values["kg_neuro_symbolic"],
    }


def operating_points(legacy, reference):
    import json

    views = {}
    scenarios = []
    with (legacy / "ledger.jsonl").open(encoding="utf8") as stream:
        for line in stream:
            row = json.loads(line)
            if "view" in row:
                v = row["predictions"]
                views[row["view"]] = {
                    k: policies(
                        {
                            m: v[m][k]
                            for m in (
                                "kg_trace",
                                "sql_object",
                                "github",
                                "kg_neuro_symbolic",
                            )
                        }
                    )
                    for k in v["github"]
                }
            else:
                scenarios.append(row)
    result = {}
    for scope in ("clean", "common"):
        counts = defaultdict(Counter)
        for scenario in scenarios:
            if (scenario["scenario"] == "clean") != (scope == "clean"):
                continue
            for cid, uid in scenario["selected"]:
                for rule, choices in views[uid].items():
                    truth = reference[cid][rule]
                    for method, pred in choices.items():
                        c = counts[method]
                        c["pairs"] += 1
                        if truth not in BINARY:
                            c["unscored_claims"] += int(pred in BINARY)
                            continue
                        c["scorable"] += 1
                        c["positives"] += int(truth == "VIOLATION")
                        if pred in BINARY:
                            c["decisions"] += 1
                            c["wrong"] += int(pred != truth)
                            c["false_compliance"] += int(
                                pred == "SATISFIED" and truth == "VIOLATION"
                            )
                            c["tp"] += int(pred == truth == "VIOLATION")
                            c["fp"] += int(pred == "VIOLATION" and truth != "VIOLATION")
        result[scope] = {}
        for method, c in counts.items():
            c["coverage"] = rate(c["decisions"], c["scorable"])
            c["selective_risk"] = rate(c["wrong"], c["decisions"])
            c["fn"] = c["positives"] - c["tp"]
            c["violation_f1"] = rate(2 * c["tp"], c["positives"] + c["tp"] + c["fp"])
            result[scope][method] = dict(c)
    return result
