"""Replay only dev perturbations from the frozen reference. Never train on them."""

import json
from collections import Counter

from ..graph import CHANNELS, DEV, DEV_SHA, ROOT, Graph, sha
from ..probes import diagnostics
from ..reconciliation import reconcile
from ..symbolic import evaluate

LEDGER = "47113d9f5d58a74f85d48ff7380a0bfb801c97d16f6a8a5812c96cc466ff67c5"


def stress():
    from src.loan_v3 import common as c
    from v40.provenance import trace
    from v401 import benchmark as prior
    from v401 import release, workflow

    release.check("f521b7407ece08bf5d298d734ee077a2783302480982f915df88163cdeaad41a")
    raw = (ROOT / "results/loan/workflow_v401/dev/ledger.jsonl").read_bytes()
    if sha(raw) != LEDGER:
        raise ValueError("Historical ledger changed")
    ledger, scenarios = {}, []
    for row in map(json.loads, raw.splitlines()):
        if "scenario" in row:
            scenarios.append(row)
        else:
            ledger[row["view"]] = row
    logs = {
        c.key(cid): (cid, rows)
        for cid, rows in workflow.prior.read(DEV, DEV_SHA).items()
    }
    counts = Counter()
    diff = Counter()
    causes = Counter()
    newly_decided = Counter()
    disagreements = Counter()
    seen = set()
    for scenario in scenarios:
        name = scenario["scenario"]
        fault = name.split("/")[0]
        seed = int(name.split("/")[-1]) if fault != "clean" else 0
        for token, uid, mask in scenario["selection"]:
            if uid in seen:
                continue
            cid, rows = logs[token]
            view = prior.mutate(rows, fault, dict(mask), seed)
            if uid != c.key(cid, trace(view)):
                raise ValueError("Perturbation drift")
            seen.add(uid)
            ref = ledger[uid]
            g = Graph.build(
                [{k: v for k, v in e.items() if k != "_position"} for e in view], uid
            )
            blocked, ledger_items = reconcile(g, None)
            panel = evaluate(g, blocked=blocked)
            for arm, scope in (
                ("trace", "status"),
                ("observed", "observed"),
                ("strict", "supported"),
            ):
                for code, item in panel.items():
                    counts[arm] += 1
                    old = ref["predictions"][arm][code]
                    if old != item[scope]:
                        diff["/".join((arm, code, old, item[scope]))] += 1
                        if item[scope] in {"SATISFIED", "VIOLATION"}:
                            newly_decided["/".join((arm, code, old, item[scope]))] += 1
                        if (
                            any(a.get("quarantined") for a in item["anchors"])
                            and item[scope] == "CONFLICT"
                            and arm != "trace"
                        ):
                            affected = {
                                a["owner"]
                                for a in item["anchors"]
                                if a.get("quarantined")
                            }
                            reasons = sorted(
                                {
                                    d["reason"]
                                    for d in ledger_items
                                    if d["owner"] in affected
                                }
                            )
                            causes[
                                fault + "/quarantined/" + ("|".join(reasons) or "event")
                            ] += 1
                        elif (
                            arm == "observed"
                            and code in ("R11", "R22")
                            and old == "SATISFIED"
                            and item[scope] == "UNKNOWN"
                            and any(
                                a["requires_link_check"] and g.warning(a["owner"])
                                for a in item["anchors"]
                            )
                        ):
                            causes[fault + "/ambiguous_offer"] += 1
                        elif (
                            code in ("R03", "R14", "R17", "R19")
                            and item[scope] == "UNKNOWN"
                            and any(a["requires_link_check"] for a in item["anchors"])
                        ):
                            causes[fault + "/unverified_path"] += 1
                        else:
                            disagreements[
                                "/".join((fault, arm, code, old, item[scope]))
                            ] += 1
            for code, d in diagnostics(g, CHANNELS[0]).items():
                counts["traps"] += 1
                old = ref["probes"][code]
                if old != d["decision"]:
                    diff["/".join(("traps", code, old, d["decision"]))] += 1
    if seen != set(ledger) or len(scenarios) != 136:
        raise ValueError("Incomplete replay")
    return {
        "scenarios": len(scenarios),
        "views": len(seen),
        "reference": LEDGER,
        "counts": dict(counts),
        "differences": dict(diff.most_common()),
        "causes": dict(causes),
        "unexplained": sum(diff.values()) - sum(causes.values()),
        "different_judgments": sum(diff.values()),
        "new_claims": dict(newly_decided),
        "inspect": dict(disagreements),
    }
