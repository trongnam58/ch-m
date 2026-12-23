"""Pins, receipt and order of the sealed run.

v9.0 and the readings layer are scored first, from the pinned code. v8.8 and the older chain it
wraps come second, because that chain works for a long time on D4 before v8.8 can score, and a
failure there must not cost the main result. All of it was fixed before D4 was opened, so the
order decides nothing about the numbers.

An interrupted v9.0 score may continue with exactly the same code: it is deterministic and no
number has been written. The older chain has its own receipts and is never retried.
"""

import ctypes
import json
import subprocess
import sys
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from hashlib import sha256
from pathlib import Path

from openlaw import __main__ as notes_cli
from v90 import output

from . import cohort

HOME = Path(__file__).parent
OUT = output.ROOT / "results" / "loan" / "sealed"
OLD_GB = 5.0  # v8.8 states 3.5 to 4 GB for its own part on D4
KEEP_AWAKE = 0x80000001  # ES_CONTINUOUS | ES_SYSTEM_REQUIRED


def seal(pins: Mapping) -> str:
    return sha256(json.dumps(pins, sort_keys=True).encode()).hexdigest()


def code_digest() -> str:
    h = sha256()
    for p in sorted(HOME.glob("*.py")):
        h.update(p.name.encode() + p.read_bytes().replace(b"\r\n", b"\n"))
    return h.hexdigest()


def older_code() -> str:
    """The loader and the older chain are spread over many folders, so every one of them counts."""
    h = sha256()
    for p in sorted(p for d in ("src", "research", "v[0-9]*") for p in output.ROOT.glob(f"{d}/**/*.py")):
        h.update(p.relative_to(output.ROOT).as_posix().encode() + p.read_bytes().replace(b"\r\n", b"\n"))
    return h.hexdigest()


def pins() -> dict:
    """Everything the numbers depend on. Changing any of it needs a new rehearsal."""
    from research.bpic841 import study
    from v88 import heldout
    from v88 import output as output88

    if issues := output.problems(output.RESULTS / "dev"):
        raise SystemExit(f"Kết quả dev của v9.0 không còn nguyên: {issues}")
    return {
        "sealed": code_digest(),
        "older_code": older_code(),
        "v90": output.code_digest(),
        "v90_dev": output.sha(output.RESULTS / "dev" / "manifest.json"),
        "openlaw": notes_cli.code_digest(),
        "v88": output88.code_digest(),
        "v88_dev": output88.sha(heldout.DEV / "manifest.json"),
        "v88_rehearsal": output88.sha(heldout.REHEARSAL / "manifest.json"),
        "study841": study.lock(),
    }


def old_gates() -> None:
    """Every check of v8.4.1 and v8.8 that can fail without D4."""
    from research.bpic841 import study
    from v52 import release as provider
    from v88 import heldout
    from v88 import output as output88
    from v401 import cohort as commitment

    # The loader needs these two on D4 only. Neither reads an event.
    commitment.verify(commitment.PACKETS, provider.PLAN["cohort"])
    provider.bundle()
    heldout.preflight(output88.code_digest())
    status = study.ready(study.lock())
    if status["status"] != "PASS" or status["heldout_read"] is not False:
        raise ValueError("The v8.4.1 gate did not pass")


def old_started() -> bool:
    from research.bpic841 import study
    from v88 import heldout

    ours = (heldout.ATTEMPT, heldout.FAILED, heldout.HELDOUT)
    return any(p.exists() for p in (*ours, study.OUT / "official-attempt.json"))


def older(workers: int) -> None:
    """v8.8 on D4 in its own process, with its own receipts."""
    from research.bpic841 import study
    from v88 import output as output88

    command = [sys.executable, "-B", "-X", "utf8", "-u", "-m", "v88", "heldout", "--confirm-heldout"]
    command += ["--lock-sha256", study.lock(), "--code-sha256", output88.code_digest()]
    done = subprocess.run([*command, "--workers", str(workers)], cwd=output.ROOT, check=False)
    if done.returncode:
        again = "không chạy lại được" if old_started() else "chưa ghi phiếu mở, chạy lại đúng lệnh này"
        raise SystemExit(f"v8.8 hoặc chuỗi cũ dừng giữa chừng, {again}. Số của v9.0 không bị ảnh hưởng.")


def free_gb() -> float:
    class Memory(ctypes.Structure):
        _fields_ = [("size", ctypes.c_ulong), ("load", ctypes.c_ulong)]
        _fields_ += [(n, ctypes.c_ulonglong) for n in ("total", "free", "a", "b", "c", "d", "e")]

    m = Memory(size=ctypes.sizeof(Memory))
    ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
    return m.free / 2**30


@contextmanager
def wording(audit: Mapping) -> Iterator[None]:
    """The two reports describe dev or the external cases. Name this cohort instead, code unchanged."""
    from openlaw import report as notes
    from v90 import report

    n = audit["cohort"]
    rehearsal = "**DIỄN TẬP trên hồ sơ External đã biết, không dùng làm số liệu.**"
    text = (
        f"{rehearsal if 'stand_in' in n else 'D4, mở một lần, mã và giả thuyết khóa trước khi mở.'} "
        f"Lấy mẫu {n['sampled']} hồ sơ; bỏ {n['sampled'] - n['eligible']} hồ sơ không đủ điều kiện và "
        f"{n['shifted_aliases_removed']} hồ sơ gần trùng với dev hoặc với nhau. Log sạch đo trên "
        f"{audit['cases']} hồ sơ, lỗi cài thêm trên {audit['studied_cases']} hồ sơ trong số đó. Vai trò, bất "
        "biến, phụ thuộc và mô hình lấy nguyên từ 125 hồ sơ dev; người chưa gặp ở dev không có vai trò."
    )
    old = report._origin, notes.WHERE
    report._origin, notes.WHERE = (lambda a: text), {**notes.WHERE, cohort.SPLIT: text}
    try:
        yield
    finally:
        report._origin, notes.WHERE = old


def measured(folder: Path) -> bool:
    done = folder / "openlaw" / "metrics.json"
    return done.exists() and not output.problems(folder / "v90")


def measure(logs: Mapping, sample: Mapping, folder: Path, workers: int) -> None:
    """v9.0 beside v8.9 and SQL, then the readings layer on the same cases."""
    from openlaw import measure as notes
    from openlaw import protocol, report
    from v90 import evaluate
    from v90.base import gate as gate89

    release, world = notes_cli._release(), cohort.world(logs)
    if not (folder / "v90" / "manifest.json").exists():
        metrics, _ = evaluate.run(world, workers, release, gate89.released())
        metrics["audit"]["cohort"] = dict(sample)
        with wording(metrics["audit"]):
            output.save(metrics, folder / "v90", output.code_digest())
    main = output.read_json(folder / "v90" / "metrics.json")
    result = notes.run(world, [release], workers)
    if changed := notes.unchanged(result, main):
        raise ValueError(f"The readings layer did not see the conclusions of v9.0: {changed}")
    audit = {"split": cohort.SPLIT, "openlaw": notes_cli.code_digest(), "v90": output.code_digest()}
    audit["cohort"] = main["audit"]["cohort"]
    result |= {"audit": audit, "checks": protocol.judge(result)}
    (folder / "openlaw").mkdir(parents=True, exist_ok=True)
    with wording(main["audit"]):
        # Frozen wording: these numbers are compared with this run, nothing was published.
        text = report.markdown(result).replace("kết quả đã công bố", "kết quả v9.0 của cùng lượt chạy")
    (folder / "openlaw" / "REPORT.md").write_text(text, encoding="utf-8", newline="\n")
    part = folder / "openlaw" / "metrics.part"
    output.write_json(part, result)
    part.replace(part.with_suffix(".json"))  # last and whole: it marks the part as done


def rehearsed(now: Mapping) -> list[str]:
    folder = OUT / "rehearsal"
    kept = folder / "pins.json"
    if not kept.exists() or not measured(folder):
        return ["Chưa diễn tập xong: chạy `python -m sealed rehearse`."]
    return [] if output.read_json(kept) == now else ["Mã đã đổi sau lần diễn tập. Diễn tập lại."]


def rehearse(workers: int) -> str:
    folder, now = OUT / "rehearsal", pins()
    if (OUT / "attempt.json").exists():
        raise SystemExit("D4 đã mở. Không diễn tập lại.")
    old_gates()
    if rehearsed(now):
        if folder.exists():
            raise SystemExit(f"{folder} thuộc mã khác hoặc bị dở. Đổi tên hay xóa thư mục đó rồi chạy lại.")
        folder.mkdir(parents=True)
        measure(*cohort.stand_in(), folder, workers)
        if pins() != now:
            raise SystemExit("Mã bị sửa trong lúc diễn tập. Diễn tập lại.")
        output.write_json(folder / "pins.json", now)
    return seal(now)


def owner(pin: str, workers: int) -> None:
    now, receipt = pins(), OUT / "attempt.json"
    if seal(now) != pin:
        raise SystemExit("Dấu mã không khớp. Chưa mở D4.")
    if receipt.exists():
        if output.read_json(receipt)["pins"] != now:
            raise SystemExit("D4 đã mở bằng mã khác. Không chạy tiếp.")
        if not old_started():
            old_gates()
    else:
        if issues := rehearsed(now):
            raise SystemExit("\n".join([*issues, "Chưa mở D4."]))
        old_gates()
        OUT.mkdir(parents=True, exist_ok=True)
        with receipt.open("x", encoding="utf-8") as f:
            json.dump({"pins": now, "state": "started"}, f, indent=1)
    if sys.platform == "win32":
        ctypes.windll.kernel32.SetThreadExecutionState(KEEP_AWAKE)
    if not measured(OUT / "heldout"):
        measure(*cohort.sealed(), OUT / "heldout", workers)
        print(f"v9.0 và openlaw xong: {OUT / 'heldout'}", flush=True)
    if old_started():
        print("Chuỗi cũ v8.8 đã chạy, không chạy lại.")
    elif free_gb() < OLD_GB:
        print(f"Chưa chạy v8.8: cần {OLD_GB:.0f} GB RAM trống. Đóng bớt ứng dụng rồi chạy lại đúng lệnh này.")
    else:
        older(workers)
