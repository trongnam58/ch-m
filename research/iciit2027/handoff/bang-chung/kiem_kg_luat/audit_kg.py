"""Offline diagnostic comparison, no model calls or BPIC evaluation."""

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[5]))
from lawkg import source
from v10 import __main__ as cli
from v10 import bench, correlation, find, study
from v10 import references as ref


def parents():
    docs = find._index()[0]
    return sorted(
        {
            (c.source, c.target)
            for c in ref.all_citations()
            if not c.act
            and c.source in docs
            and c.target in ref.texts()
            and not ref.texts()[c.target]
            and ref.article(c.source) != c.target
        }
    )


def measure():
    edges = parents()
    existing = find._neighbours()
    expanded = {u: set(v) for u, v in existing.items()}
    missing = []
    for u, p in edges:
        targets = set(ref.children(p)) & existing.keys()
        if not (targets & existing[u]):
            missing.append((u, p))
        for v in targets:
            expanded[u].add(v)
            expanded[v].add(u)
    results = {"parent pairs": len(edges), "no child visible": len(missing)}
    all_q = correlation.load()
    pos = {n: q for n, q in all_q.items() if q["answer"]}
    for arm, wording in correlation.ARMS.items():
        picks = {"bm25": {}, "kg": {}, "kg_expand_all": {}}
        for n, q in all_q.items():
            raw = find.scores(wording(q))
            more = {
                u: s + find.SHARE * max((raw[v] for v in expanded[u]), default=0.0)
                for u, s in raw.items()
            }
            for label, scores in zip(picks, (raw, find.spread(raw), more), strict=True):
                picks[label][n] = find.order(scores)[: bench.BUDGET]
        out = {}
        for label, selected in picks.items():
            out[label] = {
                "complete": sum(
                    set(q["answer"]) <= set(selected[n]) for n, q in pos.items()
                ),
                "f1_positive": round(correlation.chosen(pos, selected)["f1"], 6),
                "f1_all": round(correlation.chosen(all_q, selected)["f1"], 6),
                "responses_to_empty": correlation.chosen(all_q, selected)[
                    "invented there"
                ],
            }
        results[arm] = out
    return results


def audit():
    policy = source.policy()["policy"]
    raw = {
        (e["source"], e["target"]) for e in policy["edges"] if e["type"] == "REFERS_TO"
    }
    cited = {(c.source, c.target) for c in ref.all_citations() if not c.act}
    whole = study.build({}, {}, {})
    saved = {(e.source, e.target) for e in whole.edges if e.type == "REFERS_TO"}
    docs = {u: ref.flat(t) for u, t in ref.texts().items() if t}
    return {
        "units with text": len(docs),
        "default study": len(study.cited()),
        "original edges": len(raw),
        "candidate graph edges": len(saved),
        "parsed internal pairs": len(cited),
        "parsed but absent": sorted(cited - saved),
        "units longer than 2500": [u for u, s in docs.items() if len(s) > 2500],
        "top level point starts at 2500+": sum(
            pos >= 2500
            for n in policy["nodes"]
            for pos in n["props"].get("point_offsets", {}).values()
        ),
    }


def compare_pdf(pdf):
    from pdf_to_candidate import build, raw_pdf

    graph = build(raw_pdf(pdf))
    nodes = graph["nodes"]
    baseline = source.policy()["policy"]["nodes"]
    texts = {u: ref.flat(s) for u, s in ref.texts().items()}
    return {
        "nodes": Counter(n["type"] for n in nodes.values()),
        "edges": Counter(e["type"] for e in graph["edges"]),
        "matching nonempty texts": sum(
            bool(s) and nodes[u]["text"] == s for u, s in texts.items()
        ),
        "matching article titles": sum(
            nodes[n["id"]]["title"] == ref.flat(n["props"]["title"])
            for n in baseline
            if n["label"] == "Article"
        ),
        "matching markers": sum(
            nodes[n["id"] + "(" + x + ")"]["start"] == pos
            for n in baseline
            for x, pos in n["props"].get("point_offsets", {}).items()
        ),
        "explicitly unresolved": graph["unresolved"],
    }


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--pdf")
    args = ap.parse_args()
    start = cli._audit()
    data = {
        "v10": start["v10"],
        "structure": compare_pdf(args.pdf),
        "discrepancies": audit(),
        "retrieval": measure(),
    }
    if cli._audit() != start:
        raise RuntimeError("Code changed, rerun this diagnostic")
    print(json.dumps(data, ensure_ascii=False, indent=2))
