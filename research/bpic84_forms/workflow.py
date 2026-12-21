"""Private two-reader workflow. The comparison step never imports a predictor."""

import argparse
import json
import re
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory

from . import intake as forms
from .intake import digest, require


def write(path, data):
    raw = (
        json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    ).encode()
    with path.open("xb") as f:
        f.write(raw)
    return digest(raw)


def verified(folder):
    receipt = (folder / "receipt.json").read_bytes()
    info = json.loads(receipt)
    require(info["stage"] == "single_reader_unadjudicated", "Draft or invalid reader")
    with TemporaryDirectory() as tmp:
        check = forms.run(folder / "originals", Path(tmp) / "check")
    require(check == info, "Changed original or template")
    for name in ("synthetic", "bpic2017_dev"):
        require(
            digest((folder / (name + ".json")).read_bytes()) == info[name]["sha256"],
            "Reader file changed",
        )
    if "notes_sha256" in info:
        require(
            digest((folder / "notes.json").read_bytes()) == info["notes_sha256"],
            "Notes changed",
        )
    fields = {}
    for template in (forms.SYN, forms.REAL):
        fields.update(
            forms.answers(
                template.read_bytes(),
                (folder / "originals" / template.name).read_bytes(),
            )
        )
    return digest(receipt), fields


def flat(syn, real):
    out = {}
    for doc in syn:
        for j in range(len(doc["queries"])):
            for w in doc["worlds"]:
                out[f"{len(out) + 1:02d}"] = w["expected"][j]
    for r in real:
        out[r["item"]] = {
            k: r[k] for k in ("status", "kind", "internal_proofs", "proofs")
        }
    return out


def convert(fields):
    a = {k: v for k, v in fields.items() if not k.startswith("H")}
    b = {k: v for k, v in fields.items() if k.startswith("H")}
    return forms.import_synthetic(forms.SYN.read_bytes(), a), forms.import_real(
        forms.REAL.read_bytes(), b
    )


def metric(pairs):
    n = len(pairs)
    same = sum(x == y for x, y in pairs)
    left = Counter(x for x, _ in pairs)
    right = Counter(y for _, y in pairs)
    expected = sum(left[k] * right[k] for k in left)
    return {
        "pairs": n,
        "same": same,
        "raw_agreement": same / n if n else None,
        "cohen_kappa": (n * same - expected) / (n * n - expected)
        if n * n != expected
        else None,
    }


def review(reader_a, reader_b):
    require(reader_a.resolve() != reader_b.resolve(), "Need two separate readers")
    ha, a = verified(reader_a)
    hb, b = verified(reader_b)
    x = flat(*convert(a))
    y = flat(*convert(b))
    stats = {}
    disputes = {}
    for name, real in (("synthetic", False), ("bpic2017_dev", True)):
        tags = [k for k in x if k.startswith("H") == real]
        same = 0
        per_field = {}
        for tag in tags:
            diff = [key for key in x[tag] if x[tag][key] != y[tag][key]]
            if diff:
                disputes[tag] = {
                    "fields": diff,
                    "A": a[tag],
                    "B": b[tag],
                    "choice": "",
                    "reason": "",
                    "custom": [],
                }
            else:
                same += 1
            for key in x[tag]:
                if key == "minimum":
                    continue
                per_field.setdefault(key, []).append(
                    (json.dumps(x[tag][key]), json.dumps(y[tag][key]))
                )
        stats[name] = {
            "complete_match": same,
            "total": len(tags),
            "fields": {k: metric(values) for k, values in per_field.items()},
        }
    return {"readers": [ha, hb], "agreement": stats, "disputes": disputes}, a, b


def seal(first, second, decision_file, output, readers, judge):
    require(
        len(readers) == 2
        and len(set(readers)) == 2
        and all(re.fullmatch(r"[A-Za-z0-9_-]{1,32}", r) for r in readers),
        "Provide distinct reader aliases",
    )
    expected, a, _ = review(first, second)
    decision = json.loads(decision_file.read_bytes())
    require(
        decision.keys() == expected.keys()
        and decision["readers"] == expected["readers"]
        and decision["agreement"] == expected["agreement"]
        and decision["disputes"].keys() == expected["disputes"].keys(),
        "Comparison changed",
    )
    if expected["disputes"]:
        require(
            judge not in readers and re.fullmatch(r"[A-Za-z0-9_-]{1,32}", judge or ""),
            "Independent adjudicator alias required",
        )
    merged = a.copy()
    for tag, ref in expected["disputes"].items():
        row = decision["disputes"][tag]
        require(
            row.keys() == ref.keys()
            and all(row[k] == ref[k] for k in ("A", "B", "fields")),
            tag,
        )
        choice = row["choice"]
        require(
            isinstance(row["reason"], str)
            and row["reason"].strip()
            and choice in ("A", "B", "custom"),
            tag,
        )
        picked = row[choice]
        require(
            isinstance(picked, list)
            and len(picked) == len(a[tag])
            and all(
                isinstance(t, str) and t.strip() not in ("", "?", "___") for t in picked
            ),
            tag,
        )
        merged[tag] = picked
    syn, real = convert(merged)
    from .bpic import design

    require(set(design()) == {r["item"] for r in real}, "BPIC design mismatch")
    from v84.__main__ import fingerprint
    from v84.freeze import verify as check_freeze

    payload = {
        "release_sha256": check_freeze(),
        "stage": "adjudicated",
        "basis": decision,
        "reader_aliases": readers,
        "judge": judge,
        "source": fingerprint(),
        "synthetic": syn,
        "bpic2017_dev": real,
    }
    return write(output, payload)


def score(gold, pin, output):
    raw = gold.read_bytes()
    require(digest(raw) == pin, "Wrong adjudication pin")
    from v84.__main__ import fingerprint, verify
    from v84.freeze import verify as check_freeze
    from v84.io import evaluate

    from .bpic import score as score_real

    verify()
    lock = check_freeze()
    data = json.loads(raw)
    require(
        data.get("stage") == "adjudicated"
        and data["source"] == fingerprint()
        and data["release_sha256"] == lock,
        "Require adjudicated pair tied to this version",
    )
    require(not output.exists(), "Output already exists")
    detail = []
    simulated = evaluate(data["synthetic"], records=detail)
    real = score_real(data["bpic2017_dev"])
    from v84.robustness import paired

    def cluster_stats(rows):
        stats = {}
        for row in rows:
            pair = stats.setdefault(row["item"], [0, 0])
            pair[0] += 1
            pair[1] += int(not row["errors"])
        estimate = paired(list(stats.values()))
        estimate["proportion"] = estimate.pop("delta")
        return {"clusters": len(stats), "full_match_and_safe": estimate}

    report = {
        "by_original_case": {
            "synthetic": cluster_stats(detail),
            "bpic2017_dev": cluster_stats(real["detail"]),
        },
        "gold_sha256": pin,
        "lock": lock,
        "cohort": "development and synthetic only",
        "synthetic": {"summary": simulated, "detail": detail},
        "bpic2017_dev": real,
    }
    return write(output, report)


def main():
    p = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = p.add_subparsers(dest="cmd", required=True)
    for mode in ("compare", "seal"):
        parser = sub.add_parser(mode)
        parser.add_argument("first", type=Path)
        parser.add_argument("second", type=Path)
        if mode == "seal":
            parser.add_argument("decisions", type=Path)
            parser.add_argument("--readers", nargs=2, required=True)
            parser.add_argument("--judge")
        parser.add_argument("output", type=Path)
    parser = sub.add_parser("score")
    parser.add_argument("gold", type=Path)
    parser.add_argument("--sha256", required=True)
    parser.add_argument("output", type=Path)
    args = p.parse_args()
    if args.cmd == "compare":
        report, _, _ = review(args.first, args.second)
        write(args.output, report)
        print(
            json.dumps(
                {"conflicts": len(report["disputes"]), "agreement": report["agreement"]}
            )
        )
    elif args.cmd == "seal":
        print(
            "gold_sha256",
            seal(
                args.first,
                args.second,
                args.decisions,
                args.output,
                args.readers,
                args.judge,
            ),
        )
    else:
        print("report_sha256", score(args.gold, args.sha256, args.output))


if __name__ == "__main__":
    main()
