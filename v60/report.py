"""Produce portable aggregate-only tables. No event or grant identifiers."""
import argparse
import csv
import json
from pathlib import Path
from . import RULES


def read(file):
    return json.loads(file.read_bytes())


def pct(n,d):
    return f"{100*n/d:.2f}%" if d else "–"


def report(home, target):
    target.mkdir(parents=True,exist_ok=True)
    rows = []
    tables = []
    for split in ("external","dev"):
        root = home / split
        b = read(root / "baseline.json")
        a = read(root / "compare.json")
        llm = read(root / "language_strict/summary.json")
        c = a["cohort"]
        if not (c==b["cohort"] and a["decision_digest"]==b["decision_digest"]
                and a["technical_counts"]==b["technical_counts"]
                and llm["selection"]==c["selection"] and a["decision_differences"]==0):
            raise ValueError("Mismatched comparison")
        m = a["metrics"]
        def metric(name, codes=RULES):
            return sum(m.get(f"{code}/{name}",0) for code in codes)
        def interval(code):
            p = a["paired"][code]
            if p is None:
                return "–"
            lo,hi = p["ci95_pp"]
            return f"{p['delta_pp']:+.3f} [{lo:.3f}, {hi:.3f}]"
        n = c["cases"]
        active = metric("yes")
        first = metric("single_visible")
        alt = metric("v60_exact")
        tables += [
            "## " + ("Tập so sánh chính" if split=="external" else "Tập dev v5.5"),
            "",
            f"{n:,} hồ sơ, {c['events']:,} sự kiện. Hai lượt chạy riêng biệt khớp {22*n:,}/{22*n:,} "
            "kết luận kỹ thuật trên 22 quy tắc. V6.0 giữ nguyên bộ kiểm ký hiệu v5.5.",
            "",
            f"Với cùng quyền P2, có {active:,} lượt SATISFIED trên năm quy tắc. "
            f"Giữ trích dẫn của v5.5 khi toàn bộ đường dẫn được phép cho {first:,} lượt ({pct(first,active)}). "
            f"V6.0 trích được {alt:,} lượt ({pct(alt,active)}), thêm {metric('gained'):,}, mất {metric('lost'):,}.",
            "",
            "| Quy tắc | Đạt | Lọc trích dẫn v5.5 | v6.0 | Thêm | Mất | Chênh lệch điểm % [KTC 95%] |",
            "|---|---:|---:|---:|---:|---:|---:|",
        ]
        for name in (*RULES,"all"):
            codes = RULES if name=="all" else (name,)
            fields = ("yes","single_visible","v60_exact","gained","lost","replay_changed",
                      "replay_false_yes","replay_lost_yes","replay_match_yes","replay_wrong_support")
            d = {field:metric(field,codes) for field in fields}
            if d["single_visible"]+d["gained"]-d["lost"]!=d["v60_exact"]:
                raise ValueError("Unbalanced support counts")
            rows.append(dict(split=split,rule=name,**d,interval_pp=interval(name)))
            values = " | ".join(f"{d[f]:,}" for f in fields[:5])
            tables.append(f"| {name} | {values} | {interval(name)} |")
        changed = metric("replay_changed")
        matched = metric("replay_match_yes")
        incomplete = metric("replay_wrong_support")
        tables += ["",
            "**Đối chứng chạy lại sau lọc.** Đây là cách tích hợp giả định, không phải hành vi mặc định của v5.5. "
            f"{changed:,}/{n*5:,} nhãn thay đổi ({pct(changed,n*5)}). Trong đó có "
            f"{metric('replay_false_yes'):,} lượt chuyển sang đạt dù bản đầy đủ không đạt trạng thái này. "
            f"Trong {matched:,} lượt cùng báo đạt, {incomplete:,} lượt ({pct(incomplete,matched)}) "
            "không giữ đủ đường bằng chứng cho phạm vi ban đầu theo bộ kiểm. Thiếu bao phủ không đồng nghĩa với sai sự kiện.",
            "",
            "| Quy tắc | Đổi nhãn | Mới báo đạt | Mất nhãn đạt | Cùng báo đạt | Không đủ căn cứ cho phạm vi gốc |",
            "|---|---:|---:|---:|---:|---:|"]
        for d in rows[-6:]:
            tables.append("| "+d["rule"]+" | "+" | ".join(f"{d[f]:,}" for f in fields[5:])+" |")
        tables += ["",
            f"**R15 với quyền P1.** Trong {metric('yes',['R15']):,} lượt đạt, "
            f"{m.get('R15/P1/SATISFIED/exact',0):,} lượt chỉ đích danh được một đường, "
            f"{m.get('R15/P1/SATISFIED/either',0):,} lượt nêu ít nhất một trong hai, "
            f"{m.get('R15/P1/SATISFIED/exists',0):,} lượt chỉ xác nhận có căn cứ, "
            f"{m.get('R15/P1/SATISFIED/status',0):,} lượt chỉ nêu trạng thái. "
            f"Đã từ chối đúng {m['denied']:,} yêu cầu R15 ngoài quyền được tạo có chủ đích.",
            "",
            f"**Cerebras {llm['model']}.** Mỗi nhánh nhận một lô gồm các mẫu khác nhau, gộp theo quy tắc, nhãn và mức dẫn chứng. "
            "Chấm đầu ra trước khi dùng mẫu dự phòng.",
            "",
            "| Thông tin cấp cho mô hình | Đạt mọi kiểm tra | Đúng điều khoản | Đúng nhãn | Đúng mức dẫn chứng | Đúng nguồn cần tra |",
            "|---|---:|---:|---:|---:|---:|"]
        for arm,label in (("indicator","Mô tả chỉ báo"),("lookup","Chỉ báo + tra mã điều khoản"),("graph","Ngữ cảnh đồ thị")):
            if arm in llm["arms"]:
                x = llm["arms"][arm]["totals"]
                tables.append("| "+label+" | "+" | ".join(f"{x[f]}/{x['signatures']}" for f in (
                    "accepted","clause","state","mode","source"))+" |")
        tables += ["",f"Chạy v5.5 mất {b['elapsed_seconds']:.1f} giây. Thí nghiệm v6.0 mất "
                   f"{a['elapsed_seconds']:.1f} giây, gồm cả chạy lại trên bản lọc và chấm nhiều phạm vi. "
                   "Thời gian này không so sánh trực tiếp độ trễ suy luận và không bao gồm Cerebras.",""]
        exported = {"baseline":b,"comparison":a,"language":llm}
        if split=="external":
            sensitivity = read(root/"sensitivity.json")
            if sensitivity["cohort"]!=c:
                raise ValueError("Wrong sensitivity cohort")
            exported["sensitivity"] = sensitivity
            t = sensitivity["counts"]
            tables += ["### Phân tích độ nhạy bổ sung cho R15", "",
                f"Trên bản đầy đủ có {t['multi']:,}/{t['cases']:,} hồ sơ đạt có nhiều căn cứ cho ít nhất một lần kích hoạt. "
                "Thay đổi xác suất hiển thị mỗi nhánh offer và lặp 10 seed cho mỗi mức. "
                "Seed 1 ở mức 50% khớp chính xác phép so sánh chính. Đây là phân tích sau khi xem kết quả.", "",
                "| Xác suất cho xem | Lọc v5.5 trung bình | v6.0 trung bình | Thêm trung bình | Khoảng tăng theo seed |",
                "|---|---:|---:|---:|---:|"]
            for rate in (25,50,75):
                v=[t[f"{rate}/{i}/single"] for i in range(1,11)]
                w=[t[f"{rate}/{i}/search"] for i in range(1,11)]
                diff=[y-x for x,y in zip(v,w,strict=True)]
                tables.append(f"| {rate}% | {sum(v)/10:.1f} | {sum(w)/10:.1f} | {sum(diff)/10:.1f} | {min(diff)}–{max(diff)} |")
            tables.append("")
        if split=="dev":
            pilot = root/"language/summary.json"
            if pilot.exists():
                exported["initial_pilot"] = read(pilot)
        (target/(split+".json")).write_text(json.dumps(exported,indent=2,ensure_ascii=False)+"\n",encoding="utf8")
    with (target/"comparison.csv").open("w",encoding="utf-8-sig",newline="") as f:
        writer = csv.DictWriter(f,fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    title = ["# BPIC2017 thật · So sánh v6.0 và v5.5",
             "", "Ngày 20/12/2026 · [Phương pháp](../../../V6.0.md) · [Bảng CSV](comparison.csv) · "
             "[Số liệu tập chính](external.json) · [Số liệu dev](dev.json)", ""]
    end = ["## Cách đọc và giới hạn","",
           "- Sự kiện là thật. Quyền phân công là mô phỏng. Đây là đánh giá hồi cứu. Đã loại riêng 512 hồ sơ dành cho lần mở chính thức và 352 hồ sơ đã dùng cho dữ liệu công khai hoặc nghiên cứu trước khỏi tập chính.",
           "- Độ phủ tính trên các cặp hồ sơ và quy tắc có kết luận SATISFIED. Cùng bộ kiểm, cùng hồ sơ, cùng quyền. Khoảng tin cậy bootstrap 2.000 lượt theo hồ sơ, có điều kiện trên một phương án phân quyền. Đối chứng lọc trích dẫn là lớp bổ sung cho đầu ra nội bộ của v5.5.",
           "- P1 được cấp xác nhận tồn tại trong một phạm vi cố định. P2 được xem tính hợp lệ của từng bằng chứng thuộc phạm vi. Không so hai mức như hai thuật toán có cùng thông tin.",
           "- Thử nghiệm ngôn ngữ dùng các mẫu đã gộp. Mô hình chọn thành phần câu trong danh mục tiếng Việt. Bộ kiểm từ chối đầu ra sai rồi dùng mẫu cục bộ. Mỗi lượt sinh có nhiều mẫu tương quan. Đây không phải hàng chục nghìn lần gọi LLM độc lập.",
           "- Mã điều khoản đã có trong cả tra bảng và ngữ cảnh đồ thị. Điểm cao so với chỉ báo đơn thuần không tách được lợi ích riêng của đồ thị. Chưa đo độ dễ hiểu, bảo mật toàn hệ thống, tính đúng pháp lý hay chất lượng với người chấm độc lập.",
           "- Lần chạy ban đầu dùng JSON thông thường. Sau đó thay cả cấu trúc lô và schema trên dev. Kết quả chính dùng cấu hình nghiêm ngặt. Không coi thay đổi trên dev là ước lượng độc lập."]
    if pilot.exists():
        pilot_data=read(pilot)["arms"]
        end.append("- Lần đầu trên dev đạt " + ", ".join(
            f"{name} {x['totals']['accepted']}/{x['totals']['signatures']}" for name,x in pilot_data.items())+".")
    (target/"REPORT.md").write_text("\n".join(title+tables+end)+"\n",encoding="utf8")


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("home",type=Path)
    p.add_argument("target",type=Path)
    a=p.parse_args()
    report(a.home,a.target)
