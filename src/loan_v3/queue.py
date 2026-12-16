"""Read-only projection of a v2 expert run into a traceable human review queue."""

from __future__ import annotations

import json
from collections import Counter
from itertools import groupby
from pathlib import Path

import pandas as pd

from src.kg.loan_knowledge import summary as component_summary
from src.loan_v3.common import digest as sha
from src.loan_v3.common import dump, encode, fresh, read, seal
from src.loan_v3.common import key as identifier

# References to observed controls are navigation aids, never legal predicates.
PARTS = {
    "Art5(1)": (
        ("send_after_creation", "sent_before_acceptance"),
        "Tra bản thông tin tiêu chuẩn, phiên bản, cách giao và thời điểm ràng buộc.",
    ),
    "Art6(1)": (
        ("send_after_creation", "sent_before_acceptance"),
        "Xác minh chế độ sản phẩm, mẫu thông tin phù hợp và thời điểm ràng buộc.",
    ),
    "Art8(1)": (
        ("creation_seen", "positive_score_on_creation"),
        "Tra chứng từ đánh giá, phạm vi áp dụng và mốc giao kết của đúng offer.",
    ),
    "Art8(2)": (
        (),
        "Tra hạn mức trước và sau, thời điểm thay đổi và chứng từ đánh giá lại. Loại đơn chỉ là gợi ý.",
    ),
    "Art11(1)": (
        (),
        "Tra từng lần thay đổi lãi suất, ngày hiệu lực và thông báo tương ứng.",
    ),
    "Art14(1)": (
        (),
        "Tra giao kết, ngày nhận điều khoản, kênh và thời gian ghi nhận yêu cầu rút.",
    ),
}
ACTIONS = {
    "verify_activity_mapping": "Thẩm định ý nghĩa hoạt động",
    "verify_clause_scope": "Xác định phạm vi áp dụng riêng từng khoản",
    "locate_trigger_record": "Tìm bản ghi kích hoạt",
    "verify_window_start_documents": "Đối chiếu ngày bắt đầu thời hạn",
    "review_notice_channel_and_applicable_deadline": "Kiểm tra kênh thông báo và thời hạn",
    "link_events_to_offer": "Xác nhận sự kiện thuộc offer nào",
    "verify_dated_assessment_for_accepted_offer": "Tìm chứng từ đánh giá có thời điểm",
    "verify_significant_increase_on_existing_agreement": "Xác minh mức tăng trên thỏa thuận đã có",
    "verify_channel_coverage": "Xác nhận giới hạn lịch sử của kênh",
    "verify_event_identity_and_time": "Xác minh định danh và thời điểm",
    "verify_event_order": "Đối chiếu thứ tự",
}
OBS = {
    "creation_seen": "Bản ghi tạo offer",
    "positive_score_on_creation": "Điểm dương trên dòng tạo trước chấp nhận",
    "send_after_creation": "Gửi sau khi tạo",
    "sent_before_acceptance": "Gửi trước khi chấp nhận",
    "no_refusal_for_accepted_offer": "Dấu vết từ chối offer đã chấp nhận",
}
SIGNAL_LABELS = {
    "ZERO": "Chỉ ghi nhận điểm 0",
    "POSITIVE": "Ghi nhận điểm dương",
    "INSUFFICIENT": "Thiếu căn cứ",
    "CONFLICT": "Bằng chứng mâu thuẫn",
    "NOT_ACTIVATED": "Không có mốc cần kiểm",
}
REQUEST_LABELS = {
    "acceptance_record": "Dòng chấp nhận gốc có định danh offer",
    "signed_offer": "Bản offer có chữ ký",
    "transaction_bridge": "Liên kết giao dịch đã xác minh",
    "reconciled_ownership": "Kết quả đối chiếu mã offer tại nguồn",
    "dated_creation": "Dòng tạo offer có thời điểm",
    "source_timestamp": "Dấu thời gian gốc",
    "event_binding": "Liên kết với đúng sự kiện",
    "original_score": "Điểm tại nguồn",
    "reconciled_score": "Kết quả đối chiếu các điểm mâu thuẫn",
    "original_creation": "Bản ghi tạo offer gốc",
    "source_lifecycle": "Trạng thái vòng đời gốc",
    "dated_acceptance": "Dòng chấp nhận có thời điểm",
}
FILES = (
    "expert.jsonl",
    "expert.cases.jsonl",
    "context.jsonl",
    "expert.jsonl.manifest.json",
    "context.jsonl.manifest.json",
    "experiment.json",
)


OUTPUTS = ("queue.jsonl", "summary.json", "index.html", "mapping_review.jsonl")
INLINE_LIMIT = 16 * 1024**2


def verified_inputs(run):
    hashes = {name: sha(run / name) for name in FILES}
    experiment = read(run / "experiment.json")
    meta = read(run / "expert.jsonl.manifest.json")
    context = read(run / "context.jsonl.manifest.json")
    if (
        "expert" not in experiment["modes"]
        or any(experiment["outputs_sha256"].get(k) != hashes[k] for k in FILES[:-1])
        or context["format"] != "loan-evidence-kg-v1"
        or meta["engine"] != "loan-kg-symbolic-v2"
        or meta["output_sha256"] != hashes["expert.jsonl"]
        or meta["dossiers_sha256"] != hashes["expert.cases.jsonl"]
        or meta["context_graph_sha256"] != hashes["context.jsonl"]
        or context["output_sha256"] != hashes["context.jsonl"]
        or not {"events", "mapping"} <= context["inputs_sha256"].keys()
        or any(
            meta["inputs_sha256"].get(k) != v
            for k, v in context["inputs_sha256"].items()
        )
    ):
        raise ValueError("Inconsistent v2 experiment, inputs or SHA-256")
    return hashes, meta


def event_rows(nodes):
    """Only original fields are exposed to the reviewer study and review_signals."""
    result = []
    for key, node in nodes.items():
        if node["label"] != "Event":
            continue
        when = node["timestamp"]
        if when is not None:
            stamp = pd.Timestamp(when)
            if pd.isna(stamp) or stamp.tzinfo is None:
                raise ValueError("Event time must include its timezone")
            when = stamp.tz_convert("UTC").isoformat()
        raw = node.get("raw_offer_id", node.get("source_offer"))
        result.append(
            {
                "event_node": key,
                "event_id": node["event_id"],
                "time": when,
                "activity": node["activity"],
                "lifecycle": node["lifecycle"],
                "offer_id": raw,
                "raw_offer_id": raw,
                "score": node.get("raw_credit_score"),
            }
        )
    # Dict order in the v2 KG can be grouped by owner. Ties remain unresolved.
    result.sort(
        key=lambda e: (
            e["time"] is None,
            pd.Timestamp(e["time"]) if e["time"] else None,
            e["event_node"],
        )
    )
    for i, event in enumerate(result):
        event["event_row"] = i
    return result


def group_tasks(units, nodes, context):
    """Group requests, retaining each original target. Never merge decisions."""
    tasks = {}
    for line, row in units:
        offer, clause = row["offer_id"], row["clause"]
        for i, task in enumerate(row["review_tasks"]):
            action = task["action"]
            target = {
                "offer_id": offer,
                "clause": clause,
                "line": line,
                "task_index": i,
            }
            group = {"request": task}
            if action == "verify_activity_mapping":
                role = task["role"]
                mapping = nodes["role:" + role]["mapping"]
                group["mapping_context"] = {**context, "role": role, "mapping": mapping}
                group["mapping_key"] = identifier(group["mapping_context"])
            elif action == "link_events_to_offer":
                # One lookup can serve multiple offers but each link needs validation.
                group["candidate_links_only"] = True
            else:
                group["offer_id"] = offer
                if action != "locate_trigger_record":
                    group["clause"] = clause
            tasks.setdefault(encode(group), {**group, "targets": []})["targets"].append(
                target
            )
    return list(tasks.values())


def project(graph, dossier, units, meta):
    from src.loan_v3.reasoning import review_signals

    case = graph["case_id"]
    nodes = graph["nodes"]
    root = nodes["case"]
    expected = {n["offer_id"] for n in nodes.values() if n["label"] == "Offer"} or {
        None
    }
    offers = dossier["offers"]
    if (
        not isinstance(case, str)
        or not case.strip()
        or root["case_id"] != case
        or dossier["case_id"] != case
        or len(offers) != len(expected)
        or {o["offer_id"] for o in offers} != expected
    ):
        raise ValueError("Mismatched application or offer identifiers")
    events = event_rows(nodes)
    keys = {e["event_node"] for e in events}
    index = {(r["offer_id"], r["clause"]): (n, r) for n, r in units}
    clauses = set(meta["measurement_policy"])
    if (
        not clauses
        or not clauses <= PARTS.keys()
        or len(index) != len(units)
        or set(index) != {(o, c) for o in expected for c in clauses}
        or any(r["case_id"] != case or r["mode"] != "expert" for _, r in units)
    ):
        raise ValueError("Missing or duplicated v2 result")
    types = sorted(root.get("application_types", []))
    context = {
        "application_types": types,
        "mapping_sha256": meta["inputs_sha256"]["mapping"],
        "source_sha256": meta["inputs_sha256"]["events"],
        "domain_sha256": meta["inputs_sha256"].get("domain"),
        "validity": "verify_product_version_and_effective_period",
    }
    observations = []
    output = []
    for offer in offers:
        oid = offer["offer_id"]
        observed = offer["observations"]
        observations.append({"offer_id": oid, "observations": observed})
        components = offer["components"]
        if (
            len(components) != len(clauses)
            or {c["clause"] for c in components} != clauses
        ):
            raise ValueError("Missing or duplicated dossier component")
        if any(
            k not in keys for item in observed.values() for k in item["event_nodes"]
        ):
            raise ValueError("Unknown observation event")
        result = []
        for component in components:
            clause = component["clause"]
            line, row = index[oid, clause]
            if component != component_summary(row):
                raise ValueError("Dossier and expert evidence differ")
            linked = [
                e["event_node"] for e in row["evidence"] + row["unassigned_evidence"]
            ]
            for task in row["review_tasks"]:
                linked.extend(task.get("event_nodes", []))
                if task.get("event_node"):
                    linked.append(task["event_node"])
            if set(linked) - keys:
                raise ValueError("Unknown source event in v2 result")
            controls, request = PARTS[clause]
            result.append(
                {
                    "clause": clause,
                    "status": row["status"],
                    "reason": row["reason"],
                    "expert_line": line,
                    "source_span": row.get("source_span"),
                    "reference_component": row["reference_component"],
                    "scope": row["scope"],
                    "observed_controls": {
                        key: observed[key] for key in controls if key in observed
                    },
                    "application_types_hint": types if clause == "Art8(2)" else [],
                    "review_request": request if row["status"] == "REVIEW" else None,
                    "missing_evidence": component["missing_evidence"],
                    "assigned": component["evidence"],
                    "unassigned": component["unassigned"],
                    "quality_issues": component["quality_issues"],
                    "blockers": component["diagnostics"].get("blockers", []),
                    "notice": component["notice"],
                }
            )
        output.append({"offer_id": oid, "components": result})
    return {
        "case_id": case,
        "events": events,
        "offers": output,
        "observations": observations,
        "assistance": review_signals(events),
        "tasks": group_tasks(units, nodes, context),
        "application_types": types,
        "observation_window": root.get("observation_window"),
    }


def iter_cases(run, meta):
    seen = set()
    with (
        (run / "context.jsonl").open(encoding="utf8") as context,
        (run / "expert.cases.jsonl").open(encoding="utf8") as dossiers,
        (run / "expert.jsonl").open(encoding="utf8") as results,
    ):
        units = groupby(
            enumerate(map(json.loads, results), 1), key=lambda x: x[1]["case_id"]
        )
        for graph, dossier, (case, group) in zip(
            map(json.loads, context), map(json.loads, dossiers), units, strict=True
        ):
            if case in seen:
                raise ValueError("Duplicate application")
            seen.add(case)
            yield project(graph, dossier, list(group), meta)
    if not seen:
        raise ValueError("Empty experiment")


PAGE = """<!doctype html><html lang="vi"><head><meta charset=utf-8>
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'">
<title>Đối chiếu hồ sơ BPIC2017</title>
<style>
body{margin:auto;padding:1rem;max-width:1160px;background:#f2f6f6;color:#152f39;font:16px/1.5 system-ui}
header,section{padding:1rem 1.3rem;margin-bottom:1rem;border:1px solid #d6dede;border-radius:12px;background:white}
h1,h2,h3{line-height:1.2;margin:.6rem 0}h1{font-size:1.6rem}h2{font-size:1.25rem}
small{color:#4b656d}b,summary{color:#005d5c}summary{cursor:pointer;font-weight:600}
details{border-top:1px solid #ddd;padding:.7rem 0}p{margin:.4rem 0}
input,button{font:inherit;border:1px solid #75858a;padding:.5rem;border-radius:6px;max-width:92%;margin:.2rem}
button{cursor:pointer;background:#005d5c;color:white}button:disabled{opacity:.5}
pre{white-space:pre-wrap;overflow-wrap:anywhere;background:#f4f7f7;padding:.8rem}
div{overflow:auto}table{width:100%;font-size:.91rem;border-collapse:collapse}td,th{text-align:left;padding:.45rem;border-bottom:1px solid #ddd}th{background:#e5f0ee}
</style></head><body>
<header><small>BPIC2017 · BẢN RÀ SOÁT CỤC BỘ</small>
<h1>Đối chiếu hồ sơ và chứng cứ</h1>
<p>Điểm số và các dấu vết chỉ hỗ trợ tra cứu. Mỗi khoản và offer cần xác minh riêng. Không tự động chọn ứng viên khi thiếu liên kết.</p>
<p id="stats"></p><label id="upload" hidden>Mở queue.jsonl trong thư mục này <input type="file" id="file"></label>
<p><label>Mã hồ sơ <input id="q" type="search" list="matches" autocomplete="off"></label>
<datalist id="matches"></datalist><button id="open">Mở</button>
<button id="prev">Trước</button><button id="next">Sau</button></p>
<small role="status" id="info"></small></header><main id="case"></main>
<script>
const cfg=__DATA__;
const $=id=>document.getElementById(id), root=$('case'), q=$('q');
const table=(el,head,rows)=>{
 let t=add(add(el,'div'),'table'), tr=add(t,'tr');
 head.forEach(k=>add(tr,'th',k));
 for(const row of rows){tr=add(t,'tr');row.forEach(v=>add(tr,'td',v??'—'))}
};
function add(parent,tag,txt){
 const el=document.createElement(tag);
 if(txt!==undefined) el.textContent=txt;
 parent.append(el);return el;
}
function block(el,name){const b=add(el,'details');add(b,'summary',name);return b}
const pretty=(el,obj)=>add(el,'pre',JSON.stringify(obj,null,2));
const list=values=>values.join(', ')||'—';
function draw(c){
 let s=add(root,'section');add(s,'h2',c.case_id);add(s,'small',list(c.application_types));
 add(s,'h3','Dấu vết nhận đề nghị và điểm ghi trên dòng tạo');
 for(const a of c.assistance){
  const b=block(s,(cfg.statuses[a.status]||a.status)+(a.trigger?' · '+a.trigger:''));
  if(a.status==='NOT_ACTIVATED')continue;
  add(b,'p','Mã tại mốc chấp nhận · '+(a.confirmed??'Chưa xác nhận'));
  if(!a.confirmed&&a.candidates.length)add(b,'p','Các mã cần kiểm chứng · '+list(a.candidates));
  for(const tie of a.ties||[])add(b,'p','Đồng hạng, chưa chọn · '+list(tie));
  add(b,'p','Sự kiện làm căn cứ · '+list(a.witnesses));
  for(const req of a.requests) add(b,'p','Phương án tra cứu · '+req.map(r=>cfg.requests[r]||r).join(' + '));
 }
 s=add(root,'section');add(s,'h2','Các yêu cầu đã gộp');
 add(s,'p','Mở từng yêu cầu để xem phạm vi và các dòng gốc trong expert.jsonl. Thẩm định lại sản phẩm, phiên bản và hiệu lực trước khi dùng ánh xạ.');
 for(const task of c.tasks){
  const r=task.request;
  const b=block(s,(cfg.actions[r.action]||r.action)+(r.role?' · '+r.role:'')+' ('+task.targets.length+')');
  if(r.question)add(b,'p',r.question);
  table(b,['Offer','Khoản','Dòng gốc','Chỉ số tác vụ'],task.targets.map(t=>[t.offer_id,t.clause,t.line,t.task_index]));
  pretty(b,task.mapping_context??r);
 }
 for(const [i,o] of c.offers.entries()){
  s=add(root,'section');add(s,'h2',o.offer_id??'Chưa có mã offer');
  table(s,['Quan sát trên log','Trạng thái','Mã sự kiện'],Object.entries(c.observations[i].observations).map(([k,v])=>[cfg.obs[k]||k,v.state,list(v.event_nodes)]));
  for(const a of o.components){
   const b=block(s,a.clause+' · '+a.status+' · '+a.reason);
   if(a.review_request)add(b,'p',a.review_request);
   if(a.notice)add(b,'p',a.notice);
   add(b,'p','Đối chiếu dòng '+a.expert_line+' trong expert.jsonl');
   for(const m of a.missing_evidence)if(m.request&&m.request!==a.notice)add(b,'p',m.request);
   pretty(block(b,'Căn cứ và giới hạn'),a);
  }
 }
 s=add(root,'section');add(s,'h2','Dòng sự kiện theo thời gian UTC');
 add(s,'small','Thứ tự hiển thị không phân định sự kiện trùng giờ hoặc thiếu giờ.');
 table(s,['Dòng','UTC','Hoạt động','Vòng đời','Nút sự kiện','Offer gốc','Điểm'],c.events.map(e=>[e.event_row,e.time,e.activity,e.lifecycle,e.event_node,e.raw_offer_id,e.score]));
}
let pos=0,ticket=0;
const rows=cfg.index;
async function go(i){
 const ticketNow=++ticket;root.replaceChildren();
 if(i<0||i>=rows.length){$('info').textContent='Không tìm thấy mã hồ sơ';return}
 pos=i;const [id,start,length,hash]=rows[i];q.value=id;
 $('prev').disabled=!i;$('next').disabled=i===rows.length-1;
 try{
  let c=cfg.inline?.[i];
  if(!c){
   const f=$('file').files[0];
   if(!f){$('info').textContent='Chọn tệp queue.jsonl để bắt đầu';return}
   const data=await f.slice(start,start+length).arrayBuffer();
   const actual=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',data)),b=>b.toString(16).padStart(2,'0')).join('');
   if(hash!==actual) throw Error();
   c=JSON.parse(new TextDecoder().decode(data));
  }
  if(ticketNow!==ticket)return;
  if(c.case_id!==id)throw Error();
  $('info').textContent=(i+1)+' / '+rows.length;draw(c);
 }catch{if(ticketNow===ticket){root.replaceChildren();$('info').textContent='Không thể xác minh hồ sơ. Kiểm tra tệp queue.jsonl và hỗ trợ Web Crypto.'}}
}
function suggest(){
 $('matches').replaceChildren();let count=0;
 for(const [id] of rows)if(id.toLowerCase().includes(q.value.toLowerCase())){
  add($('matches'),'option').value=id;if(++count===60)break;
 }
}
function lookup(){
 const i=rows.findIndex(row=>row[0]===q.value.trim());go(i);
}
q.oninput=suggest;q.onkeydown=e=>{if(e.key==='Enter')lookup()};
$('stats').textContent=rows.length+' hồ sơ · '+cfg.summary.original_tasks+' lượt yêu cầu · '+cfg.summary.grouped_tasks+' nhóm tra cứu trong hồ sơ';
$('upload').hidden=!!cfg.inline;$('file').onchange=()=>go(pos);
$('open').onclick=lookup;$('prev').onclick=()=>go(pos-1);$('next').onclick=()=>go(pos+1);
suggest();go(0);
</script></body></html>"""


def output(run, folder, inputs, meta):
    import hashlib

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
        PAGE.replace("__DATA__", payload), encoding="utf8"
    )
    if any(sha(run / name) != value for name, value in inputs.items()):
        raise ValueError("Input changed during queue generation")
    seal(folder, "queue", inputs=inputs)
    return summary


def run(args):
    inputs, meta = verified_inputs(args.run)
    expected = getattr(args, "experiment_sha256", None)
    if expected is not None and inputs["experiment.json"] != expected.lower():
        raise ValueError("Unexpected v2 experiment fingerprint")
    with fresh(args.out) as dest:
        summary = output(args.run, dest, inputs, meta)
    print(encode(summary))
    return 0


def register(subparsers):
    parser = subparsers.add_parser(
        "queue",
        help="Review the evidence and repeated tasks of a verified v2 expert run",
    )
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument(
        "--experiment-sha256",
        help="Optional independently pinned SHA-256 of the v2 experiment.json",
    )
    parser.add_argument("--out", type=Path, required=True)
    parser.set_defaults(handler=run)
