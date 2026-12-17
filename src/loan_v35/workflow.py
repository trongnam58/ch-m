"""Render the full operational queue. Study packets use a separate time-limited projection."""

import json
from collections import Counter

from scripts.run_loan_compliance import main as pipeline
from src.loan_v3 import queue
from src.loan_v3.common import (
    check_sha,
    digest,
    dump,
    encode,
    lines,
    seal,
    verify,
    write_rows,
)
from src.loan_v3.queue import (
    ACTIONS,
    INLINE_LIMIT,
    OBS,
    REQUEST_LABELS,
    SIGNAL_LABELS,
    iter_cases,
    sha,
    verified_inputs,
)
from src.loan_v3.reasoning import ACCEPT, clean, minimal_requests, timestamp
from src.loan_v32.storage import fresh

from . import VERSION
from .evidence import assess, compare, is_anchor, normalize
from .provenance import SourceRows, coordinator_note


def review_page():
    """Reuse the sealed viewer and expose provenance only in the full review UI."""
    page = queue.PAGE
    replacements = {
        "BẢN RÀ SOÁT CỤC BỘ": "V3.5 · HỒ SƠ ĐẦY ĐỦ · KHÔNG DÙNG LÀM PHIẾU MÙ",
        "for(const a of c.assistance){": """if(c.coordinator?.undated_excluded){
          const warning=block(s,'Điều phối viên · Cần đối chiếu thời gian');
          add(warning,'p','Có sự kiện thiếu giờ. Kết quả trên phiếu mù có thể khác hồ sơ đầy đủ.');
          table(warning,['Mốc','Hồ sơ đầy đủ','Phiếu theo mốc'],
            c.coordinator.scope_changes.map(x=>[x.trigger,x.full,x.prefix]));
        }
        if(c.certificate_check){
          const x=c.certificate_check;
          const audit=block(s,'Đối chiếu chứng cứ KG và SQL');
          table(audit,['Phép kiểm','Kết quả'],[
           ['Trạng thái và chủ',x.status_and_owner_agree?'Khớp':'Cần kiểm tra'],
           ['Lý do chung về mâu thuẫn',list(x.common_conflicts)],
           ['Chỉ có ở KG',list(x.kg_only)],['Chỉ có ở SQL',list(x.sql_only)],
           ['Căn cứ KG',x.kg?(x.kg.sufficient?'Đủ':'Cần kiểm tra'):'Chưa đánh giá'],
           ['Căn cứ SQL',x.sql?(x.sql.sufficient?'Đủ':'Cần kiểm tra'):'Chưa đánh giá']
          ]);
        }
        for(const a of c.assistance){""",
        "for(const req of a.requests)": """table(b,['Thuộc tính','Quan sát tại mốc'],[
          ['Chủ offer',a.owner_verified?'Đã xác minh':'Chưa xác minh'],
          ['Dấu điểm quan sát',list(a.observed_score_signs||[])],
          ['Tính nhất quán',a.consistency],
          ['Còn thiếu hoặc mâu thuẫn',list(a.gaps||[])]
        ]);
        if(a.gaps?.length) add(b,'p','Lý do tra tiếp hoặc chuyển duyệt · '+list(a.gaps));
        for(const req of a.requests)""",
        "'Nút sự kiện','Offer gốc'": "'Nút sự kiện','EventID gốc','Nguồn','Phiên bản','Offer gốc'",
        "e.event_node,e.raw_offer_id": "e.event_node,e.event_id,e.source,e.version,e.raw_offer_id",
    }
    for marker, content in replacements.items():
        if page.count(marker) != 1:
            raise ValueError("Incompatible baseline review template")
        page = page.replace(marker, content)
    return page


def output(run, folder, inputs, meta, events):
    import hashlib

    origin = SourceRows(events, meta["inputs_sha256"]["events"])
    counts = Counter()
    states = Counter()
    by_action = Counter()
    grouped = Counter()
    signals = Counter()
    mappings = {}
    single_roles = set()
    refs = 0
    unique_refs = 0
    index = []
    queue = folder / "queue.jsonl"
    with queue.open("xb") as stream:
        for case in iter_cases(run, meta):
            origin.attach(case)
            case["assistance"] = assess(case["events"])
            case["coordinator"] = coordinator_note(case)
            counts["undated_review"] += int(case["coordinator"]["undated_excluded"])
            if sum(is_anchor(normalize(e)) for e in case["events"]) == 1:
                comparison = case["certificate_check"] = compare(case["events"])
                counts["reason_differences"] += int(
                    bool(comparison["kg_only"] or comparison["sql_only"])
                )
                counts["status_or_owner_differences"] += int(
                    not comparison["status_and_owner_agree"]
                )
            counts["applications"] += 1
            counts["events"] += len(case["events"])
            counts["offers"] += sum(o["offer_id"] is not None for o in case["offers"])
            for offer in case["offers"]:
                states.update(c["status"] for c in offer["components"])
            signals.update(a["status"] for a in case["assistance"])
            linked = set()
            for task in case["tasks"]:
                req = task["request"]
                action = req["action"]
                n = len(task["targets"])
                by_action[action] += n
                grouped[action] += 1
                if action == "verify_activity_mapping":
                    token = task["mapping_key"]
                    entry = mappings.setdefault(
                        token,
                        {
                            "mapping_key": token,
                            "context": task["mapping_context"],
                            "applications": 0,
                            "mentions": 0,
                        },
                    )
                    entry["applications"] += 1
                    entry["mentions"] += n
                    single_roles.add(req["role"])
                if action == "link_events_to_offer":
                    refs += n * len(req["event_nodes"])
                    linked.update(req["event_nodes"])
            unique_refs += len(linked)
            data = (encode(case) + "\n").encode("utf8")
            index.append(
                [
                    case["case_id"],
                    stream.tell(),
                    len(data),
                    hashlib.sha256(data).hexdigest(),
                ]
            )
            stream.write(data)
    origin.finish()
    if dict(states) != meta["counts"]:
        raise ValueError("Input and queue status counts differ")
    summary = {
        **counts,
        "components": states.total(),
        "by_status": dict(states),
        "signals": dict(signals),
        "original_tasks": by_action.total(),
        "grouped_tasks": grouped.total(),
        "original_by_action": dict(by_action),
        "groups_by_action": dict(grouped),
        "mapping_roles": len(single_roles),
        "mapping_contexts": len(mappings),
        "link_event_mentions": refs,
        "distinct_case_events_for_linkage": unique_refs,
        "legal_decisions_added": 0,
    }
    dump(folder / "summary.json", summary)
    with (folder / "mapping_review.jsonl").open("xb") as stream:
        for token in sorted(mappings):
            stream.write((encode(mappings[token]) + "\n").encode("utf8"))
    inline = (
        [json.loads(line) for line in queue.read_bytes().splitlines()]
        if queue.stat().st_size <= INLINE_LIMIT
        else None
    )
    payload = encode(
        {
            "summary": summary,
            "index": index,
            "inline": inline,
            "actions": ACTIONS,
            "obs": OBS,
            "statuses": SIGNAL_LABELS,
            "requests": REQUEST_LABELS,
        }
    ).replace("<", r"\u003c")
    (folder / "index.html").write_text(
        review_page().replace("__DATA__", payload), encoding="utf8"
    )
    if any(sha(run / name) != value for name, value in inputs.items()):
        raise ValueError("Input changed during queue generation")
    seal(folder, "queue", inputs=inputs, version=VERSION)
    return summary


def check_queue(path):
    if (
        path.name != "queue.jsonl"
        or verify(path.parent, "queue", queue.OUTPUTS).get("version") != VERSION
    ):
        raise ValueError("Use a sealed 3.5 queue")


def workflow(args):
    with fresh(args.out) as dest:
        source = dest / "expert_run"
        pipeline(
            [
                "experiment",
                "--modes",
                "expert",
                "--events",
                str(args.events),
                "--out",
                str(source),
            ]
        )
        inputs, meta = verified_inputs(source)
        folder = dest / "review"
        folder.mkdir()
        print(encode(output(source, folder, inputs, meta, args.events)))


def build_queue(args):
    inputs, meta = verified_inputs(args.run)
    if (
        args.experiment_sha256
        and inputs["experiment.json"] != args.experiment_sha256.lower()
    ):
        raise ValueError("Unexpected v2 experiment fingerprint")
    with fresh(args.out) as folder:
        print(encode(output(args.run, folder, inputs, meta, args.events)))


def resolution(case, forms, root):
    events = case["events"]
    originals = {r["trigger"]: r for r in assess(events)}
    by_node = {e["event_node"]: e for e in events}
    used = set()
    transactions = {}
    if len(by_node) != len(events):
        raise ValueError("Non-unique event nodes")
    amendments = []
    for link in forms:
        node = link["event_node"]
        offer = link["offer_id"]
        before = originals.get(node)
        if (
            node in used
            or not before
            or link["case_id"] != case["case_id"]
            or not clean(offer)
            or before["status"] != "INSUFFICIENT"
            or "identity" not in before["gaps"]
            or not all(
                isinstance(link.get(k), str)
                and clean(link[k])
                and link[k] == link[k].strip()
                for k in (
                    "event_id",
                    "case_id",
                    "event_node",
                    "reviewer",
                    "basis",
                    "transaction_id",
                    "reviewed_at",
                    "offer_id",
                )
            )
        ):
            raise ValueError(
                "Unresolved identity and a complete independent review required"
            )
        used.add(node)
        transaction = link["transaction_id"].strip()
        if transactions.setdefault(transaction, offer) != offer:
            raise ValueError(
                "One transaction cannot confirm two owners in the same application"
            )
        event = by_node[node]
        if (
            event["activity"] != ACCEPT
            or normalize(event)["lifecycle"] != "complete"
            or not event["time"]
            or not clean(event["event_id"])
            or clean(event["offer_id"])
            or event["event_id"] != link["event_id"]
            or event["time"] != link["time"]
            or offer not in before["candidates"]
        ):
            raise ValueError("Cannot override an owner or bind an unknown candidate")
        at = timestamp(link["reviewed_at"])
        if at is None or at < timestamp(event["time"]):
            raise ValueError("Invalid review time")
        roles = []
        fingerprints = []
        for proof in link["documents"]:
            location = (root / proof["file"]).resolve()
            if (
                not location.is_relative_to(root.resolve())
                or not location.is_file()
                or location.stat().st_size == 0
            ):
                raise ValueError(
                    "Document must be inside the review packet and nonempty"
                )
            check_sha(location, proof["sha256"])
            if any(
                proof[k] != link[k] for k in ("case_id", "offer_id", "transaction_id")
            ):
                raise ValueError("Evidence scope differs")
            roles.append(proof["role"])
            fingerprints.append(proof["sha256"])
        if sorted(roles) not in minimal_requests(["identity"]) or len(
            set(fingerprints)
        ) != len(roles):
            raise ValueError("Inadequate identity evidence")
        amendments.append(
            {"case_id": case["case_id"], "review": link, "before": before}
        )
    # Evaluate each attestation separately. A later review must not silently
    # complete other missing links on the same application.
    for item in amendments:
        link = item["review"]
        changed = [
            dict(e, offer_id=link["offer_id"])
            if e["event_node"] == link["event_node"]
            else e
            for e in events
        ]
        item["after"] = next(
            r for r in assess(changed) if r["trigger"] == link["event_node"]
        )
    return amendments


def recheck(args):
    q = args.queue
    if q.name != "queue.jsonl":
        raise ValueError("Expected a sealed queue")
    check_queue(q)
    if args.out.resolve().is_relative_to(q.parent.resolve()):
        raise ValueError("Keep review outside the sealed queue")
    source = digest(q)
    submitted = digest(args.links)
    forms = {}
    for line in lines(args.links):
        if line["queue_sha256"] != source:
            raise ValueError("Different review cohort")
        forms.setdefault(line["case_id"], []).append(line)
    if not forms:
        raise ValueError("Empty review")
    changes = []
    with q.open(encoding="utf8") as f:
        for line in f:
            case = json.loads(line)
            if match := forms.pop(case["case_id"], None):
                changes.extend(resolution(case, match, args.links.parent))
    if forms or digest(q) != source or digest(args.links) != submitted:
        raise ValueError("Unmatched case or changed inputs")
    with fresh(args.out) as out:
        write_rows(out / "technical_rechecks.jsonl", changes)
        dump(
            out / "summary.json",
            {
                "links": len(changes),
                "legal_decisions_added": 0,
                "basis": "Reviewer attestation and file hashes. Document content and reviewer independence require human verification.",
            },
        )
        seal(
            out,
            "technical-recheck",
            version=VERSION,
            queue_sha256=source,
            submitted_sha256=submitted,
        )
    print(f"Rechecked {len(changes)} technical links")
