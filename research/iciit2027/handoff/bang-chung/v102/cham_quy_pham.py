"""C1, meaning: norms found by sentence patterns in two acts against blind labels of one model.

    python -B -X utf8 <this file>     offline, writes cham_quy_pham.json beside it

Each output was frozen before its labels were made. The labels are one pass of one model, not of a lawyer.
Sample 4 holds every order and period norm of its act, so its shares do not describe the whole act. Sample 5
is random. What sample 4 showed was then changed, and sample 5 was drawn from another act.
"""

import json
import re
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[4]))

from lawkg import bench

FIELDS = ("bearer", "modality", "kind")


def score(output: str, blind: str) -> dict:
    frozen = json.loads((HERE / output).read_text(encoding="utf-8"))
    labels = json.loads((HERE / "nhan" / blind).read_text(encoding="utf-8"))["labels"]
    said, got = (
        {x["id"]: x for x in labels},
        {r["id"]: r["may"] for r in frozen["đầu ra"]},
    )
    if said.keys() != got.keys():
        raise SystemExit("Nhãn và đầu ra không cùng danh sách câu.")
    sure = [n for n in got if not said[n]["unsure"]]
    out = {
        "số quy phạm": len(got),
        "nhãn chắc": len(sure),
        "nguồn nhãn": "một mô hình, một lượt, gán mù",
    }
    for f in FIELDS:
        out[f] = {
            "đúng, mọi câu": f"{sum(got[n][f] == said[n][f] for n in got)}/{len(got)}",
            "đúng, nhãn chắc": f"{sum(got[n][f] == said[n][f] for n in sure)}/{len(sure)}",
            "lệch, nhãn → máy": dict(
                Counter(
                    f"{said[n][f]} → {got[n][f]}"
                    for n in got
                    if got[n][f] != said[n][f]
                ).most_common()
            ),
        }
    for kind in ("order", "window"):
        a, b = (
            {n for n in got if said[n]["kind"] == kind},
            {n for n in got if got[n]["kind"] == kind},
        )
        out[f"tìm ra loại {kind}"] = bench.ratio(len(a & b), len(b), len(a))
    due = [n for n in got if said[n]["days"]]
    digits = {
        n: (re.findall(r"\d+", said[n]["days"]), re.findall(r"\d+", got[n]["limit"]))
        for n in due
    }
    out["thời hạn đúng số ngày"] = (
        f"{sum(a == b for a, b in digits.values())}/{len(due)}"
    )
    limited = [n for n in got if said[n]["conditions"]]
    kept = [n for n in limited if got[n]["condition"]]
    named = [
        n
        for n in limited
        if got[n]["condition"] or any("giới hạn" in d for d in got[n]["doubts"])
    ]
    out["điều kiện"] = {
        "câu có điều kiện": len(limited),
        "máy ghi thành điều kiện": len(kept),
        "máy ghi hoặc nêu cho người duyệt": len(named),
        "bỏ qua im lặng": [n for n in limited if n not in named],
    }
    wrong = [n for n in got if any(got[n][f] != said[n][f] for f in FIELDS)]
    silent = [n for n in wrong if not got[n]["doubts"] and not got[n]["problems"]]
    out["sai ít nhất một trường"] = f"{len(wrong)}/{len(got)}"
    out["sai mà không có cảnh báo nào"] = silent
    out["bản nháp có điểm cần người duyệt"] = (
        f"{sum(bool(m['doubts'] or m['problems']) for m in got.values())}/{len(got)}"
    )
    return out


SAMPLES = {
    "mẫu 4, 2011/83/EU, trước khi sửa": (
        "lan_bon_quy_pham.json",
        "quy_pham_nhan_mo_hinh.json",
    ),
    "mẫu 5, (EU) 2023/2225, sau khi sửa": (
        "lan_nam_quy_pham.json",
        "quy_pham_2_nhan_mo_hinh.json",
    ),
}


def main() -> None:
    out = {name: score(*files) for name, files in SAMPLES.items()}
    text = json.dumps(out, ensure_ascii=False, indent=1)
    (HERE / "cham_quy_pham.json").write_text(
        text + "\n", encoding="utf-8", newline="\n"
    )
    print(text)


if __name__ == "__main__":
    main()
