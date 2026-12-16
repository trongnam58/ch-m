"""Prepare counterbalanced worklists and summarize paired human offer reviews."""

import argparse
import csv
import hashlib
import json
import math
import statistics
import tempfile
from collections import Counter, defaultdict
from pathlib import Path

KEY = ("case_id", "offer_id", "event_node")
ANSWERS = {"positive", "flag", "uncertain"}


def read_csv(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def write_csv(path, rows):
    with path.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)


def form_digest(rows):
    # User-editable fields must never change the assigned evidence.
    immutable = sorted(
        [r[k] for k in (*KEY, "accepted_at", "screening_evidence")] for r in rows
    )
    return hashlib.sha256(json.dumps(immutable).encode()).hexdigest()


def prepare(audit, output, seed):
    observations = [
        r for r in read_csv(audit / "credit_screening.csv") if r["witnesses"]
    ]
    if not observations or output.exists():
        raise ValueError("Need accepted events and a new study directory")
    strata = defaultdict(set)
    for row in observations:
        strata[int(row["offers_in_application"]) > 1].add(row["case_id"])

    def rank(case):
        return hashlib.sha256(json.dumps([seed, case]).encode()).digest()

    offer_first = set()
    for cases in strata.values():
        offer_first.update(sorted(cases, key=rank)[::2])
    forms = [[], []]
    reference, assignments = [], []
    for row in sorted(observations, key=lambda r: (rank(r["case_id"]), r["offer_id"])):
        hit = json.loads(row["witnesses"])
        ids = {
            "case_id": row["case_id"],
            "offer_id": row["offer_id"],
            "event_node": hit["trigger"]["event_node"],
        }
        reference.append({**ids, "reference": "", "basis": ""})
        for index, form in enumerate(forms):
            unit = (
                "offer_screen"
                if (row["case_id"] in offer_first) == (index == 0)
                else "application_screen"
            )
            form.append(
                {
                    **ids,
                    "accepted_at": row["accepted_at"],
                    "screening_evidence": json.dumps(hit[unit], ensure_ascii=False),
                    "answer": "",
                    "seconds": "",
                    "basis": "",
                }
            )
            assignments.append(
                {
                    **ids,
                    "reviewer": str(index + 1),
                    "arm": unit,
                    "offers_in_application": row["offers_in_application"],
                }
            )
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as temp:
        work = Path(temp) / "study"
        work.mkdir()
        for i, rows in enumerate(forms, 1):
            write_csv(work / f"reviewer_{i}.csv", rows)
        write_csv(work / "reference.csv", reference)
        write_csv(work / "assignments.csv", assignments)
        (work / "design.json").write_text(
            json.dumps(
                {
                    "seed": seed,
                    "form_sha256": {
                        str(i): form_digest(rows) for i, rows in enumerate(forms, 1)
                    },
                    "source_sha256": hashlib.sha256(
                        (audit / "credit_screening.csv").read_bytes()
                    ).hexdigest(),
                    "unit": "linked O_Accepted event",
                    "events": len(reference),
                    "applications": sum(map(len, strata.values())),
                    "assignments_sha256": hashlib.sha256(
                        (work / "assignments.csv").read_bytes()
                    ).hexdigest(),
                },
                indent=2,
            ),
            encoding="utf8",
        )
        work.rename(output)


def indexed(rows):
    result = {}
    for row in rows:
        key = tuple(row[k] for k in KEY)
        if key in result:
            raise ValueError(f"Duplicate event key: {key}")
        result[key] = row
    return result


def summarize(study):
    design = json.loads((study / "design.json").read_text())
    if (
        hashlib.sha256((study / "assignments.csv").read_bytes()).hexdigest()
        != design["assignments_sha256"]
    ):
        raise ValueError("Study assignments differ from the design")
    plan = read_csv(study / "assignments.csv")
    gold = indexed(read_csv(study / "reference.csv"))
    ratings = {}
    for reviewer in ("1", "2"):
        cases = indexed(read_csv(study / f"reviewer_{reviewer}.csv"))
        if form_digest(cases.values()) != design.get("form_sha256", {}).get(reviewer):
            raise ValueError(
                "Reviewer evidence differs from the assigned form. Rebuild legacy packets."
            )
        assigned = indexed([r for r in plan if r["reviewer"] == reviewer])
        if cases.keys() != assigned.keys() or cases.keys() != gold.keys():
            raise ValueError("Missing or unexpected event keys")
        for key, row in cases.items():
            if row["answer"] not in ANSWERS or not row["basis"].strip():
                raise ValueError(
                    "Each reviewer needs an answer and its basis for every event"
                )
            seconds = float(row["seconds"])
            if not math.isfinite(seconds) or seconds <= 0:
                raise ValueError("Review time must be positive and finite")
            arm = assigned[key]["arm"]
            ratings[key, arm] = (row["answer"], seconds)
    output = {}
    for cohort in ("all", "multiple_offers"):
        selected = {
            tuple(r[k] for k in KEY)
            for r in plan
            if cohort == "all" or int(r["offers_in_application"]) > 1
        }
        by_arm = {}
        for arm in ("application_screen", "offer_screen"):
            matrix, times = Counter(), []
            for key in selected:
                expected = gold[key]["reference"]
                if expected not in ANSWERS or not gold[key]["basis"].strip():
                    raise ValueError(
                        "Independent reference and basis required for every event"
                    )
                answer, seconds = ratings[key, arm]
                matrix[expected, answer] += 1
                times.append(seconds)
            by_arm[arm] = {
                "events": len(selected),
                "false_flags": matrix["positive", "flag"],
                "missed_flags_called_positive": matrix["flag", "positive"],
                "reference_uncertain": sum(
                    n for (g, _), n in matrix.items() if g == "uncertain"
                ),
                "median_seconds": statistics.median(times) if times else None,
                "confusion": [
                    {"reference": g, "answer": a, "n": n}
                    for (g, a), n in sorted(matrix.items())
                    if n
                ],
            }
        deltas = [
            ratings[k, "offer_screen"][1] - ratings[k, "application_screen"][1]
            for k in selected
        ]
        output[cohort] = {
            **by_arm,
            "false_flags_avoided": sum(
                gold[k]["reference"] == "positive"
                and ratings[k, "application_screen"][0] == "flag"
                and ratings[k, "offer_screen"][0] == "positive"
                for k in selected
            ),
            "false_flags_introduced": sum(
                gold[k]["reference"] == "positive"
                and ratings[k, "offer_screen"][0] == "flag"
                and ratings[k, "application_screen"][0] == "positive"
                for k in selected
            ),
            "median_paired_seconds_offer_minus_application": statistics.median(deltas)
            if deltas
            else None,
        }
    return output


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    make = commands.add_parser("prepare")
    make.add_argument("--audit", type=Path, required=True)
    make.add_argument("--out", type=Path, required=True)
    make.add_argument("--seed", default="art8-review-v1")
    analyze = commands.add_parser("summarize")
    analyze.add_argument("--study", type=Path, required=True)
    args = parser.parse_args()
    if args.command == "prepare":
        prepare(args.audit, args.out, args.seed)
    else:
        print(json.dumps(summarize(args.study), indent=2, allow_nan=False))
