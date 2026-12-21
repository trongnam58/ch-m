"""Separate public synthetic examples from the private, versioned research inputs."""

import json
import zipfile
from hashlib import sha256
from pathlib import Path

HOME = Path(__file__).resolve().parent
ROOT = HOME.parent
OUT = ROOT / "results/loan/workflow_v82"
LOCK = HOME / "lock.json"
PIN = ROOT / "V8.2.sha256"
PLAN = json.loads((HOME / "protocol.json").read_bytes())
PUBLIC = (
    "__init__.py",
    "workflow.py",
    "semantics.py",
    "sql.py",
    "matched.py",
    "samples.py",
)


def hash_file(path):
    if path.is_symlink() or not path.resolve().is_relative_to(ROOT):
        raise ValueError("Unexpected path")
    return sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def sources():
    files = [ROOT / "V8.2.md", ROOT / "Run-V82.ps1"]
    files.extend(
        p
        for p in HOME.rglob("*")
        if p.is_file()
        and p != LOCK
        and not any(
            x in p.parts for x in ("__pycache__", ".pytest_cache", ".ruff_cache")
        )
    )
    return {p.relative_to(ROOT).as_posix(): hash_file(p) for p in sorted(files)}


def verify(pin):
    if not pin or hash_file(LOCK) != pin or json.loads(LOCK.read_bytes()) != sources():
        raise ValueError("v8.2 code, protocol or pin changed")
    for folder, key in (("v80", "base80"), ("v81", "base81")):
        path = ROOT / folder / "lock.json"
        if hash_file(path) != PLAN[key]:
            raise ValueError("Changed predecessor lock")
        for name, expected in json.loads(path.read_bytes()).items():
            if hash_file(ROOT / name) != expected:
                raise ValueError("Changed predecessor source: " + name)
    if OUT.resolve() != OUT:
        raise ValueError("Output root must be local")


def check(pin):
    verify(pin)
    from v80 import release as frozen

    status = frozen.check(PLAN["base80"])
    if status["status"] != "PASS" or status["heldout_read"]:
        raise ValueError("Baseline check failed")
    return {
        "status": "PASS",
        "version": "8.2",
        "pin": pin,
        "heldout_read": False,
        "v80": status["status"],
        "v55": status["v55"],
    }


def package(target):
    """A small public distribution, explicitly excluding all study material."""
    files = {
        "v82/" + f: (HOME / f).read_bytes().replace(b"\r\n", b"\n") for f in PUBLIC
    }
    files["v82/__main__.py"] = b"from .samples import smoke\nprint(smoke())\n"
    files["README.md"] = (
        b"BPIC 8.2 synthetic examples only. Python 3.11+. Extract and run "
        b"`python -B -m v82` from this folder. Eight technical indicators. "
        b"No participant files, actual applications, trained models or API keys.\n"
    )
    files["SHA256SUMS"] = (
        "\n".join(
            sha256(data).hexdigest() + "  " + name
            for name, data in sorted(files.items())
        )
        + "\n"
    ).encode()
    target.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(target, "x") as archive:
        for name, data in sorted(files.items()):
            archive.writestr(zipfile.ZipInfo(name), data)
    return {"package": str(target), "sha256": sha256(target.read_bytes()).hexdigest()}


def save(path, data):
    with path.open("x", encoding="utf8", newline="\n") as stream:
        json.dump(
            data, stream, indent=2, sort_keys=True, allow_nan=False, ensure_ascii=False
        )
        stream.write("\n")


def report(split, summary, metrics, edges, other):
    stats = summary["stats"]
    lines = [
        f"# BPIC 2017 · v8.2 · {split}",
        "",
        "Chỉ báo kỹ thuật trên log. Chuẩn nội bộ chưa được thẩm định pháp lý độc lập.",
        f"{summary['cases']} hồ sơ, {summary['events']} sự kiện, {stats['pairs']} cặp hồ sơ × quy tắc.",
        f"{stats['automatic']} kết luận v5.5, {stats['recorded_V']} vi phạm tự động và {stats['screen']} tín hiệu.",
        f"{stats['stable']} kết luận ổn định khi chèn sự kiện nhất quán. {stats['certified']} còn đủ căn cứ sau kiểm tra nguồn.",
        f"{stats['matched']} cặp thuộc 8 quy tắc có hai cách cài đặt, {stats['disagreement']} bất đồng.",
        f"14 quy tắc bổ sung có {other['total']['same_state']}/{other['total']['pairs']} trạng thái trùng v5.5.",
        "",
        "## Sàng lọc trên các lượt bị tác động",
        "",
        "| Nhóm | Phương pháp | Cờ khớp | Cờ lệch | Cờ ngoài mẫu chấm | F1 |",
        "|---|---|---:|---:|---:|---:|",
    ]
    for group in ("common", "extended"):
        for name, row in metrics[group]["methods"].items():
            f1 = "—" if row["f1"] is None else format(row["f1"], ".2%")
            lines.append(
                f"| {group} | {name} | {row['tp']} | {row['fp']} | {row['unscored_flags']} | {f1} |"
            )
    lines += [
        "",
        "Mỗi hồ sơ có thể lặp lại. Hybrid chỉ phân tích thăm dò. Xem bootstrap và loại trừ từng họ lỗi trong stress.json.",
        "",
        "## Liên kết ẩn",
        "",
        "| Kiểu | Lượt | Gần nhất | Hoạt động gần nhất | MLP | MLP có ngưỡng từ chối |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for name, g in edges["groups"].items():
        arms = g["arms"]
        lines.append(
            f"| {name} | {arms['recent']['trials']} | {arms['recent']['top1']} | {arms['last_activity']['top1']} | {arms['mlp']['top1']} | {arms['mlp_selective']['abstain']} |"
        )
    lines += [
        "",
        "Ở cột cuối, đếm số lượt mô hình từ chối. Các cột xếp hạng đếm số lần đứng đầu đúng. Khi không có nguồn, cần kiểm riêng số đề xuất sai.",
        "",
        "## Hàng đợi",
        "",
        "| Cách xếp | Ngân sách | Cặp có đủ lượt tra cứu | Phản ví dụ được tra cứu | Hồ sơ có phản ví dụ được tra cứu |",
        "|---|---:|---:|---:|---:|",
    ]
    for name, rows in summary["budgets"].items():
        for r in rows:
            lines.append(
                f"| {name} | {r['percent']}% | {r['pairs_addressed']} | {r['technical_V']} | {r['applications']} |"
            )
    lines += [
        "",
        "Tra cứu là mô phỏng chi phí. Chưa có số liệu tiết kiệm thời gian từ người duyệt.",
        "Tệp operator.jsonl và queue.csv chỉ dành cho người quản lý dữ liệu.",
    ]
    return "\n".join(lines) + "\n"


def experiment(split, pin, confirmed=False, workers=4, replay=False):
    if (
        split not in ("dev", "heldout")
        or confirmed is not (split == "heldout")
        or (confirmed and replay)
    ):
        raise ValueError("Explicit authorization for the reserved cohort only")
    check(pin)
    from tempfile import TemporaryDirectory

    from v52.publication import publish, unused
    from v52.release import load
    from v80 import release as frozen

    from . import benchmark, edges, integration, sql_audit

    target = OUT / split
    if replay:
        expected = inspect(target, pin, split)
        context = TemporaryDirectory()
    else:
        unused(target)
        context = publish(target)
    if confirmed:
        # One official v8 run, then reuse its verified nested baselines. No
        # second opening by independent predecessor runners or silent reruns.
        inspect(OUT / "dev", pin, "dev")
        official = frozen.BASE / split
        if not official.exists():
            frozen.run("heldout", PLAN["base80"], workers, confirmed=True)
        frozen.inspect(official, split, PLAN["base80"])
        base = official / "baseline"
        ledger = base / "baseline/baseline"
    else:
        base = frozen.old.BASE / split
        ledger = frozen.old.frozen.frozen.BASE / split
    ref = frozen.old.inspect(base, split, frozen.PIN)
    logs, sample = load(split, confirmed)
    if sample != ref["sample"]:
        raise ValueError("Selection changed")
    with context as tmp:
        dest = Path(tmp)
        summary = integration.evaluate_logs(logs, base, ledger, dest)
        save(dest / "summary.json", summary)
        other = sql_audit.audit(logs)
        save(dest / "sql_audit.json", other)
        edge = edges.study(logs, unseen=confirmed)
        save(dest / "edges.json", edge)
        print("Running paired stress tests...", flush=True)
        metrics = benchmark.run(logs, ledger, split=split, confirmed=confirmed)
        save(dest / "stress.json", metrics)
        (dest / "REPORT.md").write_bytes(
            report(split, summary, metrics, edge, other).encode()
        )
        frozen.old.inspect(base, split, frozen.PIN)
        verify(pin)
        stamp = {
            "version": "8.2",
            "split": split,
            "lock": pin,
            "sample": sample,
            "baseline": hash_file(base / "manifest.json"),
            "files": frozen.hashes(dest),
        }
        save(dest / "manifest.json", stamp)
        if replay and stamp != expected:
            raise ValueError("Non-reproducible run")
    if inspect(target, pin, split) != stamp:
        raise ValueError("Published outputs differ")
    return {
        "status": "PASS",
        "split": split,
        "folder": str(target),
        "verified_replay": replay,
        "manifest": hash_file(target / "manifest.json"),
        "cases": len(logs),
    }


def inspect(folder, pin, split):
    from v80.release import hashes

    record = json.loads((folder / "manifest.json").read_bytes())
    if (
        record["version"] != "8.2"
        or record["lock"] != pin
        or record["split"] != split
        or record["files"] != hashes(folder)
        or not {
            "summary.json",
            "operator.jsonl",
            "stress.json",
            "edges.json",
            "REPORT.md",
            "queue.csv",
            "sql_audit.json",
        }
        <= set(record["files"])
    ):
        raise ValueError("Output mismatch")
    return record
