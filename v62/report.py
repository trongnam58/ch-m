"""Export only counts, public questions and anonymous option selections."""
import argparse
import csv
import json
from pathlib import Path

from v5.graph import sha
from v60 import RULES
from v60.data import require
from v60.run import write
from .qa import ARMS, mark, summarize
from .questions import FILE, TERMS, audit_bank, bank, prompt_row
from .reader import answer
from .run import BASE


def load(file):
    return json.loads(file.read_bytes())


def save(path,rows):
    with path.open("x",encoding="utf-8-sig",newline="") as f:
        writer = csv.DictWriter(f,fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def check_sources(data):
    for name,expected in data["code"].items():
        source = Path(__file__).with_name(name)
        require(sha(source.read_bytes().replace(b"\r\n",b"\n"))==expected,"Source drift "+name)


def interval(d):
    low,high = d["ci95_pp"]
    return f"{d['delta_pp']:+.3f} [{low:.3f}, {high:.3f}]"


def comparison(data,split):
    check_sources(data)
    c = data["cohort"]
    old = load(BASE/(split+".json"))["comparison"]
    require(data["decision_digest"]==old["decision_digest"] and c==old["cohort"],"Different runs")
    m = data["metrics"]
    lines = [f"## {split} · {c['cases']:,} hồ sơ, {c['events']:,} sự kiện","",
             f"Khớp {22*c['cases']:,} quyết định với v6.1. Kiểm tra quyền trên cùng một P2. "
             "Mỗi lượt là một cặp hồ sơ và quy tắc có nhãn SATISFIED.","",
             "| Quy tắc | Đạt | Trực tiếp v6.1 | Trực tiếp v6.2 giữ quyền | Thêm xác nhận ký | Trực tiếp hoặc ký | Chưa đủ |",
             "|---|---:|---:|---:|---:|---:|---:|"]
    rows = []
    for name in (*RULES,"all"):
        codes = RULES if name=="all" else (name,)
        def n(field):
            return sum(m.get(k+"/"+field,0) for k in codes)
        full = n("direct")+n("signed")
        prior = sum(old["metrics"]["50/"+k+"/exact"] for k in codes)
        require(prior==n("direct") and full+n("unresolved")==n("yes"),"Packet count mismatch")
        r = dict(split=split,rule=name,satisfied=n("yes"),v61_exact=prior,
                 fixed_exact=n("direct"),signed_only=n("signed"),direct_or_signed=full,
                 remaining=n("unresolved"))
        lines.append("| "+name+" | "+" | ".join(f"{v:,}" for v in list(r.values())[2:])+" |")
        r.update(signed_with_fragment=n("signed_with_fragment"),greedy=n("greedy"),
                 plan25=n("plan25"),plan50=n("plan50"),plan75=n("plan75"),plan100=n("plan100"))
        rows.append(r)
    total = rows[-1]
    ci = data["paired"]["all"]
    def rate(field):
        return f"{100*total[field]/total['satisfied']:.2f}%"
    lines += ["",f"Trích dẫn trực tiếp giữ nguyên {rate('fixed_exact')}. Nếu người xem được nhận xác nhận có chữ ký, mức bao phủ kết hợp là {rate('direct_or_signed')} ({interval(ci['signed'])} điểm %). "
              f"Trong phần tăng, {total['signed_with_fragment']:,} lượt đã có mảnh bằng chứng, còn {total['signed_only']-total['signed_with_fragment']:,} lượt có mốc kích hoạt làm điểm kiểm tra. "
              "Chữ ký chứng thực phát biểu của bên phát hành. Người xem vẫn phải tin bên đó đã kiểm tra đúng lịch sử bị ẩn.","",
              f"Đã từ chối {m['denied']:,} yêu cầu sai quyền mô phỏng và {m['negative_receipt_checks']:,} lần kiểm tra với chữ ký hỏng hoặc người nhận khác.","",
              "### Cùng người xem, thay lựa chọn trước khi phát hành","",
              "Chỉ dùng khi có danh sách sự kiện được phê duyệt riêng. Giữ nguyên số vị trí cho nhóm offer và nhóm cuộc gọi trong từng hồ sơ. "
              "Cột 25–100% là xác suất mô phỏng cho phép chọn mỗi nhánh từng bị ẩn. Cột ưu tiên loại và cột 50% dùng chung danh sách ứng viên.","",
              "| Quy tắc | Gốc | 25% | Ưu tiên loại ở 50% | Tối ưu 50% | 75% | 100% |",
              "|---|---:|---:|---:|---:|---:|---:|"]
    for r in rows:
        lines.append("| "+r["rule"]+" | "+" | ".join(f"{r[k]:,}" for k in
                     ("fixed_exact","plan25","greedy","plan50","plan75","plan100"))+" |")
    lines += ["",f"Ở mức 50%, thay {m['moved/50']:,} vị trí trên {m['changed/50']:,} hồ sơ. "
              f"Độ phủ trực tiếp đạt {rate('plan50')}, tăng {interval(ci['plan50'])} điểm % so với gốc. "
              f"Đối chứng ưu tiên loại đạt {rate('greedy')}. Chênh lệch với đối chứng này là {interval(ci['vs_greedy'])} điểm %. "
              "Không cộng các xác nhận có chữ ký vào phép đo này.",""]
    return lines,rows


def qa_section(data):
    check_sources(data)
    require(sha(FILE.read_bytes().replace(b"\r\n",b"\n"))==data["questions_sha256"],"Question drift")
    items = bank()
    audit_bank(items)
    labels = {"lookup":"Lookup + BM25","expand":"Mở rộng một bước","graph":"GraphRAG"}
    top = ["## 48 câu hỏi công khai · "+data["model"],"",
           "Các nhánh dùng cùng câu hỏi, thứ tự lựa chọn, mô hình, giới hạn bốn dòng và khuôn JSON. "
           "Cột đồng thời đòi hỏi đáp án đúng và đúng toàn bộ tập dòng nguồn, trước bất kỳ dự phòng nào. "
           "Cột bộ đọc ký hiệu là đối chứng chạy độc lập trên cùng bốn dòng.","",
           "| Phương pháp | Đủ nguồn | Đúng đáp án | Đúng tập nguồn | Đồng thời | Từ chối đúng khi thiếu | Trả lời dù thiếu | Bộ đọc ký hiệu | Token vào + ra |",
           "|---|---:|---:|---:|---:|---:|---:|---:|---:|"]
    groups,details = [],[]
    for arm in ARMS:
        report = data["arms"][arm]
        records = report["records"]
        require(summarize(records)==report["metrics"],"Score drift")
        control = []
        for it,rec in zip(items,records,strict=True):
            query = prompt_row(it.query,arm)
            cite = "".join(str(i) for i,x in enumerate(rec["retrieved"],1) if x in rec["cited"])
            raw = dict(answer=rec["answer"],cite=cite)
            require(rec==mark(it,arm,raw),"Incorrect record")
            deterministic = mark(it,arm,answer(query))
            control.append(deterministic)
            details.append(dict(arm=arm,qid=it.qid,family=it.family,
                                gold=it.answer,choice=rec["answer"],source_ids="|".join(rec["retrieved"]),
                                cited="|".join(rec["cited"]),complete=int(rec["complete"]),
                                answer_ok=int(rec["correct"]),joint=int(rec["grounded"]),
                                symbolic_joint=int(deterministic["grounded"])))
        for family in ["all","multi_hop",*dict.fromkeys(x.family for x in items)]:
            def selected(rec):
                return (family=="all" or rec["family"]==family or
                        family=="multi_hop" and rec["family"]!="direct")
            metrics = summarize([r for r in records if selected(r)])
            symbolic = summarize([r for r in control if selected(r)])["grounded"]
            groups.append(dict(arm=arm,family=family,**metrics,symbolic_joint=symbolic))
            if family=="all":
                use = report["usage"]
                top.append("| "+labels[arm]+" | "+" | ".join(str(metrics[k]) for k in (
                    "complete","correct","exact_citations","grounded","appropriate_abstention","unsupported"))+
                    f" | {symbolic} | {use['prompt_tokens']} + {use['completion_tokens']} |")
    top += ["","### Đúng đồng thời theo nhóm","",
            "| Nhóm | Số câu | Lookup + BM25 | Mở rộng một bước | GraphRAG |","|---|---:|---:|---:|---:|"]
    for family in dict.fromkeys(row["family"] for row in groups):
        a,b,c = [r for r in groups if r["family"]==family]
        top.append(f"| {family} | {a['n']} | {a['grounded']} | {b['grounded']} | {c['grounded']} |")
    top += ["","Bộ câu hỏi dựa trên ảnh chụp đồ thị chính sách công khai. Câu hỏi đã có kế hoạch duyệt cạnh có kiểu. "
            "Thử nghiệm đo khả năng lấy đủ tài liệu và suy luận trên dữ liệu có cấu trúc. "
            "Các câu dùng chung điều khoản và khuôn truy vấn, nên số lượt không phải số mẫu độc lập. "
            "Không so điểm trực tiếp với bộ 20 mẫu v6.1. Các câu này không chứa sự kiện BPIC2017.",""]
    reverse = {v:k for k,v in TERMS.items()}
    questions = []
    for it in items:
        q = it.query
        options = [reverse.get(x,x) for x in q.choices]
        questions.append(dict(id=it.qid,group=it.family,question=q.text(),
                              path=prompt_row(q,"lookup")["walk"],A=options[0],B=options[1],C=options[2],
                              gold=reverse.get(it.answer,it.answer),required_rows="|".join(sorted(it.support))))
    return top,groups,details,questions


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("root",type=Path)
    parser.add_argument("dest",type=Path)
    args = parser.parse_args()
    lines = ["# So sánh v6.2 và v6.1 trên BPIC2017","",
             "[Phương pháp](../../../V6.2.md) · [Bảng so sánh](comparison.csv) · [Bộ câu hỏi](questions.csv) · [Điểm QA](qa_metrics.csv) · [Chi tiết](qa_predictions.csv)","",
             "Dấu phẩy phân nhóm hàng nghìn. Khoảng 95% dùng 2.000 mẫu bootstrap theo hồ sơ, giữ nguyên quyền mô phỏng. "
             "Hai kịch bản v6.2 có giả định khác nhau và được chấm riêng.",""]
    tables,files = [],{}
    for split in ("external","dev"):
        data = load(args.root/split/"compare.json")
        section,rows = comparison(data,split)
        lines.extend(section)
        files[split+".json"] = data
        tables.extend(rows)
    if (args.root/"scope.json").exists():
        scope = load(args.root/"scope.json")
        check_sources({"code":{"scope.py":scope["code"]}})
        for split in ("external","dev"):
            require(scope[split]["selection"]==files[split+".json"]["cohort"]["selection"],
                    "Different projection")
        files["scope.json"] = scope
    qa = load(args.root/"qa"/"summary.json")
    part,groups,details,questions = qa_section(qa)
    files["qa.json"] = qa
    lines.extend(part)
    outputs = {"comparison.csv":tables,"questions.csv":questions,"qa_metrics.csv":groups,
               "qa_predictions.csv":details}
    dest = args.dest
    dest.mkdir(parents=True,exist_ok=True)
    require(not any((dest/name).exists() for name in (*outputs,*files,"REPORT.md")),"Use fresh output")
    for name,values in outputs.items():
        save(dest/name,values)
    for name,values in files.items():
        write(dest/name,values)
    with (dest/"REPORT.md").open("x",encoding="utf8",newline="\n") as f:
        f.write("\n".join(lines))


if __name__=="__main__":
    main()
