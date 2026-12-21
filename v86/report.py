"""Aggregate development diagnostics. Never export case, actor or event identifiers."""

from collections import Counter

from v5.graph import key
from v83 import release
from v85 import capacity, review

from . import acquisition, planning, workflow


def operator_metrics(logs, models):
    ops = {
        v["case_key"]: v
        for v in release.integration._json_lines(release.OUT / "dev/operator.jsonl")
    }
    if set(ops) != set(map(key, logs)):
        raise ValueError("Unexpected dev operator set")
    assignments = acquisition.partitions(logs)
    work, table = {}, {}
    stats, routes, proposals = Counter(), Counter(), Counter()
    for cid, rows in sorted(logs.items()):
        uid = key(cid)
        r = workflow.inspect(rows, now=0)
        op, case = r["operator"], r["case"]
        original = ops[uid]
        review.validate_case(rows, original)
        if (
            op["decisions"] != original["decisions"]
            or review.tasks(case, original) != r["entries"]
            or any(
                item["screen"] != original["rules"][code]["screen"]
                for code, item in op["rules"].items()
            )
        ):
            raise ValueError("Drift from the v8.5 queue or decisions")
        work[uid] = r["work"]
        sources = {e["source"] for e in r["entries"]}
        stats.update(
            cases=1,
            events=len(rows),
            pending=len(r["routes"]),
            reviewed=len(work[uid]["pairs"]),
            flags=len(work[uid]["flags"]),
            grouped=len(work[uid]["sources"]),
            raw=len(r["entries"]),
            finance_cases=int(
                bool(
                    sources
                    & {"application_register", "offer_register", "cost_register"}
                )
            ),
        )
        stats.update(op["decisions"].values())
        routes.update(source or "unmatched" for source in r["routes"].values())
        choice = acquisition.recommend(
            rows,
            models[assignments[uid]],
            prices=dict.fromkeys(acquisition.replay.SOURCES, 1),
            remaining=1,
        )
        proposals[choice[0] if choice else "none"] += 1
        for k, v in op["rules"].items():
            table[uid, k] = {
                "screen": v["screen"],
                "lookups": work[uid]["pairs"].get(k, set()),
                "review": bool(v["review_reasons"]),
                "high_tasks": set(),
            }
    ordered = capacity.rank(table, "fewest_first")
    schedules = {}
    for b, opening in ((105, 0), (210, 0), (240, 0), (180, 1)):
        paid = set()
        opened = set()
        for q, _ in ordered:
            if len(paid) + 1 + opening * len(opened | {q[0]}) > b:
                break
            paid.add(q)
            opened.add(q[0])
        ready = {
            (cid, k)
            for (cid, k), v in table.items()
            if v["screen"]
            and v["lookups"]
            and all((cid, q) in paid for q in v["lookups"])
        }
        short = {
            "flags": len(ready),
            "opened": len(opened),
            "lookups": len(paid),
            "all_flags": sum(
                bool(work[c]["flags"])
                and all((c, k) in ready for k in work[c]["flags"])
                for c in opened
            ),
            "all_review": sum(
                all((c, q) in paid for q in work[c]["sources"]) for c in opened
            ),
        }
        schedules[str(b)] = {
            "opening": opening,
            "short": short,
            **{
                goal: planning.plan(work, budget=b, opening=opening, goal=goal)[1]
                for goal in ("flags", "cases")
            },
        }
    return {
        "counts": dict(stats),
        "routes": dict(routes),
        "archive_proposals": dict(proposals),
        "schedules": schedules,
    }


def render(data):
    op = data["operator"]
    c = op["counts"]
    lines = [
        "# BPIC 2017 · v8.6 · Phân tích dev",
        "",
        f"{c['cases']} hồ sơ và {c['events']} sự kiện. Không mở D4. Không gọi API.",
        "Chuẩn kỹ thuật nội bộ có chung đặc tả với bộ kiểm. Chưa có kiểm định pháp lý độc lập.",
        "",
        (
            f"Trên log gốc có {c['SATISFIED']} cặp đạt, {c.get('VIOLATION', 0)} cặp vi phạm kỹ thuật, "
            f"{c['pending']} cặp chờ và {c['flags']} cờ. Quyết định khớp v8.5."
        ),
        (
            f"{c['reviewed']} cặp cần xem với {c['grouped']} yêu cầu sau gom. "
            f"{c['finance_cases']} hồ sơ cần đối soát tài chính."
        ),
        (
            f"Bảng tra chọn được nguồn có trong yêu cầu cho {c['pending'] - op['routes'].get('unmatched', 0)}/{c['pending']} cặp chờ. "
            "Chưa có nguồn bên ngoài trả chứng từ thật."
        ),
        "",
        "## Lịch dự kiến",
        "",
        "Các ngân sách được giải riêng. Mỗi lượt tra giá 1. Đủ lịch chưa xác nhận hoàn thành việc.",
        "",
        "| Ngân sách | Giá mở | Mục tiêu | Lượt | Mở hồ sơ | Cờ đủ lịch | Hồ sơ đủ mọi cờ | Hồ sơ đủ mọi việc |",
        "|---:|---:|---|---:|---:|---:|---:|---:|",
    ]
    for b, schedule in sorted(op["schedules"].items(), key=lambda x: int(x[0])):
        for mode, label in (
            ("short", "Việc ngắn v8.5"),
            ("flags", "Cân bằng cờ"),
            ("cases", "Trọn hồ sơ"),
        ):
            s = schedule[mode]
            lines.append(
                f"| {b} | {schedule['opening']} | {label} | {s['lookups']} | {s['opened']} | {s['flags']} | {s['all_flags']} | {s['all_review']} |"
            )
    for family, title in (("event", "Che sự kiện"), ("source", "Che nhóm nguồn")):
        t = data["replay"][family]["all"]
        lines.extend(
            [
                "",
                "## " + title,
                "",
                (
                    f"Mất {t['population']['lost']} lượt kết luận. Mỗi hồ sơ được dùng lại qua các lần che. "
                    "Phục hồi phải đúng cả nhãn và dẫn chứng. Toàn bộ nhãn nhị phân gốc là đạt."
                ),
                "",
                "| Cách chọn | Lượt tra | Không thêm sự kiện | Phục hồi | Sai mới | Cờ mất thêm | Cờ thừa mới | Cải thiện cờ ròng | Giảm sai lệch hàng chờ |",
                "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
            ]
        )
        for method in (
            "random",
            "requests",
            "gaps",
            "activities",
            "with_link",
            "screen",
            "joint",
            "queue",
            "v86",
            "oracle",
        ):
            m = t[method]
            lines.append(
                f"| {method} | {m['queries']} | {m['empty_delta']} | {m['recovered']} | {m['new_errors']} | {m['flags_lost']} | {m['false_flags_added']} | {m['screen_net']} | {m['queue_fit']} |"
            )
        m = t["v86"]
        lines.extend(
            [
                "",
                (
                    f"v8.6 phục hồi {m['pending_restored']} mục chờ ban đầu, làm mất {m['pending_lost']}, "
                    f"loại {m['excess_removed']} mục thừa và tạo {m['excess_added']} mục thừa."
                ),
            ]
        )
    lines.extend(
        [
            "",
            (
                "Các lượt che chỉ phục hồi sự kiện đã tồn tại. Hàng chờ trong phép che chỉ gồm các mục symbolic. "
                "Các cờ thay đổi được chấm trước bước yêu cầu người rà soát. Oracle biết trước kết quả. "
                "Chưa đo thời gian của người thật."
            ),
        ]
    )
    return "\n".join(lines) + "\n"
