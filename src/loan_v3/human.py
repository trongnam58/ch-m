"""Counterbalanced, offline review study. Human references never use machine outputs."""

from __future__ import annotations

import csv
import json
import random
from collections import Counter, defaultdict
from decimal import Decimal, InvalidOperation
from html import escape
from pathlib import Path

from src.loan_v3 import common
from src.loan_v3.common import digest as _sha
from src.loan_v3.common import dump as _put
from src.loan_v3.common import encode as _enc
from src.loan_v3.common import read as _read
from src.loan_v3.reasoning import clean

LABELS = ("positive", "zero", "uncertain", "conflict")
EDIT = ("answer", "evidence_rows", "basis")
KEY = ("reader", "case_id", "trigger_row")
SOURCE = ("activity", "time", "lifecycle", "event_id", "event_node", "score")
VERSION = "loan-human-v3"


def _store(path, value):
    _put(path, value)
    _put(path.with_suffix(".sha256"), _sha(path))


def _checked(path, pin=None):
    actual = _sha(path)
    if _read(path.with_suffix(".sha256")) != actual or (
        pin is not None and pin != actual
    ):
        raise ValueError(f"Unexpected fingerprint for {path.name}")
    return _read(path)


def _positive_id(value):
    if (
        not isinstance(value, str)
        or not value.strip()
        or value != value.strip()
        or value.startswith(("=", "+", "-", "@"))
        or not value.isprintable()
    ):
        raise ValueError("Use nonempty, CSV-safe participant and case identifiers")
    return value


def _display(path, cases):
    """Neutral, offline, read-only viewer. Only the assigned fields enter this file."""

    def show(text):
        return escape(str(text)) if text is not None else "—"

    with path.open("x", encoding="utf8", newline="\n") as f:
        f.write("""<!doctype html><html lang="vi"><meta charset="UTF-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Rà soát điểm ghi nhận theo đề nghị</title>
<style>body{font:16px system-ui;margin:2em;color:#193147}details{margin:.8em 0}
summary{cursor:pointer;font-weight:bold}table{border-collapse:collapse;font-size:14px}
td,th{border:1px solid #b8c3cf;padding:.4em}th{background:#d9e9fa}
.anchor{background:#fef0bf}pre{white-space:pre-wrap;overflow-wrap:anywhere}</style>
<h1>Rà soát điểm ghi nhận theo đề nghị</h1>
<p>Mở từng hồ sơ theo thứ tự phiếu. Dòng màu vàng là mốc cần đối chiếu.
Kiểm tra các dòng tạo đúng đề nghị trước mỗi mốc. Không suy ra thứ tự từ số dòng.
Ghi đáp án và căn cứ vào answers.csv. Trong evidence_rows, dùng số dòng cách nhau bằng khoảng trắng, gồm cả mốc đang xét.</p>""")
        for i, c in enumerate(cases, 1):
            f.write(f"<details><summary>{i}. {show(c['case_id'])}</summary>")
            for key, title in (
                ("observations", "Quan sát theo đề nghị"),
                ("assistance", "Thông tin hỗ trợ cần đối chiếu"),
            ):
                if key in c:
                    f.write(
                        f"<details><summary>{title}</summary><pre>{show(json.dumps(c[key], ensure_ascii=False, indent=2))}</pre></details>"
                    )
            f.write(
                "<table><tr><th>Dòng</th><th>UTC</th><th>Hoạt động</th><th>Lifecycle</th><th>EventID</th><th>OfferID gốc</th><th>Điểm</th><th>Nút</th></tr>"
            )
            for e in c["events"]:
                css = "anchor" if e["event_row"] in c["triggers"] else ""
                cells = "".join(
                    f"<td>{show(e[k])}</td>"
                    for k in (
                        "event_row",
                        "time",
                        "activity",
                        "lifecycle",
                        "event_id",
                        "raw_offer_id",
                        "score",
                        "event_node",
                    )
                )
                f.write(f"<tr class='{css}'>{cells}</tr>")
            f.write("</table></details>")
        f.write("</html>")


def _write_packet(path, cases, reader, *, timed=False, questions=None):
    path.mkdir(parents=True, exist_ok=True)
    if questions is None:
        questions = [
            {"reader": reader, "case_id": c["case_id"], "trigger_row": str(i)}
            for c in cases
            for i in c["triggers"]
        ]
    source = path / "evidence.jsonl"
    _display(path / "evidence.html", cases)
    with source.open("x", encoding="utf8", newline="\n") as f:
        for c in cases:
            f.write(_enc(c) + "\n")
    fields = [*(questions[0] if questions else KEY), *EDIT]
    if timed:
        fields.append("seconds")
    with (path / "answers.csv").open("x", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(questions)
    return {
        "evidence_sha256": _sha(source),
        "viewer_sha256": _sha(path / "evidence.html"),
        "questions": questions,
        "fields": fields,
    }


def _packet(path, record):
    source = path / "evidence.jsonl"
    if (
        _sha(source) != record["evidence_sha256"]
        or _sha(path / "evidence.html") != record["viewer_sha256"]
    ):
        raise ValueError("Study evidence changed")
    with (path / "answers.csv").open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        rows = list(reader)
        if reader.fieldnames != record["fields"] or len(rows) != len(
            record["questions"]
        ):
            raise ValueError("Unexpected form headers or row count")
        for row, q in zip(rows, record["questions"], strict=True):
            if (
                None in row
                or None in row.values()
                or any(row[k] != v for k, v in q.items())
            ):
                raise ValueError(
                    "Read-only fields changed, missing cells, or order changed"
                )
    return rows


def _source(rows):
    seen = set()
    cases = []
    for row in rows:
        case = _positive_id(row["case_id"])
        if case in seen:
            raise ValueError("Duplicate application")
        seen.add(case)
        if any(
            not isinstance(row[k], list)
            for k in ("events", "offers", "observations", "assistance")
        ):
            raise ValueError("Malformed queue")
        events = []
        for i, e in enumerate(row["events"]):
            if (
                not isinstance(e, dict)
                or e.get("event_row", i) != i
                or not e.get("activity")
            ):
                raise ValueError("Expected ordered event_row starting at 0")
            events.append(
                {k: e.get(k) for k in SOURCE}
                | {
                    "event_row": i,
                    "raw_offer_id": e.get("raw_offer_id", e.get("offer_id")),
                }
            )
        # A start and a completion are not two separate acceptances. Missing lifecycle
        # remains in the sample so the reader can explicitly record uncertainty.
        triggers = [
            e["event_row"]
            for e in events
            if e["activity"] == "O_Accepted"
            and (clean(e["lifecycle"]) or "").lower() in ("complete", "")
        ]
        if triggers:
            raw = {"case_id": case, "triggers": triggers, "events": events}
            cases.append((raw, row))
    return cases, len(seen) - len(cases)


def _study(args):
    root = args.study
    design = _checked(root / "design.json", getattr(args, "design_sha256", None))
    if design.get("version") != VERSION or design.get("protocol") != common.key(
        common.CONFIG
    ):
        raise ValueError("Unsupported study")
    return root, design


def _reader_cases(group, arm, baseline):
    result = []
    for raw, row in group:
        item = raw.copy()
        if baseline == "v2" or arm == "assisted":
            item["observations"] = row["observations"]
        if arm == "assisted":
            item["assistance"] = row["assistance"]
        result.append(item)
    return result


def prepare(args):
    readers = args.reviewers
    people = [
        _positive_id(x).casefold()
        for x in (*readers, *args.references, args.adjudicator)
    ]
    if (
        len(people) != len(set(people))
        or len(readers) < 2
        or len(readers) % 2
        or args.budget_seconds <= 0
    ):
        raise ValueError(
            "Distinct participants, paired reviewers and a positive budget required"
        )
    if args.out.exists():
        raise FileExistsError("Study output must be new")
    verified = False
    if (args.queue.parent / "manifest.json").is_file():
        from src.loan_v3.queue import OUTPUTS

        common.verify(args.queue.parent, "queue", OUTPUTS)
        if args.out.resolve().is_relative_to(args.queue.parent.resolve()):
            raise ValueError("Store the study outside the sealed queue directory")
        if args.queue.name != "queue.jsonl":
            raise ValueError("Expected queue.jsonl from the verified packet")
        verified = True
    digest = _sha(args.queue)
    with args.queue.open(encoding="utf-8-sig") as f:
        cases, excluded = _source(json.loads(line) for line in f)
    if len(cases) < len(readers) or digest != _sha(args.queue):
        raise ValueError("Need a stable queue and two applications per reviewer pair")
    rng = random.Random(args.seed)
    # Adjacent pairs within each stratum receive opposite presentation orders.
    strata = defaultdict(list)
    for raw, row in cases:
        strata[len(row["offers"]) > 1].append((raw, row))
    ordered = []
    for multi in sorted(strata):
        items = sorted(strata[multi], key=lambda pair: pair[0]["case_id"])
        rng.shuffle(items)
        ordered.extend(items)
    design = {
        "version": VERSION,
        "seed": args.seed,
        "queue_sha256": digest,
        "protocol": common.key(common.CONFIG),
        "verified_queue": verified,
        "baseline": args.baseline,
        "seconds_per_reviewer_per_arm": args.budget_seconds,
        "applications": len(cases),
        "excluded_no_acceptance": excluded,
        "multiple_offers": sorted(
            x["case_id"] for x, r in cases if len(r["offers"]) > 1
        ),
        "reviewers": readers,
        "references": args.references,
        "adjudicator": args.adjudicator,
        "packets": {},
        "reference_packets": {},
    }
    with common.fresh(args.out) as dest:
        for i, name in enumerate(args.references, 1):
            raw = [x for x, _ in ordered]
            rng.shuffle(raw)
            key = f"reference_{i}"
            design["reference_packets"][key] = _write_packet(dest / key, raw, name)
        pairs = len(readers) // 2
        for pair in range(pairs):
            flip = rng.randrange(2)
            for slot in range(2):
                index = 2 * pair + slot
                for period in range(2):
                    # The same application is never shown twice to the same reader.
                    group = ordered[2 * pair + period :: 2 * pairs]
                    random.Random(f"{args.seed}-{pair}-{period}").shuffle(group)
                    arm = "assisted" if slot ^ period ^ flip else "baseline"
                    key = f"reader_{index + 1}/period_{period + 1}"
                    packet = _write_packet(
                        dest / key,
                        _reader_cases(group, arm, args.baseline),
                        readers[index],
                        timed=True,
                    )
                    design["packets"][key] = {
                        **packet,
                        "arm": arm,
                        "period": period + 1,
                        "reader": readers[index],
                    }
        _store(dest / "design.json", design)
    print("design_sha256", _sha(args.out / "design.json"))
    return 0


def _key(row):
    return row["case_id"], int(row["trigger_row"])


def _answer(row, case, *, reference):
    answer = row["answer"].strip()
    basis = row["basis"].strip()
    if answer not in LABELS or not basis:
        raise ValueError("An answer and evidence basis are required")
    supports = []
    for choice in row["evidence_rows"].split("|"):
        indexes = sorted(int(x) for x in choice.split())
        if (
            not indexes
            or int(row["trigger_row"]) not in indexes
            or len(indexes) != len(set(indexes))
            or indexes[0] < 0
            or indexes[-1] >= len(case["events"])
        ):
            raise ValueError(
                "Cite distinct evidence row numbers in this case, including the trigger"
            )
        if (
            reference
            and answer in ("positive", "zero")
            and not any(
                case["events"][i]["activity"] == "O_Create Offer" for i in indexes
            )
        ):
            raise ValueError("A definite score requires a cited creation row")
        if indexes in supports:
            raise ValueError("Duplicate evidence option")
        supports.append(indexes)
    if len(supports) > 1 and not reference:
        raise ValueError("Submit a single evidence set")
    return {"answer": answer, "supports": sorted(supports), "basis": basis}


def _blank_reviewers(root, design):
    for key, record in design["packets"].items():
        for row in _packet(root / key, record):
            if any(row[k] for k in (*EDIT, "seconds")):
                raise ValueError("Seal independent references before reviewer input")


def _references(root, design):
    cases = {}
    answers = []
    fingerprints = {}
    for key, packet in design["reference_packets"].items():
        path = root / key
        with (path / "evidence.jsonl").open(encoding="utf8") as f:
            for line in f:
                case = json.loads(line)
                cases[case["case_id"]] = case
        rows = _packet(path, packet)
        answers.append(
            {_key(r): _answer(r, cases[r["case_id"]], reference=True) for r in rows}
        )
        fingerprints[key] = _sha(path / "answers.csv")
    return cases, answers, fingerprints


def adjudicate(args):
    root, design = _study(args)
    _blank_reviewers(root, design)
    cases, (left, right), fingerprints = _references(root, design)
    questions = []
    for (case, i), a in left.items():
        b = right[case, i]
        if a["answer"] != b["answer"] or a["supports"] != b["supports"]:
            questions.append(
                {
                    "reader": design["adjudicator"],
                    "case_id": case,
                    "trigger_row": str(i),
                    "first": _enc(a),
                    "second": _enc(b),
                }
            )
    with common.fresh(root / "adjudication") as packet:
        raw = [cases[k] for k in sorted({q["case_id"] for q in questions})]
        record = _write_packet(packet, raw, design["adjudicator"], questions=questions)
        _store(
            packet / "disputes.json",
            {
                "design": _sha(root / "design.json"),
                "references": fingerprints,
                "packet": record,
            },
        )
    print("disputes", len(questions), "of", len(left))
    return 0


def _resolve(root, design):
    cases, (gold, second), fingerprints = _references(root, design)
    path = root / "adjudication"
    disputes = _checked(path / "disputes.json")
    if (
        disputes["design"] != _sha(root / "design.json")
        or disputes["references"] != fingerprints
    ):
        raise ValueError("Reference or design changed after adjudication began")
    resolved = _packet(path, disputes["packet"])
    pending = {
        key
        for key, a in gold.items()
        if a["answer"] != second[key]["answer"]
        or a["supports"] != second[key]["supports"]
    }
    if {_key(r) for r in resolved} != pending or len(resolved) != len(pending):
        raise ValueError("Adjudication units differ")
    agreement = sum(a["answer"] == second[key]["answer"] for key, a in gold.items())
    for row in resolved:
        gold[_key(row)] = _answer(row, cases[row["case_id"]], reference=True)
    seal = {
        "design": disputes["design"],
        "references": fingerprints,
        "adjudication": _sha(path / "answers.csv"),
        "disputes": _sha(path / "disputes.json"),
        "triggers": len(gold),
        "agreement_on_answer": agreement,
        "adjudicated": len(pending),
        "reference_counts": dict(Counter(r["answer"] for r in gold.values())),
    }
    return cases, gold, seal


def seal(args):
    root, design = _study(args)
    _blank_reviewers(root, design)
    _, _, value = _resolve(root, design)
    _store(root / "gold.json", value)
    print("gold_sha256", _sha(root / "gold.json"))
    return 0


def _seconds(value):
    try:
        n = Decimal(value)
    except InvalidOperation as exc:
        raise ValueError("Invalid duration") from exc
    if not n.is_finite() or n <= 0 or n.as_tuple().exponent < -3:
        raise ValueError("Seconds must be positive with at most millisecond precision")
    return n


def _evaluate_block(root, key, packet, cases, gold, budget):
    used = Decimal(0)
    per_case = defaultdict(list)
    for row in _packet(root / key, packet):
        idx = _key(row)
        g = gold[idx]
        attempted = any(row[k] for k in EDIT)
        if used == budget:
            if attempted or row["seconds"]:
                raise ValueError("Input after budget exhausted")
            seconds = Decimal(0)
        else:
            seconds = _seconds(row["seconds"])
            if seconds > budget - used:
                raise ValueError("Review time exceeds budget")
            used += seconds
            if not attempted and used != budget:
                raise ValueError(
                    "An unfinished response must exhaust the remaining time"
                )
        result = _answer(row, cases[idx[0]], reference=False) if attempted else None
        label = result["answer"] if result else "timeout"
        support_ok = bool(result and result["supports"][0] in g["supports"])
        per_case[idx[0]].append(
            {
                "trigger_row": idx[1],
                "reference": g["answer"],
                "answer": label,
                "seconds": float(seconds),
                "support_ok": support_ok,
                "correct": label == g["answer"] and support_ok,
            }
        )
    return per_case, float(used)


def _summary(rows, budget=None):
    events = [x for group in rows.values() for x in group]
    n = len(rows)
    complete = sum(all(x["answer"] != "timeout" for x in g) for g in rows.values())
    exact = sum(all(x["correct"] for x in g) for g in rows.values())
    # Missing a reference zero includes unresolved work, even if never started.
    zeros = sum(any(x["reference"] == "zero" for x in g) for g in rows.values())
    misses = sum(
        any(x["reference"] == "zero" and not x["correct"] for x in g)
        for g in rows.values()
    )
    matrix = Counter((x["reference"], x["answer"]) for x in events)
    return {
        "applications": n,
        "complete_applications": complete,
        "incomplete_applications": n - complete,
        "correct_applications": exact,
        "correct_fraction": exact / n if n else None,
        "allocated_seconds": budget,
        "recorded_seconds": round(sum(x["seconds"] for x in events), 3),
        "correct_applications_per_allocated_hour": 3600 * exact / budget
        if budget
        else None,
        "applications_with_zero": zeros,
        "applications_with_missed_zero": misses,
        "missed_zero_fraction": misses / zeros if zeros else None,
        "applications_with_unsupported_definite_answer": sum(
            any(x["answer"] in ("positive", "zero") and not x["correct"] for x in g)
            for g in rows.values()
        ),
        "triggers": len(events),
        "timeouts": sum(x["answer"] == "timeout" for x in events),
        "answer_matches_with_wrong_evidence": sum(
            x["answer"] == x["reference"] and not x["support_ok"] for x in events
        ),
        "trigger_confusion": [
            {"reference": a, "answer": b, "n": v}
            for (a, b), v in sorted(matrix.items())
        ],
    }


def score(args):
    root, design = _study(args)
    locked = _checked(root / "gold.json", getattr(args, "gold_sha256", None))
    cases, gold, current = _resolve(root, design)
    if locked != current:
        raise ValueError("Reference inputs changed after sealing")
    budget = design["seconds_per_reviewer_per_arm"]
    total_budget = budget * len(design["reviewers"])
    arms = {"baseline": {}, "assisted": {}}
    periods = []
    by_case = defaultdict(dict)
    for key, packet in design["packets"].items():
        rows, used = _evaluate_block(root, key, packet, cases, gold, budget)
        arm = packet["arm"]
        if arms[arm].keys() & rows.keys():
            raise ValueError("Repeated application in arm")
        arms[arm].update(rows)
        periods.append(
            {
                "reader": packet["reader"],
                "period": packet["period"],
                "arm": arm,
                "used_seconds": used,
                "answers_sha256": _sha(root / key / "answers.csv"),
                "summary": _summary(rows, budget),
            }
        )
        for position, (case, results) in enumerate(rows.items(), 1):
            by_case[case][arm] = {
                "reader": packet["reader"],
                "period": packet["period"],
                "position": position,
                "correct": all(x["correct"] for x in results),
                "results": results,
            }
    if any(rows.keys() != cases.keys() for rows in arms.values()) or any(
        pair["baseline"]["reader"] == pair["assisted"]["reader"]
        for pair in by_case.values()
    ):
        raise ValueError("Unpaired study")
    multi = set(design["multiple_offers"])
    stats = {name: _summary(rows, total_budget) for name, rows in arms.items()}
    report = {
        "version": VERSION,
        "scope": "offer score review, no legal outcomes",
        "interpretation": "exploratory_pilot"
        if len(design["reviewers"]) < 4
        else "descriptive",
        "baseline": design["baseline"],
        "verified_queue": design["verified_queue"],
        "excluded_no_acceptance": design["excluded_no_acceptance"],
        "queue_sha256": design["queue_sha256"],
        "design_sha256": locked["design"],
        "gold_sha256": _sha(root / "gold.json"),
        "reference": locked,
        "arms": stats,
        "multiple_offers": {
            name: _summary({k: v for k, v in rows.items() if k in multi})
            for name, rows in arms.items()
        },
        "paired": {
            "gained_correct": sum(
                p["assisted"]["correct"] and not p["baseline"]["correct"]
                for p in by_case.values()
            ),
            "lost_correct": sum(
                not p["assisted"]["correct"] and p["baseline"]["correct"]
                for p in by_case.values()
            ),
            "correct_applications_per_allocated_hour_delta": stats["assisted"][
                "correct_applications_per_allocated_hour"
            ]
            - stats["baseline"]["correct_applications_per_allocated_hour"],
        },
        "periods": periods,
        "cases": dict(by_case),
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    _put(args.out, report)
    return 0


def register(subparsers):
    commands = [
        (
            "human-prepare",
            prepare,
            "Prepare paired application worklists and raw-only reference forms",
        ),
        (
            "human-adjudicate",
            adjudicate,
            "Compare both references and prepare unresolved questions",
        ),
        ("human-seal", seal, "Lock the reference before sharing participant packets"),
        (
            "human-score",
            score,
            "Score time-budgeted applications and independent evidence",
        ),
    ]
    for name, handler, help_text in commands:
        p = subparsers.add_parser(name, help=help_text)
        if handler == prepare:
            p.add_argument("--queue", type=Path, required=True)
            p.add_argument("--out", type=Path, required=True)
            p.add_argument("--reviewers", nargs="+", required=True)
            p.add_argument("--references", nargs=2, required=True)
            p.add_argument("--adjudicator", required=True)
            p.add_argument("--budget-seconds", type=int, default=1800)
            p.add_argument("--seed", default=VERSION)
            p.add_argument("--baseline", choices=("raw", "v2"), default="v2")
        else:
            p.add_argument("--study", type=Path, required=True)
            p.add_argument("--design-sha256")
            if handler == score:
                p.add_argument("--out", type=Path, required=True)
                p.add_argument("--gold-sha256")
        p.set_defaults(handler=handler)
