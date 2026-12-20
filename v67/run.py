"""Paired offline replay. Publish aggregate and per-row audits without event values."""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys

from v66.audit import restrict
from v66.run import read, as_csv, require, score, digest, CLASSES
from . import DEST, SOURCE, ROOT

HERE = Path(__file__).parent
ARMS = ("v66_trace", "v66_robust", "single", "v67", "once")


def offline():
    seen = restrict()

    def no_old_tables(event, args):
        if event == "open" and isinstance(args[0], str):
            path = Path(args[0]).resolve()
            if ROOT / "research" in path.parents and DEST not in path.parents:
                raise RuntimeError("Do not import stored predictions")
    sys.addaudithook(no_old_tables)
    return seen


def predict(events, code, text):
    from v5.graph import catalog
    from .policy import classify
    a = classify(events, code, text)
    old = a.open_inventory
    out = dict(rule=code, core=int(code in catalog()), gap=int(a.gap),
               v66_trace=a.projected, v66_robust=old,
               single=a.conditional if a.n_origins == 1 else old,
               v67=a.conditional, once=a.once.label if a.gap else old,
               reason=a.reason, changed=int(a.conditional != old))
    for family, evidence in (("once", a.once), ("repeat", a.repeated)):
        for name in ("yes", "no", "unknown"):
            out[family + "_" + name] = getattr(evidence, name) if evidence else 0
    return out


def run(items):
    predictions = [predict(q["events"], q["rule_id"], q["retrieved_chunk"].get("text", ""))
                   for q in items]
    rows = []
    for i, (q, pred) in enumerate(zip(items, predictions, strict=True), 1):
        require(q["rule_id"] == pred["rule"] and q["ground_truth_label"] in CLASSES,
                "Invalid join")
        require(not pred["changed"] or (pred["gap"] and pred["v67"] == pred["v66_trace"]),
                "Unsupported upgrade")
        rows.append(dict(row=i, split=q["dataset_split"], **pred, gold=q["ground_truth_label"]))
    return rows


def paired(rows, arm):
    before = [r["v66_robust"] == r["gold"] for r in rows]
    after = [r[arm] == r["gold"] for r in rows]
    pairs = Counter(zip(before, after, strict=True))
    return dict(gained=pairs[False, True], lost=pairs[True, False])


def tables(rows):
    groups = {"all": rows, "core": [r for r in rows if r["core"]],
              "outside": [r for r in rows if not r["core"]],
              "gaps": [r for r in rows if r["gap"]]}
    for split in ("dev", "heldout_test"):
        part = [r for r in rows if r["split"] == split]
        if part:
            groups[split] = part
            groups[split + "_core"] = [r for r in part if r["core"]]
            groups[split + "_gaps"] = [r for r in part if r["gap"]]
    metrics, classes, rules = [], [], []
    for name, part in groups.items():
        for arm in ARMS:
            m, c = score(part, arm)
            metrics.append(dict(group=name, arm=arm, **m, **paired(part, arm)))
            classes.extend(dict(group=name, arm=arm, **x) for x in c)
    for code in sorted({r["rule"] for r in rows}):
        part = [r for r in rows if r["rule"] == code]
        rules.append(dict(rule=code, split=part[0]["split"], n=len(part),
                          **{arm: score(part, arm)[0]["correct"] for arm in ARMS},
                          gaps=sum(r["gap"] for r in part),
                          remaining=sum(r["gap"] - r["changed"] for r in part),
                          **paired(part, "v67")))
    return dict(items=rows, gaps=groups["gaps"], metrics=metrics, classes=classes, rules=rules)


def files(output):
    paths = [ROOT / "Run-V67.ps1", ROOT / "v5/graph.py", ROOT / "configs/loan_workflow.json",
             ROOT / "data/processed/loan_policy_2008_48.json"]
    for folder in (ROOT / "v66", HERE):
        paths.extend([*folder.glob("*.py"), folder / "protocol.json"])
    hashes = {p.relative_to(ROOT).as_posix(): digest(p) for p in paths}
    files = {k + ".csv": as_csv(rows) for k, rows in output.items()}
    files["manifest.json"] = json.dumps(hashes, sort_keys=True, indent=2) + "\n"
    return files


def main():
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--verify", action="store_true")
    mode.add_argument("--dev", action="store_true")
    args = parser.parse_args()
    seen = offline()
    spec = json.loads((HERE / "protocol.json").read_bytes())
    base = json.loads((ROOT / "v66/protocol.json").read_bytes())
    require(spec["dataset_sha256"] == base["dataset_sha256"], "Different input pin")
    items = read(args.dev)
    rows = run(items)
    require(seen == {SOURCE}, "Unexpected data source")
    for split in {r["split"] for r in rows}:
        require(Counter(r["gold"] for r in rows if r["split"] == split)
                == Counter({label: 50 for label in CLASSES}), "Changed label counts")
    output = tables(rows)
    for m in output["metrics"]:
        if m["group"] in ("all", "core", "heldout_test", "gaps"):
            print(m["group"], m["arm"], m["correct"], "/", m["n"],
                  m["accuracy"], m["macro_f1"], "gains", m["gained"], "losses", m["lost"])
    print("Gap reasons", dict(Counter(r["reason"] for r in output["gaps"])))
    if args.dev:
        return
    DEST.mkdir(parents=True, exist_ok=True)
    artifacts = files(output)
    for name, content in artifacts.items():
        path = DEST / name
        if args.verify or path.exists():
            require(path.read_text(encoding="utf8") == content, "Result changed: " + name)
        else:
            with path.open("x", encoding="utf8", newline="\n") as f:
                f.write(content)
    print("Verified" if args.verify else "Prepared", len(artifacts), "files")


if __name__ == "__main__":
    main()
