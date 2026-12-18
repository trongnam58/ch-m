"""Publication tables. Performance measurements are sealed but outside bitwise replay."""

import csv
import platform
import time
import tracemalloc
from functools import partial
from statistics import median

import numpy as np
import pandas as pd
import pyarrow

from v5.graph import encode, key

from .controls import github, kg, sql, visible
from .release import PLAN


def write(path, obj):
    with path.open("xb") as stream:
        stream.write((encode(obj) + "\n").encode())


def table(path, rows):
    iterator = iter(rows)
    first = next(iterator)
    with path.open("x", encoding="utf8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(first), lineterminator="\n")
        writer.writeheader()
        writer.writerow(first)
        writer.writerows(iterator)


def telemetry(logs):
    """Same clean cases, paired rotation, latency separate from Python allocation tracing."""
    functions = {
        "github": github(),
        "sql_flat": partial(sql, scoped=False),
        "sql_object": partial(sql, scoped=True),
        "kg_symbolic": partial(kg, neural_enabled=False),
        "kg_neuro_symbolic": partial(kg, neural_enabled=True),
    }
    sample = sorted(logs, key=lambda k: key("profile", k))[
        : PLAN["profile"]["peak_cases"]
    ]
    cases = [visible(logs[k]) for k in sample]
    measurements = {name: [] for name in functions}
    names = list(functions)
    for fn in functions.values():
        fn(cases[0])
    for i, rows in enumerate(cases):
        offset = i % len(names)
        for name in names[offset:] + names[:offset]:
            fn = functions[name]
            t = time.perf_counter_ns()
            result = fn(rows)
            elapsed = time.perf_counter_ns() - t
            del result
            tracemalloc.start()
            try:
                value = fn(rows)
                peak = tracemalloc.get_traced_memory()[1]
                del value
            finally:
                tracemalloc.stop()
            measurements[name].append(
                {"sample_index": i, "elapsed_ns": elapsed, "python_peak_bytes": peak}
            )
    return {
        "python": platform.python_version(),
        "platform": platform.system(),
        "numpy": np.__version__,
        "pandas": pd.__version__,
        "pyarrow": pyarrow.__version__,
        "sample_sha256": key(sample),
        "paired": measurements,
    }


def resources(data):
    for name, rows in data["paired"].items():
        ns = [d["elapsed_ns"] for d in rows]
        peaks = [d["python_peak_bytes"] for d in rows]
        yield {
            "method": name,
            "cases": len(ns),
            "median_ms": median(ns) / 1e6,
            "total_ms": sum(ns) / 1e6,
            "median_python_peak_bytes": median(peaks),
            "max_python_peak_bytes": max(peaks),
        }


def paired_rows(bench):
    for group, entry in bench["pooled_affected"].items():
        for method, arm in entry["methods"].items():
            for metric, interval in arm["intervals"].items():
                delta = arm["primary_minus_method"][metric]
                value = arm["pooled"][metric]
                primary = entry["methods"][PLAN["primary"]]["pooled"][metric]
                lo, hi = interval["percentile_95"] or (None, None)
                dl, dh = delta["percentile_95"] or (None, None)
                yield {
                    "fault_rate": group,
                    "applications": entry["cases"],
                    "method": method,
                    "metric": metric,
                    "estimate": value,
                    "low": lo,
                    "high": hi,
                    "valid_draws": interval["valid"],
                    "primary_minus_method": primary - value
                    if value is not None and primary is not None
                    else None,
                    "paired_low": dl,
                    "paired_high": dh,
                    "paired_valid_draws": delta["valid"],
                }


def retrieval_rows(links):
    for level, entry in links["levels"].items():
        for horizon in PLAN["retrieval"]["horizons"]:
            scores = entry[horizon]
            sizes = scores["all"]
            ci = sizes.get("ambiguous_paired", {})
            for method, d in scores["extra"].items():
                lo, hi = (
                    ci["top1_delta_pp_95"]
                    if method == "ranked" and ci.get("cases", 0) > 1
                    else (None, None)
                )
                yield {
                    "level": level,
                    "horizon": horizon,
                    "method": method,
                    **d,
                    "zero": sizes["zero"],
                    "one": sizes["one"],
                    "multiple": sizes["multiple"],
                    "truth_filtered": sizes["truth_filtered"],
                    "ambiguous_cases": ci.get("cases", 0),
                    "ranked_minus_recent_ambiguous_low_pp": lo,
                    "ranked_minus_recent_ambiguous_high_pp": hi,
                }


def render(dest, bench, links):
    write(dest / "metrics.json", bench)
    write(dest / "links.json", links)
    table(
        dest / "metrics.csv",
        (
            {"scenario": s, "scope": scope, "method": m, **row}
            for s, d in bench["scenarios"].items()
            for scope in ("all", "affected")
            for m, row in d[scope].items()
        ),
    )
    table(
        dest / "by_rule.csv",
        (
            {"rule": k, "method": m, **row}
            for k, arms in bench["by_rule"].items()
            for m, row in arms.items()
        ),
    )
    table(dest / "paired.csv", paired_rows(bench))
    table(dest / "ranking.csv", retrieval_rows(links))
    table(
        dest / "costs.csv",
        (
            {
                "scenario": s,
                "scope": scope,
                **{
                    k: d["kg_cost_" + scope].get(k, 0)
                    for k in (
                        "joint_cost",
                        "independent_cost",
                        "documents",
                        "requests",
                        "conflicts",
                        "suggestions",
                    )
                },
            }
            for s, d in bench["scenarios"].items()
            for scope in ("all", "affected")
        ),
    )
    lines = [
        "# BPIC 2017 · Kết quả kỹ thuật v5.2",
        "",
        f"{bench['cases']} hồ sơ · {bench['events']} sự kiện · {len(bench['scenarios'])} kịch bản · {bench['unique_views']} biến thể phân biệt.",
        "",
        "## Nhật ký sạch",
        "",
        "| Phương pháp | Có kết luận / Chấm được | Độ phủ | Sai / Có kết luận | Sai có điều kiện | Bỏ sót âm thầm |",
        "|---|---:|---:|---:|---:|---:|",
    ]

    def ratio(x):
        return f"{x:.2%}" if x is not None else "—"

    for name, d in bench["scenarios"]["clean"]["all"].items():
        lines.append(
            f"| {name} | {d['decisions']}/{d['determinate']} | {ratio(d['coverage'])} | {d['wrong']}/{d['decisions']} | {ratio(d['inconsistency'])} | {d['silent_misses']} |"
        )
    lines.extend(
        [
            "",
            (
                "Tham chiếu kỹ thuật lấy từ vết sạch. Các con số không xác nhận vi phạm pháp luật. "
                "Bốn quy tắc chỉ xác nhận hoặc chuyển duyệt được loại khỏi mẫu cảnh báo sai và bỏ sót. "
                "Các mức kết luận KG có phạm vi khác nhau. Khi chưa có sổ độc lập, gợi ý neural không thay đổi kết luận."
            ),
            "",
            "## Kiểm tra độ nhạy với vòng đời cuộc gọi",
            "",
            (
                "GitHub dùng ngữ nghĩa gốc. R12 của dự án yêu cầu cuộc gọi hoàn tất. "
                "Bảng sau loại riêng R12 trên log sạch để thấy ảnh hưởng của khác biệt này."
            ),
            "",
            "| Phương pháp | Sai ở R12 | Sai / Có kết luận ở 21 quy tắc còn lại | Có kết luận / Chấm được |",
            "|---|---:|---:|---:|",
        ]
    )
    for name, d in bench["scenarios"]["clean"]["all"].items():
        t = bench["by_rule"]["R12"][name]
        lines.append(
            f"| {name} | {t['wrong']} | {d['wrong'] - t['wrong']}/{d['decisions'] - t['decisions']} | {d['decisions'] - t['decisions']}/{d['determinate'] - t['determinate']} |"
        )
    lines.extend(
        [
            "",
            "## Tìm liên kết",
            "",
            "| Mức che | Phạm vi | Truy vấn | Nhiều ứng viên | Gần nhất đúng | MLP đúng trước ngưỡng | Đúng / Đã gợi ý sau ngưỡng |",
            "|---|---|---:|---:|---:|---:|---:|",
        ]
    )
    for level, entry in links["levels"].items():
        for horizon in PLAN["retrieval"]["horizons"]:
            scores = entry[horizon]
            m = scores["extra"]
            lines.append(
                f"| {level} | {horizon} | {scores['all']['queries']} | {scores['all']['multiple']} | {m['recent']['top1']} | {m['ranked']['top1']} | {m['selective']['top1']}/{m['selective']['issued']} |"
            )
    lines.extend(
        [
            "",
            (
                "Các lần che lặp lại cùng hồ sơ có tương quan. Xem paired.csv và ranking.csv để đọc khoảng bootstrap theo hồ sơ. "
                "Chi phí tài liệu là đơn vị giả định. Thời gian và bộ nhớ Python đo riêng trên mẫu log sạch, xem resources.csv."
            ),
            "",
        ]
    )
    (dest / "REPORT.md").write_bytes("\n".join(lines).encode())
