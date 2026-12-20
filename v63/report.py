"""Build auditable aggregate reports. The saved predictions can be rescored offline."""
import argparse
from collections import Counter
import csv
from dataclasses import asdict
from pathlib import Path

from v5.graph import ROOT
from v60.run import write
from .audit import labels
from .engine import questions,OUT
from .scores import load,score,require

DEST = ROOT/"research/iciit2027/v63"
SOURCES = ("runs","plans","reader","external","dev","replay_external","replay_dev")
TITLES = {"lookup_llm":"Lookup + LLM","graph_llm":"GraphRAG + LLM",
          "lookup_symbolic":"Lookup + ký hiệu","graph_symbolic":"GraphRAG + ký hiệu",
          "oracle":"Cho sẵn biểu thức chuẩn"}
SPLITS = {"pilot":"Lần đầu, 48 câu","revised":"Sau điều chỉnh, cùng 48 câu",
          "blind":"Kiểm tra sau khi khóa bộ phân tích, 24 câu mới"}


def raw(folder):
    files = {"runs":load(folder/"live/runs.json"),"plans":load(folder/"planner/plans.json"),
             "reader":load(folder/"matched/reader.json")}
    for part in ("dev","external"):
        files[part] = load(folder/part/"case.json")
        files["replay_"+part] = load(folder/"replay"/part/"compare.json")
    return files


def archived(folder):
    return {k:load(folder/(k+".json")) for k in SOURCES}


def save(path,records):
    with path.open("x",encoding="utf-8-sig",newline="") as out:
        w = csv.DictWriter(out,fieldnames=list(records[0]))
        w.writeheader()
        w.writerows(records)


def table(t):
    lines = ["| Phương pháp | Đủ dòng | Đúng đáp án | Đúng tập nguồn | Đúng cả hai | Từ chối đúng | Tổng đúng |",
             "|---|---:|---:|---:|---:|---:|---:|"]
    for r in t:
        n = r["answerable"]
        lines.append("| "+TITLES[r["arm"]]+" | "+" | ".join(
            f"{r[k]}/{n}" for k in ("complete","correct","citations","joint"))+
            f" | {r['abstain_ok']}/{r['negative']} | {r['combined']}/{r['n']} |")
    return lines


def render(files):
    old,rows,summary,cases = score(files)
    def n(data,field):
        return sum(r[field] for r in data)
    lines = ["# v6.3 · GraphRAG và suy luận ký hiệu","",
             "[Phương pháp](../../../V6.3.md) · [48 câu cũ](legacy.csv) · [72 câu tiếng Việt](questions.csv) · [Điểm](metrics.csv) · [Chi tiết](answers.csv) · [BPIC2017](bpic.csv)","",
             "## Cùng 48 câu và biểu thức duyệt của v6.2","",
             "| Nhóm | Số câu | v6.2 lưu | Chạy lại v6.2 | v6.3 |",
             "|---|---:|---:|---:|---:|"]
    for name in ["all","multi_hop",*dict.fromkeys(r["family"] for r in old)]:
        selected = [r for r in old if name in ("all",r["family"])
                    or (name=="multi_hop" and r["family"]!="direct")]
        lines.append(f"| {name} | {len(selected)} | {n(selected,'archived')} | "
                     f"{n(selected,'raw')} | {n(selected,'hybrid')} |")
    edits = Counter(r["action"] for r in old)
    lines += ["",f"Trong lần chạy mới, bộ thực thi xác nhận {edits['confirmed']} câu và thay {edits['repaired']} câu. "
              "Điểm yêu cầu đúng cả lựa chọn và toàn bộ nguồn. Bộ đọc ký hiệu của v6.2 vốn đạt 48/48 khi đã có biểu thức. "
              "V6.3 đưa bộ đọc này vào quy trình quyết định. Kết quả ở đây chưa kiểm tra khả năng hiểu tiếng Việt.","",
              "## Câu hỏi tiếng Việt không kèm biểu thức hay phương án lựa chọn","",
              "Bốn cột đầu chỉ tính câu trả lời được. Cột từ chối dùng câu ngoài phạm vi. "
              "Tổng đúng gồm câu đúng cả đáp án và nguồn cộng từ chối đúng. Một phần tử sai làm hỏng cả tập. "
              "Dòng cuối mỗi bảng là giới hạn thực nghiệm khi đưa đáp án phân tích cú pháp vào hệ thống, không tính vào điểm v6.3.",""]
    for split,title in SPLITS.items():
        group = [r for r in summary if r["split"]==split]
        final = next(r for r in group if r["arm"]=="graph_symbolic")
        tested = [r for r in rows if r["split"]==split and r["arm"]=="graph_symbolic"]
        failures = [r["id"] for r in tested if not r["joint"]]
        actions = Counter(r["action"] for r in tested)
        raw = {r["id"]:r["joint"] for r in rows if r["split"]==split and r["arm"]=="graph_llm"}
        won = sum(bool(r["joint"] and not raw[r["id"]]) for r in tested)
        lost = sum(bool(not r["joint"] and raw[r["id"]]) for r in tested)
        lines += [f"### {title}","",*table(group),"",
                  f"Đúng biểu thức hoặc nhận diện ngoài phạm vi {final['plan']}/{final['n']}. "
                  f"Đúng đồng thời biểu thức, đáp án và nguồn hoặc từ chối đúng {final['faithful']}/{final['n']}. "
                  f"Xác nhận {actions['confirmed']}, thay {actions['repaired']}, từ chối {actions['abstain']}. "
                  f"So với LLM trên cùng các dòng, có {won} câu chuyển từ sai sang đúng và {lost} câu chuyển từ đúng sang sai.","",
                  f"Đã từ chối cả {final['drop_checks']} lượt bỏ một dòng được trích khỏi tập tài liệu khi thực thi lại biểu thức dự đoán. "
                  "Kiểm tra này xác nhận sự phụ thuộc vào nguồn, chưa xác nhận cách hiểu câu hỏi.","",
                  ("Các câu còn sai gồm "+", ".join(failures)+"." if failures else "Không có câu sai."),""]
    lines += ["48 câu đầu được dùng để phát triển bộ phân tích sau khi xem lỗi. Chỉ 24 câu cuối được viết sau khi khóa bộ phân tích. "
              "T19 cần năm dòng, vượt ngân sách bốn dòng nên từ chối an toàn vẫn tính là chưa giải được. "
              "Cả hai bộ cùng dựa trên ảnh chụp chính sách, do cùng người triển khai biên soạn và chưa qua đánh giá của chuyên gia bên ngoài.","",
              "## BPIC2017 thật, quyền mô phỏng","",
              "| Tập | Hồ sơ | Sự kiện | Quyết định khớp | Đúng ý định | Khớp phản hồi | Khớp lượt có nguồn |",
              "|---|---:|---:|---:|---:|---:|---:|"]
    for split in ("external","dev"):
        g = [r for r in cases if r["split"]==split]
        cohort = files[split]["cohort"]
        lines.append(f"| {split} | {cohort['cases']:,} | {cohort['events']:,} | {cohort['cases']*22:,} | "
                     f"{n(g,'parsed')}/{len(g)} | {n(g,'match'):,}/{n(g,'n'):,} | "
                     f"{n(g,'refs_match'):,}/{n(g,'refs'):,} |")
    lines += ["","Mỗi ý định được phân loại một lần rồi thực thi cục bộ theo từng hồ sơ. "
              "Đối chứng là đầu ra kỹ thuật và dẫn chứng được phép của hệ thống cũ. Đây là phép kiểm nhất quán nội bộ. "
              "Mọi chỉ số và dấu quyết định của bản chạy lại v6.2 đều khớp kết quả lưu, trừ thời gian chạy không so sánh. "
              "Quyền gốc vẫn cho phép 46.485/70.162 lượt chứng minh trực tiếp (66,25%). Không tính thêm xác nhận có chữ ký hay cấp quyền dự phòng.","",
              "## Chi phí suy luận quan sát được","",
              "| Giai đoạn | Lô | Token đầu vào | Token đầu ra |","|---|---:|---:|---:|"]
    for name in ("runs","plans","reader"):
        calls = files[name]["calls"]
        lines.append(f"| {name} | {len(calls)} | {n(calls,'prompt_tokens'):,} | {n(calls,'completion_tokens'):,} |")
    lines += ["","runs gồm phân loại câu hồ sơ, phân tích lần đầu và các đối chứng. plans là phân tích lần hai. "
              "reader chấm LLM trên cùng tài liệu với bộ thực thi mới. Đối chứng lookup trên 48 câu phát triển dùng lại đáp án đầu vì truy xuất phẳng không phụ thuộc biểu thức. "
              "Lô lookup phát triển và lô đọc mới khác thứ tự câu. Trên 24 câu kiểm tra cuối, các lô dùng chung mã và thứ tự.",""]
    bank_rows = []
    for name,annotation in (("vi","gold.txt"),("blind","blind_gold.txt")):
        gold = labels(annotation)
        for qid,text in questions(name+".txt").items():
            v = gold[qid]
            bank_rows.append(dict(id=qid,bank=name,question=text,answer=v.evidence.answer,
                                  rows="|".join(v.evidence.sources),**asdict(v.plan)))
    return "\n".join(lines),{"legacy.csv":old,"answers.csv":rows,"metrics.csv":summary,
                             "bpic.csv":cases,"questions.csv":bank_rows}


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--out",type=Path,default=OUT)
    p.add_argument("--dest",type=Path,default=DEST)
    p.add_argument("--verify",action="store_true")
    args = p.parse_args()
    data = archived(args.dest) if args.verify else raw(args.out)
    report,tables = render(data)
    if args.verify:
        import io
        require(report==(args.dest/"REPORT.md").read_text(encoding="utf8"),"Markdown drift")
        for name,values in tables.items():
            buf = io.StringIO(newline="")
            writer = csv.DictWriter(buf,fieldnames=list(values[0]))
            writer.writeheader()
            writer.writerows(values)
            require(buf.getvalue().replace("\r\n","\n")==
                    (args.dest/name).read_text(encoding="utf-8-sig"),"CSV drift "+name)
        print("Verified v6.3 report and five tables")
        return
    args.dest.mkdir(exist_ok=True,parents=True)
    require(not any((args.dest/file).exists() for file in
                    (*tables,"REPORT.md",*(name+".json" for name in SOURCES))),"Use fresh destination")
    for name,values in tables.items():
        save(args.dest/name,values)
    for name,value in data.items():
        write(args.dest/(name+".json"),value)
    with (args.dest/"REPORT.md").open("x",encoding="utf8",newline="\n") as f:
        f.write(report)


if __name__=="__main__":
    main()
