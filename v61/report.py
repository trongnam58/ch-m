"""Rebuild portable, aggregate-only evidence tables. No event rows or model prose."""
import argparse
import csv
import json
from pathlib import Path

from v5.graph import sha
from v60 import RULES
from v60.data import require
from v60.language import signatures
from v60.run import write
from .run import BASE


def read(path):
    return json.loads(path.read_bytes())


def collect(root,split):
    folder = root/split
    old = read(BASE/(split+".json"))
    comparison = read(folder/"compare.json")
    cohort = comparison["cohort"]
    require(cohort==old["comparison"]["cohort"] and comparison["decision_digest"]==
            old["comparison"]["decision_digest"],"Wrong cohort or decisions")
    bundle = {"comparison":comparison,"baseline_language":old["language"]}
    require(signatures(comparison)==signatures(old["comparison"]),"Different 20/17 queries")
    hashes = dict(comparison["code"])
    for name,path,file in (("routing","routing.json","routing.py"),
                           ("pilot","language/summary.json","language.py"),
                           ("slots","slots/summary.json","slots.py")):
        if not (folder/path).exists():
            continue
        result = read(folder/path)
        require(result["selection"]==cohort["selection"],"Split mismatch")
        hashes[file] = result["code"]
        if name=="routing":
            require(result["decision_digest"]==comparison["decision_digest"],"Routing drift")
        else:
            keys = {"/".join(sig) for sig in signatures(comparison)}
            for arm in result["arms"].values():
                require(set(arm["entries"])==keys,"Incomplete language test")
                for e in arm["entries"].values():
                    require(set(e["checks"])=={"clause","format","mode","source","state"}
                            and e["accepted"]==all(e["checks"].values()),"Language drift")
                require(sum(e["accepted"] for e in arm["entries"].values())==
                        arm["totals"]["accepted"],"Incorrect pass count")
        bundle[name]=result
    for file,digest in hashes.items():
        require(sha(Path(__file__).with_name(file).read_bytes().replace(b"\r\n",b"\n"))==digest,
                "Run code changed: "+file)
    return bundle


def pct(n,total):
    return f"{100*n/total:.2f}%"


def delta(interval):
    lo,hi = interval["ci95_pp"]
    return f"{interval['delta_pp']:+.2f} [{lo:.2f}, {hi:.2f}]"


def row(m,mask,code):
    codes = RULES if code=="all" else [code]
    def n(field):
        return sum(m.get(f"{mask}/{c}/{field}",0) for c in codes)
    exact,partial,diagnostic = map(n,("exact","partial","diagnostic"))
    require(partial+diagnostic==n("added"),"Inconsistent scopes")
    return dict(active=n("active"),satisfied=n("yes"),exact_v60=exact,exact_v61=exact,
                diagnostic=diagnostic,partial=partial,with_refs_v61=exact+partial+diagnostic)


def section(data,split,rows):
    r = data["comparison"]
    m = r["metrics"]
    c = r["cohort"]
    title = "Tập chính" if split=="external" else "Tập phát triển"
    lines = [f"## {title} · {c['cases']:,} hồ sơ và {c['events']:,} sự kiện","",
             f"Đã khớp {sum(r['technical_counts'].values()):,} quyết định trên 22 quy tắc với bản lưu v6.0. "
             "Đã đối chiếu phân bố đầu ra P0, P1, P2 và từng đầu ra trước khi thêm trích dẫn.","",
             "### Cùng kiểm toán viên P2, cùng quyền xem","",
             "| Quy tắc | Kích hoạt | Đạt | Đầy đủ v6.0 | Đầy đủ v6.1 | Mốc đối soát mới | Một phần mới | Có dẫn chứng v6.1 | Tăng điểm % [KTC 95%] |",
             "|---|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for mask in (50,25,75):
        for code in (*RULES,"all"):
            v = row(m,mask,code)
            rows.append(dict(split=split,visible_pct=mask,rule=code,**v))
            if mask==50:
                lines.append("| "+code+" | "+" | ".join(f"{x:,}" for x in v.values())+
                             " | "+delta(r["paired"][code])+" |")
    v = row(m,50,"all")
    a,b,n = v["exact_v60"],v["with_refs_v61"],v["active"]
    overlap = sum(m.get(k+"/queue_overlap",0) for k in RULES)
    lines += ["",f"- **Bằng chứng đầy đủ** vẫn là {a:,}/{v['satisfied']:,} ({pct(a,v['satisfied'])}) trên các lượt SATISFIED.",
              f"- **Có ít nhất một trích dẫn** tăng từ {a:,}/{n:,} ({pct(a,n)}) lên {b:,}/{n:,} ({pct(b,n)}). Cột cuối dùng mẫu số kích hoạt, bao gồm UNKNOWN và CONFLICT.",
              f"- Có {overlap:,}/{v['diagnostic']:,} lượt chẩn đoán dẫn ít nhất một sự kiện trùng với tác vụ đối soát nội bộ của v5.5. Đây là phép kiểm nhất quán nội bộ.",
              f"- Từ chối {m['denials']:,} yêu cầu sai quyền có chủ đích. Bộ kiểm từ chối {m['truncated_rejected']:,} lần bỏ một trích dẫn. Đây là kiểm thử cấu trúc và phân quyền đã mô phỏng.",
              "", "#### Độ nhạy theo quyền xem", "",
              "| Xác suất hiện mỗi nhánh | Đầy đủ | Mốc đối soát | Một phần | Tổng có trích dẫn |",
              "|---|---:|---:|---:|---:|"]
    for mask in (25,50,75):
        x = row(m,mask,"all")
        lines.append(f"| {mask}% | {x['exact_v61']:,} | {x['diagnostic']:,} | {x['partial']:,} | {x['with_refs_v61']:,} |")
    if "routing" in data:
        plan = data["routing"]
        lines += ["","### Kịch bản riêng với hai kiểm toán viên P2 đã có quyền","",
                  f"Cả ba chính sách giao {plan['assignments_B']:,} hồ sơ cho B, còn lại cho A. Mỗi hồ sơ chỉ giao một người. "
                  "Chấm số lượt có bằng chứng đầy đủ trên cùng số lượt SATISFIED.","",
                  "| Quy tắc | Đạt | Lịch cố định | Ưu tiên số sự kiện xem được | Ưu tiên bằng chứng | So với cố định, điểm % | So với số sự kiện, điểm % |",
                  "|---|---:|---:|---:|---:|---:|---:|"]
        for code in (*RULES,"all"):
            x = plan["results"][code]
            lines.append(f"| {code} | {x['yes']:,} | {x['fixed']:,} | {x['volume']:,} | {x['proof']:,} | "
                         f"{delta(x['fixed_interval'])} | {delta(x['volume_interval'])} |")
        x=plan["results"]["all"]
        lines += ["",f"Tỷ lệ đầy đủ lần lượt là {pct(x['fixed'],x['yes'])}, {pct(x['volume'],x['yes'])} và {pct(x['proof'],x['yes'])}. "
                  f"Đổi người so với lịch cố định ở {plan['switches_from_fixed']:,} hồ sơ. "
                  f"Giới hạn khi bỏ ràng buộc khối lượng là {plan['max_if_unconstrained']:,} lượt. "
                  "Khoảng tin cậy lấy mẫu lại các hồ sơ sau khi cố định phân công, chưa phản ánh biến động khi tối ưu lại lịch."]
    lines += ["","### Cerebras · gpt-oss-120b","",
              "Các số đếm là số mẫu đạt trước khi áp dụng văn bản dự phòng. Mỗi dòng là một lô. Mỗi tập dùng lại cùng các mẫu công khai.",
              "","| Thử nghiệm | Ngữ cảnh | Đạt | Nguồn | Điều khoản | Nhãn | Mức | Định dạng | Token vào + ra |",
              "|---|---|---:|---:|---:|---:|---:|---:|---:|"]
    for part,label in (("baseline_language","v6.0 lưu"),("pilot","Lô mảng"),("slots","Theo mã câu hỏi")):
        if part not in data:
            continue
        for name,arm in sorted(data[part]["arms"].items()):
            t = arm["totals"]
            lines.append(f"| {label} | {name} | {t['accepted']}/{t['signatures']} | {t['source']} | "
                         f"{t['clause']} | {t['state']} | {t['mode']} | {t['format']} | "
                         f"{t['prompt_tokens']} + {t['completion_tokens']} |")
    return lines+[""]


def tables(datasets):
    """Derive secondary CSV tables from the same aggregate records as the report."""
    scheduling, language = [], []
    for split, data in datasets.items():
        for code, info in data.get("routing",{}).get("results",{}).items():
            row_data = dict(split=split,rule=code)
            for key,value in info.items():
                if key.endswith("_interval"):
                    name = "vs_" + key.removesuffix("_interval")
                    row_data[name+"_delta_pp"] = value["delta_pp"]
                    row_data[name+"_lower_pp"],row_data[name+"_upper_pp"] = value["ci95_pp"]
                else:
                    row_data[key]=value
            scheduling.append(row_data)
        for part in ("baseline_language","pilot","slots"):
            for arm,details in data.get(part,{}).get("arms",{}).items():
                language.append(dict(split=split,experiment=part,arm=arm,**details["totals"]))
    return {"routing.csv":scheduling,"language.csv":language}


def csv_file(path, records):
    if records:
        with path.open("x",encoding="utf8",newline="") as f:
            writer = csv.DictWriter(f,fieldnames=list(records[0]))
            writer.writeheader()
            writer.writerows(records)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("root",type=Path)
    p.add_argument("dest",type=Path)
    args = p.parse_args()
    datasets = {s:collect(args.root,s) for s in ("external","dev")}
    rows = []
    lines = ["# BPIC2017 · So sánh v6.1 và v6.0","",
             "[Phương pháp và giới hạn](../../../V6.1.md) · [CSV](comparison.csv) · [Tập chính](external.json) · [Dev](dev.json)","",
             "Số đếm dùng dấu phẩy phân nhóm hàng nghìn. Đơn vị là lượt hồ sơ × quy tắc, trừ khi ghi khác. "
             "Các quyền là mô phỏng trên nhật ký thật. Các khoảng 95% dùng 2.000 mẫu bootstrap theo hồ sơ.",""]
    for split,d in datasets.items():
        lines += section(d,split,rows)
    lines += ["## Cách đọc thử nghiệm ngôn ngữ","",
              "Trong lô mảng, v60_graph và v60_graph_repeat chạy lại prompt cũ. Các nhánh còn lại dùng mã nguồn có nghĩa. "
              "Nếu danh sách không đọc được hoặc sai số phần tử thì cả lô bị từ chối và mọi cột đều bằng 0. "
              "Không thể suy ra mô hình đã chọn sai từng điều khoản trong các lô này.","",
              "Trong lô theo mã câu hỏi, v60_graph dùng ngữ cảnh và mã nguồn số của v6.0 trong khuôn mới. "
              "graph thêm hoạt động và tên thuộc tính từ đồ thị. lookup chỉ tra ánh xạ điều khoản. indicator chỉ có chỉ báo. "
              "reverse đảo thứ tự nguồn và rotate dịch hai vị trí. Các mẫu theo mã vẫn cho chọn đủ năm nguồn và bốn điều khoản. "
              "Không coi các hoán vị hoặc số lần sử dụng lại một mẫu là quan sát độc lập.",""]
    args.dest.mkdir(exist_ok=True,parents=True)
    secondary = tables(datasets)
    for file in ("external.json","dev.json","comparison.csv","REPORT.md",*secondary):
        require(not (args.dest/file).exists(),"Use a new report directory")
    for split,d in datasets.items():
        write(args.dest/(split+".json"),d)
    csv_file(args.dest/"comparison.csv",rows)
    for name,records in secondary.items():
        csv_file(args.dest/name,records)
    with (args.dest/"REPORT.md").open("x",encoding="utf8",newline="\n") as f:
        f.write("\n".join(lines))


if __name__=="__main__":
    main()
