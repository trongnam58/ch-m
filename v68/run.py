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
ARMS = ("v67_open", "v67", "path_only", "no_calls", "v68", "trace_only")


writing = False


def offline():
    seen = restrict()

    def no_old_tables(event, args):
        if event == "open" and isinstance(args[0], str):
            path = Path(args[0]).resolve()
            if ROOT / "research" in path.parents and (path.parent != DEST or not writing):
                raise RuntimeError("Do not import stored predictions")
    sys.addaudithook(no_old_tables)
    return seen


def predict(events, code, text):
    from v5.graph import catalog
    from v66.bounds import GAP
    from .policy import classify
    a = classify(events, code, text)
    paths = a.basis.paths
    indices = [i for p in paths for i in p]
    require(len(indices) == len(set(indices)), "Reused observation")
    require(not a.upgraded or (a.previous == GAP and paths and a.prediction == a.projected),
            "Unsupported change")
    result = dict(rule=code, core=int(code in catalog()),
                  path_only=a.prediction if a.basis.reason == "disjoint_case_paths" else a.previous,
                  no_calls=a.previous if a.basis.reason == "call_occurrences_only" else a.prediction,
                  v68=a.prediction, reason=a.basis.reason, paths=len(paths),
                  certificate="UNRESOLVED" if a.proof.label == GAP else a.proof.label,
                  proof_reason=a.proof.reason)
    # Recompute the comparator separately. It never supplies a feature to v6.8.
    from v67.policy import classify as compare
    old = compare(events, code, text)
    require((old.projected, old.open_inventory) == (a.projected, a.previous),
            "Different open baseline")
    return dict(**result, v67_open=old.open_inventory, v67=old.conditional,
                trace_only=old.projected, prior_reason=old.reason,
                gap=int(old.gap), residual=int(old.gap and old.conditional == GAP))


def run(items):
    predictions = [predict(q["events"], q["rule_id"], q["retrieved_chunk"].get("text", ""))
                   for q in items]
    rows = []
    for i, (q, pred) in enumerate(zip(items, predictions, strict=True), 1):
        require(q["rule_id"] == pred["rule"] and q["ground_truth_label"] in CLASSES,
                "Invalid join")
        rows.append(dict(row=i, split=q["dataset_split"], **pred, gold=q["ground_truth_label"]))
    return rows


def paired(rows, arm):
    out = {}
    for ref in ("v67", "v67_open"):
        pairs = Counter((r[ref] == r["gold"], r[arm] == r["gold"]) for r in rows)
        out["gain_" + ref] = pairs[False, True]
        out["loss_" + ref] = pairs[True, False]
    return out


def tables(rows):
    groups = {"all": rows, "core": [r for r in rows if r["core"]],
              "outside": [r for r in rows if not r["core"]],
              "gaps": [r for r in rows if r["gap"]],
              "prior_gains": [r for r in rows if r["gap"] and not r["residual"]],
              "remaining": [r for r in rows if r["residual"]]}
    for split in ("dev", "heldout_test"):
        part = [r for r in rows if r["split"] == split]
        if part:
            groups[split] = part
            groups[split + "_core"] = [r for r in part if r["core"]]
            groups[split + "_remaining"] = [r for r in part if r["residual"]]
    metrics, classes, rules, certs = [], [], [], []
    for name, part in groups.items():
        cert = [r for r in part if r["certificate"] != "UNRESOLVED"]
        correct = sum(r["certificate"] == r["gold"] for r in cert)
        certs.append(dict(group=name, n=len(part), certified=len(cert),
                          unresolved=len(part) - len(cert), correct=correct,
                          coverage_pct=round(100 * len(cert) / len(part), 5),
                          accuracy_certified_pct=round(100 * correct / len(cert), 5) if cert else "NA"))
        for arm in ARMS:
            m, c = score(part, arm)
            metrics.append(dict(group=name, arm=arm, **m, **paired(part, arm)))
            classes.extend(dict(group=name, arm=arm, **x) for x in c)
    for code in sorted({r["rule"] for r in rows}):
        part = [r for r in rows if r["rule"] == code]
        rules.append(dict(rule=code, split=part[0]["split"], n=len(part),
                          **{arm: score(part, arm)[0]["correct"] for arm in ARMS},
                          certified=sum(r["certificate"] != "UNRESOLVED" for r in part),
                          **paired(part, "v68")))
    return dict(items=rows, remaining=groups["remaining"], metrics=metrics,
                certificates=certs, classes=classes, rules=rules)


def files(output):
    paths = [ROOT / "Run-V68.ps1", ROOT / "qa/verify_v68.py",
             ROOT / "v5/graph.py", ROOT / "configs/loan_workflow.json",
             ROOT / "data/processed/loan_policy_2008_48.json"]
    for folder in (ROOT / "v66", ROOT / "v67", HERE):
        paths.extend([*folder.glob("*.py"), folder / "protocol.json"])
    hashes = {p.relative_to(ROOT).as_posix(): digest(p) for p in paths}
    files = {k + ".csv": as_csv(rows) for k, rows in output.items()}
    files["manifest.json"] = json.dumps(hashes, sort_keys=True, indent=2) + "\n"
    return files


def main():
    global writing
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
        if m["group"] in ("all", "core", "heldout_test", "remaining"):
            print(m["group"], m["arm"], m["correct"], "/", m["n"],
                  m["accuracy"], m["macro_f1"], "gains", m["gain_v67"], "losses", m["loss_v67"])
    print("Prior residuals", dict(Counter(r["reason"] for r in output["remaining"])))
    print("Certificates", output["certificates"][0])
    if args.dev:
        return
    writing = True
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
