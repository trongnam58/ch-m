"""Dev-only regression and leave-one-link-out stress test. No official data."""

import json
from collections import Counter

from ..evidence import Register
from ..feedback import bind_reply
from ..graph import CHANNELS, DEV_SHA, ROOT, STAGES, Graph, key, sha
from ..neural import fold
from ..pipeline import changes, run
from ..symbolic import evaluate
from .ranking import benchmark

REFERENCE = "2005d73423c6fe704bfe1cac5d99a1286d2690dc9a978388afb474de80aa729c"


def masks(g):
    if len({e.owner for e in g.events if e.act in STAGES and e.owner}) < 2:
        return
    for target in g.events:
        if target.act not in STAGES or not target.owner or g.issue(target, True):
            continue
        rows = [
            dict(e.values) if e != target else dict(e.values, OfferID=None)
            for e in g.events
        ]
        hidden = Graph.build(rows, key("simulated-mask", g.source, g.case, target.pos))
        if fold(hidden) != fold(g):
            raise ValueError("Mask changed validation fold")
        yield (
            hidden,
            {
                "case": g.case,
                "event": target.eid,
                "field": "OfferID",
                "value": target.owner,
                "document": "simulated-link",
            },
        )


def compare(graphs):
    raw = (ROOT / "results/loan/workflow_v401/dev/records.jsonl").read_bytes()
    if sha(raw) != REFERENCE:
        raise ValueError("Dev baseline changed")
    reference = {
        (r["case"], r["channel"]): r for r in map(json.loads, raw.splitlines())
    }
    stats = Counter(wrong_top1_corrected=0, needs_manual_lookup=0, wrong_top1=0)
    by_code = Counter()
    for g in graphs:
        if g.source != DEV_SHA:
            raise ValueError("Only locked dev is eligible")
        for ch in CHANNELS:
            record = run(g, channel=ch)
            original = record["rules"]
            prior = reference.pop((g.case, ch))
            before = prior["rules"]
            if prior["probes"] != record["probes"]:
                raise ValueError(
                    "Dev probe drift " + str((prior["probes"], record["probes"]))
                )
            stats["diagnostics"] += len(record["probes"])
            if set(before) != set(original) or changes(before, original):
                raise ValueError("Dev scope drift: " + str(changes(before, original)))
            stats["case_rule_channels"] += len(original)
        clean = evaluate(g)
        for hidden, f in masks(g):
            stats["masked_links"] += 1
            plain = run(hidden, rank=None)
            suggested = run(hidden)
            if plain["rules"] != suggested["rules"] or suggested["history"]:
                raise ValueError("Ranking changed verdict")
            proposals = suggested["suggestions"]
            if proposals:
                stats["suggested"] += 1
                stats["wrong_top1"] += int(proposals[0]["offer"] != f["value"])
                stats["truth_in_top2"] += int(
                    any(x["offer"] == f["value"] for x in proposals)
                )
            reg = Register(hidden.source, "SIMULATION", [f])

            # If a register is directly queryable by exact EventID, measure
            # whether lookup alone suffices under the same verification checks.
            from ..pipeline import DirectLookup

            exact = run(hidden, rank=DirectLookup(reg), register=reg)
            stats["direct_lookup_repaired"] += int(bool(exact["history"]))
            auto = run(hidden, register=reg)
            if auto["history"]:
                stats["auto_repaired"] += 1
                if auto["history"][0]["value"] != f["value"]:
                    raise ValueError("Wrong link accepted")
                if proposals[0]["offer"] != f["value"]:
                    stats["wrong_top1_corrected"] += 1
            else:
                stats["needs_manual_lookup"] += 1
            manual = run(
                hidden,
                rank=None,
                register=reg,
                feedback=[
                    bind_reply(
                        dict(f, reviewer="SIMULATION", revision=hidden.revision),
                        hidden.source,
                        reg.issuer,
                        f,
                    )
                ],
            )
            if auto["history"] and changes(manual["rules"], auto["rules"]):
                raise ValueError("Same register must have same effect")
            if exact["history"] and changes(manual["rules"], exact["rules"]):
                raise ValueError("Direct lookup diverged from evidence")
            # A confirmed acceptance edge supplies stronger evidence than the
            # original uncorroborated ID. Count such changes separately.
            for code, d in changes(clean, manual["rules"]).items():
                a, b = d["before"], d["after"]
                if (
                    code not in {"R14", "R17", "R19"}
                    or hidden.one(f["event"]).act != "O_Accepted"
                    or a["status"] != b["status"]
                    or a["observed"] != "UNKNOWN"
                    or b["observed"] != a["status"]
                    or b["supported"] != a["supported"]
                ):
                    raise ValueError("Unexpected scope change after repair")
                stats["new_local_confirmations_with_simulated_register"] += 1
            stats["manual_repaired"] += 1
            altered = changes(clean, plain["rules"])
            stats["changed_pairs_before_repair"] += len(altered)
            by_code.update(altered.keys())
    if reference or stats["case_rule_channels"] != 5500 or not stats["masked_links"]:
        raise ValueError("Incomplete dev sweep")
    return {
        "kind": "dev only, one masked link per trial, simulated external evidence",
        "baseline": REFERENCE,
        "counts": dict(stats),
        "changes_by_rule": dict(by_code),
        "ranking": benchmark(graphs),
    }
