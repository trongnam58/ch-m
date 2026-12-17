"""Create blinded, event-time-limited study packets for one task per application."""

import csv
import json
import random
import secrets
from collections import defaultdict
from html import escape

from src.loan_v3 import common
from src.loan_v3 import human as forms
from src.loan_v3.reasoning import ACCEPT, CREATE, clean, timestamp
from src.loan_v32.storage import fresh

from .evidence import assess, identifier
from .workflow import VERSION, check_queue

# A code is part of the answer. Free-text assertions cannot replace the evidence.
REASONS = {
    "positive": ("verified_creation",),
    "zero": ("verified_creation",),
    "uncertain": (
        "missing_identity",
        "missing_time",
        "missing_creation",
        "missing_score",
        "missing_lifecycle",
        "ambiguous_identity",
        "ambiguous_order",
    ),
    "conflict": ("conflicting_owner", "conflicting_score", "conflicting_time"),
}


def _row(event):
    """Only expose source fields. No global node identifiers, summaries or tail counts."""
    return {
        **{
            k: event.get(k)
            for k in (
                "activity",
                "time",
                "lifecycle",
                "event_id",
                "score",
                "source",
                "version",
            )
        },
        "raw_offer_id": event.get("raw_offer_id", event.get("offer_id")),
    }


def project(case):
    """First reviewable acceptance per case. Later triggers cannot enter other packets."""
    rows = [_row(e) for e in case["events"]]
    if not all(e["activity"] for e in rows):
        raise ValueError("Missing activity")
    times = [timestamp(e["time"]) for e in rows]
    anchors = [
        i
        for i, e in enumerate(rows)
        if e["activity"] == ACCEPT
        and (clean(e["lifecycle"]) or "").lower() in ("complete", "")
    ]
    if not anchors:
        return None, 0
    cutoff = min((times[i] for i in anchors if times[i] is not None), default=None)
    first = [i for i in anchors if times[i] == cutoff]
    duplicates = set()
    if (
        len(first) > 1
        and identifier(rows[first[0]]["event_id"])
        and all(rows[i] == rows[first[0]] for i in first)
    ):
        duplicates.update(first[1:])
        first = first[:1]
    if len(first) != 1:
        # Keep ambiguous first anchors in the operational queue, never pick by ID spelling.
        return None, len(first)
    target = first[0]
    # A record without a timestamp cannot be placed in a dated prefix. If the
    # acceptance itself is undated, show only it and ask for the missing date.
    indices = (
        [target]
        if cutoff is None
        else [
            i
            for i, t in enumerate(times)
            if t is not None and t <= cutoff and i not in duplicates
        ]
    )
    indices.sort(key=lambda i: (times[i], common.encode(rows[i])))
    events = [
        dict(rows[j], event_row=i, event_node=f"row:{i}") for i, j in enumerate(indices)
    ]
    raw = {
        "case_id": forms._positive_id(case["case_id"]),
        "triggers": [indices.index(target)],
        "events": events,
        "duplicate_anchors_collapsed": len(duplicates),
        "snapshot": common.key("event-time-prefix", case["case_id"], events),
    }
    return raw, len(anchors) - 1 - len(duplicates)


def assisted(raw):
    events = [dict(e, offer_id=e["raw_offer_id"]) for e in raw["events"]]
    (index,) = raw["triggers"]
    proof = next(
        p for p in assess(events) if p["trigger"] == events[index]["event_node"]
    )
    return {**raw, "assistance": [proof]}


def _display(path, cases, *, phase=None):
    def show(value):
        return escape(str(value)) if value is not None else "—"

    with path.open("x", encoding="utf8", newline="\n") as out:
        out.write("""<!doctype html><html lang="vi"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Đối chiếu điểm theo đề nghị</title>
<style>body{font:16px system-ui;color:#132e42;margin:2em;line-height:1.5}
details{margin:1em 0}summary{cursor:pointer;font-weight:bold}
table{border-collapse:collapse;font-size:14px}td,th{border:1px solid #aac0cd;padding:.5em}
th{background:#d9e9fa}.anchor{background:#fff0bd}pre{white-space:pre-wrap;overflow-wrap:anywhere}
section{overflow:auto}code{color:#17513b}</style>
<h1>Đối chiếu điểm trước lần chấp nhận</h1>
<p>Rà từng hồ sơ theo thứ tự. Dòng vàng là mốc cần kiểm tra. Phiếu chỉ dùng sự kiện có thời gian đến mốc này.
Khi mốc thiếu giờ, chỉ hiển thị mốc. Thứ tự dòng không chứng minh thứ tự thời gian.
Đây là việc xác minh dấu điểm trong log. Điểm bằng 0 không xác lập vi phạm.</p>
<p>Ghi vào answers.csv. Cột answer ghi positive nếu có điểm dương hoặc zero nếu điểm bằng 0
trên dòng tạo hoàn tất của đúng đề nghị trước mốc. Ghi uncertain khi thiếu dữ kiện và conflict khi có phản chứng.
Các bản ghi cùng offer, cùng nguồn, phiên bản và thời điểm phải đồng nhất điểm.
Khi hai lần đánh giá khác nhau và chưa xác định được lần áp dụng, chọn uncertain và ambiguous_identity.
Khi mâu thuẫn hoặc mơ hồ do hai dòng, phải dẫn cả hai cùng mốc.
Cột evidence_rows ghi số dòng cách nhau bằng dấu cách, gồm mốc và cả dòng tạo hoặc các dòng phản chứng.
Người lập tham chiếu được tách các tập thay thế bằng dấu |.
Giữ nguyên các cột định danh nghiên cứu, lượt và phiếu. Chỉ trả lời trên mẫu của đúng lượt.
Nếu phiếu có seconds, ghi số giây dương với tối đa 3 chữ số thập phân, dùng dấu chấm.
Khi hết giờ, ghi thời gian còn lại ở dòng dở và bỏ trống đáp án cùng các dòng sau.</p>
<h2>Mã lý do cho cột basis</h2><ul>""")
        if phase == "pending":
            out.write(
                "<li>Phân xử bổ sung. Để chấp nhận, điền đúng đáp án, lý do và dòng của candidate. Để bác, ghi reject trong answer, giải thích trong basis và để trống evidence_rows.</li>"
            )
        for label, codes in REASONS.items():
            out.write(f"<li>{label} &nbsp; <code>{', '.join(codes)}</code></li>")
        out.write("</ul>")
        columns = (
            "event_row",
            "time",
            "activity",
            "lifecycle",
            "event_id",
            "raw_offer_id",
            "score",
            "source",
            "version",
            "event_node",
        )
        for n, c in enumerate(cases, 1):
            out.write(f"<details><summary>{n}. {show(c['case_id'])}</summary>")
            out.write(f"<p>Mã bản ghi nguồn <code>{show(c['snapshot'])}</code></p>")
            if "assistance" in c:
                out.write(
                    "<h3>Hỗ trợ đối chiếu</h3><p>Xác minh chủ, dấu điểm đã thấy, tính nhất quán, căn cứ và dữ kiện cần bổ sung</p>"
                )
                out.write(
                    "<pre>"
                    + show(json.dumps(c["assistance"], ensure_ascii=False, indent=2))
                    + "</pre>"
                )
            out.write(
                "<section><table><tr><th>Dòng</th><th>Thời gian</th><th>Hoạt động</th><th>Lifecycle</th><th>EventID</th><th>OfferID gốc</th><th>Điểm</th><th>Nguồn</th><th>Phiên bản</th><th>Nút</th></tr>"
            )
            for e in c["events"]:
                css = "anchor" if e["event_row"] in c["triggers"] else ""
                out.write(
                    f"<tr class='{css}'>"
                    + "".join(f"<td>{show(e[k])}</td>" for k in columns)
                    + "</tr>"
                )
            out.write("</table></section></details>")
        out.write("</html>")


def bind_questions(questions, cases, study_id, phase, token):
    snapshots = {c["case_id"]: c["snapshot"] for c in cases}
    return [
        dict(
            q,
            study_id=study_id,
            phase=phase,
            packet_id=token,
            snapshot=snapshots[q["case_id"]],
        )
        for q in questions
    ]


def packet(
    path, cases, reader, *, timed=False, questions=None, study_id=None, phase=None
):
    path.mkdir(parents=True, exist_ok=True)
    if questions is None:
        questions = [
            {"reader": reader, "case_id": c["case_id"], "trigger_row": str(i)}
            for c in cases
            for i in c["triggers"]
        ]
    if not study_id or phase not in {
        "initial",
        "second",
        "pending",
        "reference",
        "adjudication",
    }:
        raise ValueError("Invalid study or phase")
    token = secrets.token_hex(16)
    questions = bind_questions(questions, cases, study_id, phase, token)
    _display(path / "evidence.html", cases, phase=phase)
    source = path / "evidence.jsonl"
    with source.open("x", encoding="utf8", newline="\n") as stream:
        for c in cases:
            stream.write(common.encode(c) + "\n")
    fields = [*(questions[0] if questions else forms.KEY), *forms.EDIT]
    if timed:
        fields.append("seconds")
    with (path / "answers.csv").open("x", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(questions)
    return {
        "packet_id": token,
        "evidence_sha256": common.digest(source),
        "viewer_sha256": common.digest(path / "evidence.html"),
        "questions": questions,
        "fields": fields,
    }


def offer_stratum(events):
    """Resolve copies locally before counting. Never count a record ID as a second owner."""
    groups = defaultdict(set)
    for i, e in enumerate(events):
        if (
            e["activity"] != CREATE
            or (clean(e["lifecycle"]) or "").lower() != "complete"
        ):
            continue
        eid = identifier(e["event_id"])
        key = (e.get("source"), e.get("version"), eid, i if not eid else None)
        groups[key].add(identifier(e["raw_offer_id"]))
    owners = set()
    for (_, _, eid, _), claims in groups.items():
        known = claims - {None}
        if len(known) > 1 or (not known and not eid):
            return "ambiguous"
        owners.add(next(iter(known), eid))
    return "multi" if len(owners) > 1 else "single" if owners else "none"


def prepare(args):
    readers = args.reviewers
    people = [
        forms._positive_id(p).casefold()
        for p in (*readers, *args.references, args.adjudicator)
    ]
    if (
        len(people) != len(set(people))
        or len(args.references) != 2
        or len(readers) < 2
        or len(readers) % 2
        or args.budget_seconds < 2
        or any(not clean(p) for p in people)
    ):
        raise ValueError("Need distinct roles, paired reviewers and a positive budget")
    if args.baseline != "raw":
        raise ValueError(
            "Full v2 observations can reveal future events. Use --baseline raw"
        )
    if args.out.exists() or args.out.resolve().is_relative_to(
        args.queue.parent.resolve()
    ):
        raise ValueError("Use a new study directory outside the sealed queue")
    digest = common.digest(args.queue)
    check_queue(args.queue)
    strata = defaultdict(list)
    excluded = extra = tied = collapsed = 0
    seen = set()
    for row in common.lines(args.queue):
        case = forms._positive_id(row["case_id"])
        if case in seen:
            raise ValueError("Duplicate application")
        seen.add(case)
        raw, more = project(row)
        if not raw:
            if more:
                tied += 1
            else:
                excluded += 1
            continue
        extra += more
        collapsed += raw["duplicate_anchors_collapsed"]
        strata[offer_stratum(raw["events"])].append(raw)
    if len(seen) - excluded - tied < len(readers) or digest != common.digest(
        args.queue
    ):
        raise ValueError("Need a stable queue and two applications per reviewer pair")
    rng = random.Random(args.seed)
    ordered = []
    for multi in sorted(strata):
        group = sorted(strata[multi], key=lambda c: c["case_id"])
        rng.shuffle(group)
        ordered.extend(group)
    design = {
        "version": VERSION,
        "study_id": secrets.token_hex(16),
        "excluded_tied_first": tied,
        "duplicate_anchors_collapsed": collapsed,
        "stratum_sizes": {name: len(group) for name, group in strata.items()},
        "seed": args.seed,
        "queue_sha256": digest,
        "verified_queue": True,
        "baseline": "raw",
        "seconds_per_reviewer_per_arm": args.budget_seconds,
        "initial_seconds": args.budget_seconds // 2,
        "second_seconds": args.budget_seconds - args.budget_seconds // 2,
        "cohort": getattr(args, "cohort", "natural"),
        "applications": len(ordered),
        "excluded_no_acceptance": excluded,
        "additional_anchors_excluded": extra,
        "scope": "first acceptance per application, event-time prefix, technical score only",
        "multiple_offers": sorted(c["case_id"] for c in strata["multi"]),
        "reviewers": readers,
        "references": args.references,
        "adjudicator": args.adjudicator,
        "packets": {},
        "reference_packets": {},
        "reason_codes": REASONS,
    }
    with fresh(args.out) as dest:
        for i, reader in enumerate(args.references, 1):
            raw = ordered.copy()
            rng.shuffle(raw)
            key = f"reference_{i}"
            design["reference_packets"][key] = packet(
                dest / key, raw, reader, study_id=design["study_id"], phase="reference"
            )
        for pair in range(len(readers) // 2):
            flip = rng.randrange(2)
            for period in range(2):
                subset = ordered[2 * pair + period :: len(readers)]
                random.Random(f"{args.seed}-{pair}-{period}").shuffle(subset)
                for slot in range(2):
                    idx = 2 * pair + slot
                    arm = "assisted" if slot ^ period ^ flip else "baseline"
                    key = f"reader_{idx + 1}/period_{period + 1}"
                    # No advice leaves the coordinator before a pinned initial response.
                    view = subset
                    design["packets"][key] = {
                        **packet(
                            dest / key,
                            view,
                            readers[idx],
                            timed=True,
                            study_id=design["study_id"],
                            phase="initial",
                        ),
                        "arm": arm,
                        "period": period + 1,
                        "reader": readers[idx],
                        "pair": pair + 1,
                    }
        forms._store(dest / "design.json", design)
    print("design_sha256", common.digest(args.out / "design.json"))
