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
ARMS = ("v68", "timed_only", "break_only", "v69", "trace_only")
PROOFS = ("v68_cert", "strict", "fixed", "existential")
UNRESOLVED = "UNRESOLVED"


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
    from v66.bounds import Projection, GAP
    from v68.policy import classify as compare
    from .policy import classify
    from .proofs import sensitivity
    a = classify(events, code, text)
    old = compare(events, code, text)
    r = catalog().get(code)
    change = old.prediction != a.prediction
    require(not change or (old.prediction == GAP and a.basis.paths), "Unsupported change")
    certs = (old.proof, a.strict, a.fixed, a.existential)
    labels = {key: (UNRESOLVED if p.label == GAP else p.label)
              for key, p in zip(PROOFS, certs, strict=True)}
    require(old.proof.label == GAP or old.proof.label == a.strict.label, "Lost baseline proof")
    require(a.strict.label == GAP or a.strict.label == a.fixed.label, "Lost strict proof")
    plan = sensitivity(Projection(events), r, a.strict)
    timed = a.basis.reason == "corroborated_case_precedence"
    broken = a.basis.reason == "recorded_chain_break"
    return dict(rule=code, core=int(r is not None), v68=old.prediction,
                timed_only=a.prediction if timed else old.prediction,
                break_only=a.prediction if broken else old.prediction, v69=a.prediction,
                trace_only=old.projected, reason=a.basis.reason, paths=len(a.basis.paths),
                reused_dispatch=int(timed and len({p[0] for p in a.basis.paths}) < len(a.basis.paths)),
                remaining=int(r is not None and old.prediction == GAP),
                **labels, proof_reason=a.strict.reason, fixed_reason=a.fixed.reason,
                observed=plan.observed, alternative=plan.alternative, mechanism=plan.mechanism,
                upper_bound=plan.upper_bound)


def run(items):
    predictions = [predict(q["events"], q["rule_id"], q["retrieved_chunk"].get("text", ""))
                   for q in items]
    rows = []
    for i, (q, pred) in enumerate(zip(items, predictions, strict=True), 1):
        require(q["rule_id"] == pred["rule"] and q["ground_truth_label"] in CLASSES,
                "Invalid join")
        rows.append(dict(row=i, split=q["dataset_split"], **pred, gold=q["ground_truth_label"]))
    return rows


def paired(part, arm):
    pairs = Counter((x["v68"] == x["gold"], x[arm] == x["gold"]) for x in part)
    return dict(gained=pairs[False, True], lost=pairs[True, False])


def tables(rows):
    groups = {"all": rows, "core": [r for r in rows if r["core"]],
              "outside": [r for r in rows if not r["core"]],
              "remaining": [r for r in rows if r["remaining"]]}
    for split in ("dev", "heldout_test"):
        part = [r for r in rows if r["split"] == split]
        if part:
            groups[split] = part
            groups[split + "_core"] = [r for r in part if r["core"]]
            groups[split + "_remaining"] = [r for r in part if r["remaining"]]
    metrics, classes, rules, certs = [], [], [], []
    for name, part in groups.items():
        if not part:
            continue
        for key in PROOFS:
            cert = [r for r in part if r[key] != UNRESOLVED]
            correct = sum(r[key] == r["gold"] for r in cert)
            certs.append(dict(group=name, mode=key, n=len(part), certified=len(cert),
                              unresolved=len(part) - len(cert), correct=correct,
                              new=sum(r["v68_cert"] == UNRESOLVED for r in cert),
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
                          **{k: sum(r[k] != UNRESOLVED for r in part) for k in PROOFS},
                          **paired(part, "v69")))
    subset = [r for r in rows if r["v68_cert"] != r["fixed"] or r["strict"] != r["existential"]]
    plans = [dict(mechanism=k, n=n) for k, n in
             sorted(Counter(r["mechanism"] for r in groups["core"]).items())]
    return dict(items=rows, remaining=groups["remaining"], metrics=metrics,
                certificates=certs, proof_changes=subset, classes=classes, rules=rules,
                sensitivity=plans)


def files(output):
    paths = [ROOT / "Run-V69.ps1", ROOT / "qa/verify_v69.py",
             ROOT / "v5/graph.py", ROOT / "configs/loan_workflow.json",
             ROOT / "data/processed/loan_policy_2008_48.json"]
    for folder in (ROOT / "v66", ROOT / "v68", HERE):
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
                  m["accuracy"], m["macro_f1"], "gains", m["gained"], "losses", m["lost"])
    print("Prior residuals", dict(Counter(r["reason"] for r in output["remaining"])))
    for p in output["certificates"]:
        if p["group"] == "all":
            print(p["mode"], p["certified"], "/", p["n"], "correct", p["correct"])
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
