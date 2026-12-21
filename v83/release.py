"""Pinned v8.3 technical experiment with a separate, one-use owner gate."""

import json
import os
import platform
import sqlite3
from contextlib import contextmanager
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

from v52.publication import publish, unused
from v80 import release as frozen
from v82 import release as previous
from v82 import sql_audit

from . import VERSION, benchmark, edges, integration

HOME = Path(__file__).resolve().parent
ROOT = HOME.parent
OUT = ROOT / "results/loan/workflow_v83"
LOCK = HOME / "lock.json"
PIN = ROOT / "V8.3.sha256"
PLAN = json.loads((HOME / "protocol.json").read_bytes())
FILES = {
    "summary.json",
    "operator.jsonl",
    "queue.csv",
    "stress.json",
    "edges.json",
    "sql_audit.json",
    "REPORT.md",
}


def runtime():
    import numpy
    import pandas
    import pyarrow

    return {
        "python": platform.python_version(),
        "sqlite": sqlite3.sqlite_version,
        "numpy": numpy.__version__,
        "pandas": pandas.__version__,
        "pyarrow": pyarrow.__version__,
    }


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def canonical(obj):
    return sha256(
        json.dumps(obj, sort_keys=True, allow_nan=False, separators=(",", ":")).encode()
    ).hexdigest()


def write(path, data):
    with path.open("x", encoding="utf-8", newline="\n") as f:
        json.dump(
            data, f, ensure_ascii=False, allow_nan=False, sort_keys=True, indent=2
        )
        f.write("\n")


def sources():
    files = [ROOT / "Run-V83.ps1", ROOT / "V8.3.md", previous.PIN]
    files.extend(
        p
        for p in HOME.rglob("*")
        if p.is_file()
        and p != LOCK
        and not {"__pycache__", ".pytest_cache", ".ruff_cache"}.intersection(p.parts)
    )
    return {
        p.relative_to(ROOT).as_posix(): previous.hash_file(p) for p in sorted(files)
    }


def verify(pin):
    if (
        not pin
        or previous.hash_file(LOCK) != pin
        or json.loads(LOCK.read_bytes()) != sources()
    ):
        raise ValueError("v8.3 source, test, protocol or pin mismatch")
    if (
        PLAN != json.loads((HOME / "protocol.json").read_bytes())
        or PLAN["version"] != VERSION
        or PLAN["base82"] != previous.PIN.read_text().strip()
        or PLAN["rates"] != list(edges.RATES)
        or PLAN["seeds"] != list(edges.SEEDS)
        or PLAN["runtime"] != runtime()
    ):
        raise ValueError("Protocol, predecessor or runtime changed")
    if OUT.resolve() != OUT or not OUT.is_relative_to(ROOT):
        raise ValueError("Output root must be local")
    previous.verify(PLAN["base82"])


def check(pin):
    verify(pin)
    status = previous.check(PLAN["base82"])
    if status["status"] != "PASS" or status["heldout_read"]:
        raise ValueError("Baseline failed")
    return {
        "version": VERSION,
        "status": "PASS",
        "heldout_read": False,
        "source_sha256": pin,
        "base82": status["pin"],
        "runtime": runtime(),
    }


def _paths(split):
    if split == "dev":
        return frozen.old.BASE / split, frozen.old.frozen.frozen.BASE / split
    if split != "heldout":
        raise ValueError("Unsupported cohort")
    base = frozen.BASE / split / "baseline"
    return base, base / "baseline/baseline"


def _report(split, summary, scores, links):
    s = summary["stats"]
    rows = [
        f"# BPIC 2017 · v8.3 · {split}",
        "",
        "Đo chỉ báo kỹ thuật trên log và chuẩn nội bộ. Chưa có thẩm định pháp lý độc lập.",
        "",
        f"{summary['cases']} hồ sơ, {summary['events']} sự kiện, {s['pairs']} cặp hồ sơ × quy tắc.",
        f"{s['decisive']} kết luận nhị phân, {s['violation']} vi phạm kỹ thuật tự động, {s['screened']} cờ và {s['certified']} chứng nhận đủ điều kiện.",
        f"{s['review']} cặp cần theo dõi, gồm {s['priced']} cặp có giá tra cứu và {s['financial']} cặp cần đối soát nguồn. Có {s['overlap']} cặp thuộc cả hai nhóm.",
        "Ngân sách chỉ đếm các lượt tra cứu mô phỏng trên cùng danh sách có giá.",
        "",
        "## Sàng lọc theo giao thức v8.2",
        "",
        "| Nhóm | Phương pháp | TP | FP | FN | Ngoài mẫu chấm | F1 |",
        "|---|---|---:|---:|---:|---:|---:|",
    ]
    for group in ("clean", "common", "extended"):
        for arm in benchmark.ARMS:
            m = scores[group]["methods"][arm]
            rate = "—" if m["f1"] is None else f"{m['f1']:.2%}"
            rows.append(
                f"| {group} | {arm} | {m['tp']} | {m['fp']} | {m['fn']} | {m['unscored_flags']} | {rate} |"
            )
    delta = scores["bootstrap"]["common"]["delta_f1"]["screen_minus_flag"]
    rows.extend(
        [
            "",
            f"Chênh lệch F1 screen trừ flag trên các lượt chịu tác động F1–F9 là {delta['delta']}. Khoảng bootstrap 95% là {delta['ci95']}.",
            "Xem stress.json cho từng quy tắc, mức nhiễu và kiểm tra loại R12/R15. Hybrid chỉ dùng thăm dò.",
            "",
            "## Đề xuất liên kết",
            "",
            "So sánh cùng tiền tố. Các dòng one và one_ambiguous đo vị trí đầu trước ngưỡng. Chain có gợi ý do cách che nên chỉ dùng phân tích phụ.",
            "Ở các dòng mất dữ liệu khác, chỉ tính đề xuất đầu tiên sau ngưỡng. Các lượt có lặp theo seed và mức nhiễu.",
            "",
            "| Nhóm | Phương pháp | Đúng | Sai | Từ chối |",
            "|---|---|---:|---:|---:|",
        ]
    )
    for group in ("one", "one_ambiguous", "chain", "missing_origin"):
        for arm in (
            "raw_recent",
            "raw_mlp",
            "recent",
            "mlp",
            "min_degree",
            "last_activity",
            "v82",
            "possible_orphan",
        ):
            m = links["groups"][group]["arms"][arm]
            rows.append(
                f"| {group} | {arm} | {m['correct']} | {m['wrong']} | {m['abstain']} |"
            )
    for name, rates in sorted(links["sensitivity"].items()):
        for arm in ("v82", "possible_orphan", "any_orphan"):
            counts = [
                sum(v["all"]["arms"][arm][k] for v in rates.values())
                for k in ("correct", "wrong", "abstain")
            ]
            rows.append(f"| {name} | {arm} | {counts[0]} | {counts[1]} | {counts[2]} |")
    rows.extend(
        [
            "",
            "Việc mất đồng thời lần tạo và mã liên kết cũ có thể làm hai lịch sử khác nhau trông giống nhau. Gợi ý luôn cần kiểm chứng độc lập. Không tự ghi liên kết vào đồ thị.",
            "",
        ]
    )
    return "\n".join(rows)


def _validate_edges(links):
    n = links["queries"]
    if (
        links["updates"] != 0
        or n < 0
        or links["rates"] != PLAN["rates"]
        or links["seeds"] != PLAN["seeds"]
        or set(links["sensitivity"]) != {"origin", "owner", "joint", "mixed"}
    ):
        raise ValueError("Edge protocol drift")

    def validate(group, expected):
        if group["queries"] != expected or expected < 0:
            raise ValueError("Wrong query count")
        for m in group["arms"].values():
            values = [m[k] for k in ("correct", "wrong", "abstain")]
            if min(values) < 0 or sum(values) != expected:
                raise ValueError("Invalid recommendation totals")

    for name in ("one", "chain", "missing_origin"):
        g = links["groups"][name]
        validate(g, n)
        validate(links["groups"][name + "_ambiguous"], g["ambiguous"])
    for rates in links["sensitivity"].values():
        if set(rates) != set(map(str, PLAN["rates"])):
            raise ValueError("Rate grid incomplete")
        for parts in rates.values():
            size = n * len(PLAN["seeds"])
            validate(parts["all"], size)
            validate(parts["absent"], parts["absent"]["queries"])
            validate(parts["retained"], size - parts["absent"]["queries"])


def _validate_stress(scores, n, split, ledger):
    info = scores["audit"]
    if (
        info["split"] != split
        or not info["technical_reference_only"]
        or info["ledger"] != digest(ledger / "ledger.jsonl")
        or scores["clean"]["applications"] != n
        or scores["clean"]["pairs"] != n * 22
    ):
        raise ValueError("Scoring reference or denominator changed")
    for name in ("common", "extended"):
        row = scores[name]
        rates = scores["strata"]["rates"][name]
        if (
            row["pairs"] != row["case_visits"] * 22
            or set(rates) != set(map(str, PLAN["rates"]))
            or sum(r["visits"] for r in rates.values()) != row["case_visits"]
        ):
            raise ValueError("Incomplete scoring strata")
        for arm in benchmark.ARMS:
            for field in ("tp", "fp", "fn"):
                if (
                    sum(r["methods"][arm][field] for r in rates.values())
                    != row["methods"][arm][field]
                ):
                    raise ValueError("Inconsistent screening counts")
    if (
        split == "dev"
        and canonical({k: v for k, v in scores.items() if k != "strata"})
        != PLAN["dev_v82_scores"]
    ):
        raise ValueError("v8.2 metric regression on dev")


def inspect(folder, pin, split="dev", *, confirmed=False, manifest_pin=None):
    if split not in ("dev", "heldout") or confirmed is not (split == "heldout"):
        raise ValueError("Wrong verification boundary")
    verify(pin)
    manifest = folder / "manifest.json"
    if manifest_pin and digest(manifest) != manifest_pin:
        raise ValueError("Manifest receipt changed")
    stamp = json.loads(manifest.read_bytes())
    if (
        stamp.get("version") != VERSION
        or stamp.get("split") != split
        or stamp.get("lock") != pin
        or not stamp.get("sample")
        or not stamp.get("baseline")
        or stamp.get("runtime") != runtime()
        or set(stamp.get("files", {})) != FILES
        or stamp["files"] != frozen.hashes(folder)
        or any((folder / name).stat().st_size == 0 for name in FILES)
    ):
        raise ValueError("Incomplete output or inconsistent manifest")
    base, ledger = _paths(split)
    ref = frozen.old.inspect(base, split, frozen.PIN)
    if stamp["sample"] != ref["sample"] or stamp["baseline"] != digest(
        base / "manifest.json"
    ):
        raise ValueError("Unexpected baseline")
    n = ref["sample"]["evaluated_cases"]
    cases = {}
    for row in integration._json_lines(folder / "operator.jsonl"):
        cid = row.pop("case_key")
        if cid in cases:
            raise ValueError("Duplicate operator case")
        cases[cid] = row

    def read(name):
        return json.loads((folder / (name + ".json")).read_bytes())

    summary, queue = integration.summarize(cases, base, ledger)
    if (
        n != len(cases)
        or summary != read("summary")
        or (folder / "queue.csv").read_bytes() != queue.encode("utf-8-sig")
    ):
        raise ValueError("Operator, queue or totals mismatch")
    if split == "dev" and (
        n != 125
        or summary["events"] != 4800
        or any(summary["stats"][k] != v for k, v in PLAN["dev_counts"].items())
    ):
        raise ValueError("Dev counts changed")
    audit = read("sql_audit")
    if (
        audit["total"]["pairs"] != 14 * n
        or set(audit["by_rule"]) != set(sql_audit.SCOPES)
        or any(m["pairs"] != n for m in audit["by_rule"].values())
        or summary["stats"]["paired"] != 8 * n
    ):
        raise ValueError("Incomplete rule coverage")
    scores = read("stress")
    links = read("edges")
    _validate_edges(links)
    _validate_stress(scores, n, split, ledger)
    if (folder / "REPORT.md").read_bytes() != _report(
        split, summary, scores, links
    ).encode():
        raise ValueError("Inconsistent report")
    return stamp


@contextmanager
def _one_attempt(root, identity):
    """Keep a durable intent even after a crash. Do not retry a reserved read."""
    root.mkdir(parents=True, exist_ok=True)
    receipt = root / "official-attempt.json"
    with receipt.open("x", encoding="utf8") as f:
        json.dump(identity | {"state": "started"}, f, sort_keys=True)
        f.flush()
        os.fsync(f.fileno())
    result = {}
    try:
        yield result
    except BaseException as exc:
        write(
            root / "official-failed.json",
            identity | {"state": "failed", "error_type": type(exc).__name__},
        )
        raise
    else:
        write(
            root / "official-completed.json", identity | result | {"state": "completed"}
        )


def _build(dest, split, pin, confirmed, workers):
    from v52.release import load

    if confirmed:
        official = frozen.BASE / split
        if not official.exists():
            frozen.run("heldout", PLAN["base80"], workers, confirmed=True)
        frozen.inspect(official, split, PLAN["base80"])
    base, ledger = _paths(split)
    ref = frozen.old.inspect(base, split, frozen.PIN)
    logs, sample = load(split, confirmed)
    if sample != ref["sample"] or sample["evaluated_cases"] != len(logs):
        raise ValueError("Unexpected cohort")
    print("Checking rules and reconstructing review work...", flush=True)
    summary = integration.evaluate_logs(logs, base, ledger, dest)
    write(dest / "summary.json", summary)
    write(dest / "sql_audit.json", sql_audit.audit(logs))
    print("Measuring ranking under missing links and missing origins...", flush=True)
    links = edges.study(logs, unseen=confirmed)
    _validate_edges(links)
    write(dest / "edges.json", links)
    print("Scoring the paired stress grid...", flush=True)
    scores = benchmark.run(logs, ledger, split=split, confirmed=confirmed)
    _validate_stress(scores, len(logs), split, ledger)
    write(dest / "stress.json", scores)
    (dest / "REPORT.md").write_bytes(_report(split, summary, scores, links).encode())
    write(
        dest / "manifest.json",
        {
            "sample": sample,
            "version": VERSION,
            "split": split,
            "lock": pin,
            "baseline": digest(base / "manifest.json"),
            "runtime": runtime(),
            "files": frozen.hashes(dest),
        },
    )
    return inspect(dest, pin, split, confirmed=confirmed)


def _run(split, pin, workers, confirmed, replay):
    target = OUT / split
    expected = inspect(target, pin) if replay else None
    context = TemporaryDirectory() if replay else publish(target)
    with context as folder:
        result = _build(Path(folder), split, pin, confirmed, workers)
        if replay and (
            expected != result
            or digest(Path(folder) / "manifest.json")
            != digest(target / "manifest.json")
        ):
            raise ValueError("Replay mismatch")
    if inspect(target, pin, split, confirmed=confirmed) != result:
        raise ValueError("Publication mismatch")
    return {
        "status": "PASS",
        "split": split,
        "cases": result["sample"]["evaluated_cases"],
        "manifest": digest(target / "manifest.json"),
        "source_sha256": pin,
        "replay": replay,
    }


def experiment(split, pin, *, confirmed=False, workers=4, replay=False, dev_pin=None):
    if (
        split not in ("dev", "heldout")
        or confirmed is not (split == "heldout")
        or (confirmed and (replay or not dev_pin))
        or type(workers) is not int
        or not 1 <= workers <= 8
    ):
        raise ValueError(
            "Reserved dataset requires an explicit one-time owner run and both pins"
        )
    check(pin)
    if not confirmed:
        return _run(split, pin, workers, False, replay)
    ready(pin, dev_pin)
    unused(OUT / split)
    with _one_attempt(OUT, {"source_sha256": pin, "dev_manifest": dev_pin}) as receipt:
        result = _run(split, pin, workers, True, False)
        receipt["manifest"] = result["manifest"]
        return result


def ready(pin, dev_pin):
    check(pin)
    if not dev_pin:
        raise ValueError("An independently saved dev receipt is required")
    inspect(OUT / "dev", pin, manifest_pin=dev_pin)
    result = json.loads((OUT / "reproduction" / "verified.json").read_bytes())
    if (
        result.get("manifest") != dev_pin
        or result.get("source_sha256") != pin
        or result.get("clean_replay") is not True
        or result.get("status") != "PASS"
        or result.get("tests") != "PASS"
    ):
        raise ValueError("Missing clean reproduction receipt")
    for name in ("source.zip", "private-dev.zip"):
        if digest(OUT / "reproduction" / name) != result["artifacts"][name]:
            raise ValueError("Reproduction archive changed")
    unused(OUT / "official-attempt.json")
    unused(OUT / "heldout")
    return {
        "status": "PASS",
        "dev_manifest": dev_pin,
        "source_sha256": pin,
        "heldout_read": False,
    }
