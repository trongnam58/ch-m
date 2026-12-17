"""Screen from source, bind the operational queue and replay every displayed witness."""

import json
from argparse import Namespace
from collections import defaultdict, deque
from contextlib import redirect_stdout
from html import escape
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory

import pandas as pd

from src.kg import loan_encoder
from src.kg import loan_workflow as wf
from src.loan_v3 import common, d4
from src.loan_v32.storage import fresh
from src.loan_v35 import workflow as expert
from src.loan_v36 import policy as legal

from . import PROTOCOL, VERSION, release, screen

FILES = (
    "workflow.jsonl",
    "r12_review.jsonl",
    "coverage.json",
    "components.json",
    "affinity.json",
)
QUEUE = Path("technical/review/queue.jsonl")


def rank(encoder):
    if not encoder:
        return {}
    labels = {
        "contact_record": "completed customer call event log",
        "contact_content": "documented explanations provided to customer",
        "contact_transcript": "dated transcript of the completed call with the customer",
    }
    scores = loan_encoder.rank(
        encoder,
        {"proof": "evidence of a completed call and its content"},
        list(labels.values()),
    )["proof"]
    lookup = {row["activity"]: row["cosine"] for row in scores}
    return {k: lookup[v] for k, v in labels.items()}


def expected(frame):
    return {
        str(cid): len(positions)
        for cid, positions in frame.groupby(
            wf.CASE, sort=False, observed=True
        ).indices.items()
    }


def panel(folder, frame, source, pin, affinity):
    legal_graph = legal.audit(common.read(legal.KG))
    common.dump(folder / "components.json", legal_graph)
    common.dump(folder / "affinity.json", affinity)
    with (
        (folder / "workflow.jsonl").open("x", encoding="utf8", newline="\n") as output,
        (folder / "r12_review.jsonl").open("x", encoding="utf8", newline="\n") as queue,
    ):

        def writing():
            for row in screen.rows(frame, source, affinity):
                output.write(common.encode(row) + "\n")
                request = screen.referral(row)
                if request:
                    queue.write(common.encode(request) + "\n")
                yield row

        counts = screen.summary(writing(), expected(frame))
    common.dump(folder / "coverage.json", counts)
    common.seal(
        folder,
        "control-panel-v37",
        source=pin,
        events=source,
        version=VERSION,
        study_protocol=common.key(PROTOCOL),
        legal_graph=common.digest(legal.KG),
    )
    return counts


def verify_panel(folder, frame, source, pin, affinity):
    common.verify(folder, "control-panel-v37", FILES)
    with TemporaryDirectory() as tmp:
        draft = Path(tmp)
        counts = panel(draft, frame, source, pin, affinity)
        for name in (*FILES, "manifest.json"):
            common.check_sha(folder / name, common.digest(draft / name))
    return counts


def signature(eid, act, t, life, offer):
    t = pd.Timestamp(t)
    return (
        d4.clean(eid),
        act,
        t.tz_convert("UTC").isoformat() if pd.notna(t) and t.tzinfo else None,
        (d4.clean(life) or "").lower(),
        d4.clean(offer) if act.startswith("O_") else None,
    )


def links(frame, queue, source):
    # Raw and rendered orders differ. Match on full occurrence, never on a sorted offset alone.
    by_case = {
        str(cid): indices
        for cid, indices in frame.groupby(
            wf.CASE, sort=False, observed=True
        ).indices.items()
    }
    with queue.open(encoding="utf8") as f:
        for line in f:
            case = json.loads(line)
            cid = case["case_id"]
            positions = by_case.pop(cid, None)
            if positions is None or len(positions) != len(case["events"]):
                raise ValueError("Missing or repeated queue application")
            records = (
                frame.iloc[positions].assign(_position=positions).to_dict("records")
            )
            available = defaultdict(deque)
            for i, e in enumerate(records):
                sig = signature(
                    e.get("EventID"),
                    e[wf.ACT],
                    e[wf.TIME],
                    e.get(d4.LIFE),
                    e.get("OfferID"),
                )
                available[sig].append((i, e))
            seen = set()
            for e in case["events"]:
                sig = signature(
                    e["event_id"],
                    e["activity"],
                    e["time"],
                    e["lifecycle"],
                    e.get("raw_offer_id"),
                )
                if not available[sig] or e["event_node"] in seen:
                    raise ValueError("Unmatched or repeated queue event")
                seen.add(e["event_node"])
                candidates = available[sig]
                if len(candidates) > 1:
                    if "source_row" in e:
                        match = next(
                            (
                                pair
                                for pair in candidates
                                if pair[1]["_position"] == e["source_row"]
                            ),
                            None,
                        )
                        if match is None:
                            raise ValueError("Source occurrence mismatch")
                        candidates.remove(match)
                        i, raw = match
                    else:
                        if (
                            len(
                                {
                                    tuple(
                                        (k, type(v).__name__, str(v))
                                        for k, v in record.items()
                                        if k != "_position"
                                    )
                                    for _, record in candidates
                                }
                            )
                            > 1
                        ):
                            raise ValueError("Ambiguous queue occurrence")
                        i, raw = candidates.popleft()
                else:
                    i, raw = candidates.popleft()
                pos = raw["_position"]
                if e.get("source_row", pos) != pos:
                    raise ValueError("Source row disagreement")
                yield {
                    "case_id": cid,
                    "case_row": i,
                    "source_row": pos,
                    "event_id": sig[0],
                    "activity": sig[1],
                    "event_node": e["event_node"],
                    "review_row": e["event_row"],
                    "uid": common.key(source, VERSION, cid, sig[0], pos),
                }
    if by_case:
        raise ValueError("Queue omits applications")


def crosswalk(dest, frame, queue, source):
    fields = [
        "case_id",
        "event_id",
        "activity",
        "source_row",
        "case_row",
        "review_row",
        "event_node",
        "uid",
    ]
    with (
        (dest / "events.html").open("x", encoding="utf8", newline="\n") as html,
        (dest / "events.jsonl").open("x", encoding="utf8", newline="\n") as out,
    ):
        html.write(
            '<!doctype html><meta charset="utf-8"><title>Đối chiếu sự kiện</title><style>body{font:14px system-ui}th{position:sticky;top:0;background:#174961;color:white}td,th{padding:.5em;text-align:left}tr:nth-child(even){background:#eef5fa}tr:target{background:#ffe49c}</style><h1>Đối chiếu sự kiện</h1><p>Các chỉ số dòng bắt đầu từ 0. Dùng Ctrl+F để tìm mã sự kiện.</p><table><tr>'
        )
        html.write("".join("<th>" + k + "</th>" for k in fields) + "</tr>\n")
        for row in links(frame, queue, source):
            out.write(common.encode(row) + "\n")
            html.write(
                '<tr id="'
                + row["uid"]
                + '">'
                + "".join("<td>" + escape(str(row[k])) + "</td>" for k in fields)
                + "</tr>\n"
            )
        html.write("</table>")


def requests_page(root, dest):
    """An operational view for coordinators only. Never distribute with blinded forms."""
    tasks = {
        "contact_record": "Hồ sơ xác nhận cuộc gọi đã hoàn tất",
        "contact_content": "Tài liệu về nội dung tư vấn",
        "contact_transcript": "Bản ghi có nội dung và thời gian cuộc gọi hoàn tất",
        "chronology": "Xác minh thứ tự thời gian",
        "lifecycle": "Xác minh trạng thái hoạt động",
        "resolve_conflict": "Đối chiếu các bản ghi mâu thuẫn",
    }

    def link(record):
        label = record["event_id"] or "Khuyết mã"
        return f'<a href="events.html#{record["uid"]}">{escape(label)} · dòng {record["source_row"]}</a>'

    with (
        (root / "screen/r12_review.jsonl").open(encoding="utf8") as incoming,
        (dest / "review.html").open("x", encoding="utf8", newline="\n") as out,
    ):
        out.write(
            '<!doctype html><meta charset="utf-8"><title>Xác minh R12</title><style>body{font:16px system-ui;max-width:72rem;margin:auto;padding:2rem;color:#143042}article{border-top:1px solid #bcccd6;padding:1rem 0}a{color:#006759}small{color:#465863}</style><h1>R12 · Xác minh theo từng lần kiểm tra</h1><p>Dành cho điều phối viên. Chỉ số dòng bắt đầu từ 0. Log hoàn tất cuộc gọi chưa xác nhận nội dung tư vấn. Chi phí là đơn vị giả định.</p>'
        )
        for line in incoming:
            item = json.loads(line)
            out.write("<h2>" + escape(item["case_id"]) + "</h2>")
            for anchor in item["anchors"]:
                out.write(
                    "<article><strong>"
                    + escape(anchor["observed"])
                    + "</strong> · "
                    + link(anchor["anchor"])
                )
                for ref in anchor["witnesses"]:
                    if ref != anchor["anchor"]:
                        out.write(" · " + link(ref))
                out.write("<ol>")
                for plan in anchor["requests"]:
                    text = " + ".join(tasks[k] for k in plan["tasks"])
                    note = "" if plan["within_budget"] else " · vượt ngân sách"
                    out.write(
                        f"<li>{escape(text)} <small>({plan['cost']}{note})</small></li>"
                    )
                out.write("</ol></article>\n")


def receipt(root, source, pin, batch, cohort):
    if not batch.strip() or cohort not in ("natural", "challenge"):
        raise ValueError("Invalid batch identity")
    queue = root / QUEUE
    expert.check_queue(queue)
    inputs, meta = expert.verified_inputs(root / "technical/expert_run")
    manifest = common.read(queue.parent / "manifest.json")
    if (
        not inputs
        or manifest.get("inputs") != inputs
        or meta["inputs_sha256"].get("events") != source
    ):
        raise ValueError("Unbound queue inputs")
    panel = common.verify(root / "screen", "control-panel-v37", FILES)
    if panel["events"] != source or panel["source"] != pin:
        raise ValueError("Screen/queue source mismatch")
    return {
        "batch": batch,
        "cohort": cohort,
        "version": VERSION,
        "lock": pin,
        "events": source,
        "queue_sha256": common.digest(queue),
        "inputs": inputs,
        "technical_inputs": meta["inputs_sha256"],
        "protocol": common.key(PROTOCOL),
        "legal_graph": common.digest(legal.KG),
        "files": {
            name: common.digest(root / name)
            for name in (
                "technical/review/manifest.json",
                "screen/manifest.json",
                "events.html",
                "review.html",
                "events.jsonl",
            )
        },
    }


def authenticated(root, events, pin, batch, cohort, receipt_sha):
    path = common.check_sha(root / "receipt.json", receipt_sha)
    value = receipt(root, common.digest(events), pin, batch, cohort)
    if common.read(path) != value:
        raise ValueError("Review batch or source differs from trusted receipt")
    common.check_sha(path, receipt_sha)
    return value


def verify_workflow(root, events, pin, encoder=None, expected_receipt=None):
    path = root / "receipt.json"
    if expected_receipt:
        common.check_sha(path, expected_receipt)
    saved = common.read(path)
    source = common.digest(events)
    value = receipt(root, source, pin, saved["batch"], saved["cohort"])
    if saved != value:
        raise ValueError("Inconsistent workflow receipt")
    frame = pd.read_parquet(events)
    counts = verify_panel(root / "screen", frame, source, pin, rank(encoder))
    with TemporaryDirectory() as tmp:
        crosswalk(Path(tmp), frame, root / QUEUE, source)
        requests_page(root, Path(tmp))
        for name in ("events.html", "events.jsonl", "review.html"):
            common.check_sha(root / name, common.digest(Path(tmp) / name))
    common.check_sha(events, source)
    return {
        "receipt_sha256": common.digest(path),
        "applications": counts["applications"],
        "events": counts["events"],
        "r12": counts["r12"],
    }


def report(args):
    pin = release.check(args.lock_sha256)
    release.separate(args.out)
    if args.command == "verify-workflow":
        return dict(
            status="PASS",
            **verify_workflow(
                args.out, args.events, pin, args.encoder, args.receipt_sha256
            ),
        )
    source = common.digest(args.events)
    frame = pd.read_parquet(args.events)
    common.check_sha(args.events, source)
    affinity = rank(args.encoder)
    result = {}
    if args.command == "verify-screen":
        counts = verify_panel(args.out, frame, source, pin, affinity)
    else:
        with fresh(args.out) as dest:
            folder = dest
            if args.command == "workflow":
                folder = dest / "screen"
                folder.mkdir()
                with redirect_stdout(StringIO()):
                    expert.workflow(
                        Namespace(events=args.events, out=dest / "technical")
                    )
                crosswalk(dest, frame, dest / QUEUE, source)
            counts = panel(folder, frame, source, pin, affinity)
            if args.command == "workflow":
                requests_page(dest, dest)
                info = receipt(dest, source, pin, args.batch, args.cohort)
                common.dump(dest / "receipt.json", info)
                result.update(
                    batch=args.batch,
                    receipt_sha256=common.digest(dest / "receipt.json"),
                )
            common.check_sha(args.events, source)
    return dict(
        status="PASS",
        command=args.command,
        out=str(args.out),
        applications=counts["applications"],
        events=counts["events"],
        r12=counts["r12"],
        **result,
    )
