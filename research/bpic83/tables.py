"""Publication tables. CSV fields with undefined denominators stay empty."""

import csv
from collections import Counter
from itertools import chain

from v83.benchmark import ARMS


def csv_file(path, rows):
    rows = list(rows)
    columns = list(dict.fromkeys(chain.from_iterable(row.keys() for row in rows)))
    if not columns:
        raise ValueError(f"Empty table {path.name}")
    with path.open("x", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, columns)
        w.writeheader()
        w.writerows(rows)


def performance(id_fields, group):
    for method in ARMS:
        score = group["methods"][method]
        for k in ("tp", "fp", "fn"):
            if score[k] < 0:
                raise ValueError("Negative count")
        if score["tp"] + score["fn"] != group["positives"]:
            raise ValueError("Positive denominator drift")
        yield {
            **id_fields,
            "method": method,
            "pairs": group["pairs"],
            "determinate": group["determinate"],
            "positives": group["positives"],
            **score,
        }


def ablations(s):
    for scope in ("common", "extended"):
        for exclude in ((), ("R12",), ("R15",), ("R12", "R15")):
            for method in ARMS:
                rows = s["strata"]["by_rule"][scope]
                counts = Counter()
                for code, block in rows.items():
                    if code not in exclude:
                        counts.update(
                            {k: block["methods"][method][k] for k in ("tp", "fp", "fn")}
                        )
                tp, fp, fn = (counts[k] for k in ("tp", "fp", "fn"))
                f1 = 2 * tp / (2 * tp + fp + fn) if 2 * tp + fp + fn else None
                if not exclude or scope == "common":
                    ref = (
                        s["sensitivity"]["without_" + "_".join(exclude)]
                        if exclude
                        else s[scope]
                    )
                    if f1 != ref["methods"][method]["f1"]:
                        raise ValueError("Ablation does not match the frozen scorer")
                yield {
                    "scope": scope,
                    "excluded": "+".join(exclude) or "none",
                    "method": method,
                    **counts,
                    "f1": f1,
                }


def ci_record(name, metric, out):
    bounds = out.get("ci95") or out.get("percentile_95") or [None, None]
    return {
        "scope": name,
        "metric": metric,
        "delta": out.get("delta", out.get("difference")),
        "ci95_low": bounds[0],
        "ci95_high": bounds[1],
        "valid_draws": out.get("valid_draws"),
        **{k: out.get(k) for k in ("applications", "draws", "seed", "gain", "loss")},
    }


def intervals(s, edges):
    for name, section in s["bootstrap"].items():
        for metric, entry in section["delta_f1"].items():
            yield ci_record(
                name,
                metric,
                {**entry, **{k: section[k] for k in ("draws", "seed", "applications")}},
            )
    for name, group in edges["groups"].items():
        for metric in (
            "mlp_minus_recent",
            "mlp_minus_last_activity",
            "mlp_minus_min_degree",
        ):
            yield ci_record(name, metric, group[metric] or {})
    for mode, rates in edges["sensitivity"].items():
        for rate, groups in rates.items():
            for partition, g in groups.items():
                for metric in ("avoided_wrong_per_query", "deferred_correct_per_query"):
                    yield ci_record(
                        f"{mode}/{rate}/{partition}", metric, g[metric] or {}
                    )


def link_results(group, scope):
    for method, arm in group["arms"].items():
        if sum(arm[k] for k in ("correct", "wrong", "abstain")) != group["queries"]:
            raise ValueError("Unpaired edge trial")
        attribution = group["issued"].get(method, {})
        yield {
            **scope,
            "method": method,
            "applications": group["applications"],
            "queries": group["queries"],
            "ambiguous": group["ambiguous"],
            "singleton": group["singleton"],
            "target_rejected": group["target_rejected"],
            **arm,
            **{
                f"{src}_{outcome}": v
                for src, d in attribution.items()
                for outcome, v in d.items()
            },
        }


def loss_totals(edges):
    """Only add visits across rates. Never add the number of distinct cases."""
    for mode, rates in edges["sensitivity"].items():
        for label in ("all", "absent", "retained"):
            for method in ("v82", "possible_orphan", "any_orphan"):
                counts = {
                    k: sum(g[label]["arms"][method][k] for g in rates.values())
                    for k in ("correct", "wrong", "abstain")
                }
                n = sum(counts.values())
                returned = n - counts["abstain"]
                yield {
                    "mode": mode,
                    "partition": label,
                    "method": method,
                    "visits": n,
                    **counts,
                    "coverage": returned / n if n else None,
                    "error_given_return": counts["wrong"] / returned
                    if returned
                    else None,
                }


def export_tables(out, data):
    s, e, b = data["stress"], data["edges"], data["summary"]

    def table(name, items):
        csv_file(out / (name + ".csv"), items)

    table(
        "screening",
        (
            {**row, "applications": s[k]["applications"], "visits": s[k]["case_visits"]}
            for k in ("clean", "common", "extended")
            for row in performance({"scope": k}, s[k])
        ),
    )
    table(
        "sensitivity",
        (
            row
            for section in ("families", "sensitivity", "leave_one_out")
            for k, g in s[section].items()
            for row in performance({"analysis": section, "group": k}, g)
        ),
    )
    table(
        "noise",
        (
            {
                **row,
                "visits": g["visits"],
                "applications": g["applications"],
                "no_visible_events": g["no_visible_events"],
            }
            for k, rates in s["strata"]["rates"].items()
            for rate, g in rates.items()
            for row in performance({"scope": k, "rate_percent": rate}, g)
        ),
    )
    table(
        "rules",
        (
            row
            for k, groups in s["strata"]["by_rule"].items()
            for code, g in groups.items()
            for row in performance({"scope": k, "rule": code}, g)
        ),
    )
    table("ablations", ablations(s))
    table("intervals", intervals(s, e))
    table(
        "ranking",
        (
            row
            for name, g in e["groups"].items()
            for row in link_results(g, {"group": name})
        ),
    )
    table(
        "missing_links",
        (
            row
            for name, rates in e["sensitivity"].items()
            for rate, parts in rates.items()
            for part, g in parts.items()
            for row in link_results(
                g, {"mode": name, "rate_percent": rate, "partition": part}
            )
        ),
    )
    table("loss_totals", loss_totals(e))
    table("review", ({"rule": rule, **v} for rule, v in b["rules"].items()))
    table(
        "budgets",
        (
            {"schedule": arm, **record}
            for arm, rows in b["budgets"].items()
            for record in rows
        ),
    )
    table(
        "sql_audit", ({"rule": k, **v} for k, v in data["sql_audit"]["by_rule"].items())
    )
