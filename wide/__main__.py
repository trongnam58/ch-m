"""python -m wide clean|errors

clean    clean logs, role views and lost events on every case outside D4 (over an hour)
errors   errors F1 to F18 and planted violations on 3,000 new cases (over two hours)

Offline. D4 is never read. A stopped run continues with the same command.
"""

import argparse
import sys
from collections.abc import Iterable
from concurrent.futures import ProcessPoolExecutor, as_completed
from hashlib import sha256
from pathlib import Path

import numpy as np

from v90 import output

from . import cohort, protocol, report, score

EVENTS = Path.home() / "nsai_archive_bpic2017" / "data" / "interim" / "bpic2017_events.parquet"
RESULTS = output.ROOT / "results" / "loan" / "wide"
MODEL_SHA = "d7a0b7dea928db48c687062a33623667add99c84fe50bc4daa4a62831744607c"


def pool(workers: int) -> ProcessPoolExecutor:
    return ProcessPoolExecutor(max_workers=workers)


def pins() -> dict:
    """The frozen v9.0, its model and this package. All must stay the same during a run."""
    model = output.RESULTS / "dev" / output.MODEL
    if not model.exists() or output.sha(model) != MODEL_SHA:
        raise SystemExit(f"Cần đúng {model} của máy chính. Chép cả thư mục dev sang, đừng học lại.")
    h = sha256()
    for path in sorted(Path(__file__).parent.glob("*.py")):
        h.update(path.name.encode() + path.read_bytes().replace(b"\r\n", b"\n"))
    return {"wide": h.hexdigest(), "v90": output.code_digest(), "model": MODEL_SHA}


def _file(folder: Path, i: int) -> Path:
    return folder / f"batch-{i:03}.npz"


def _save(folder: Path, i: int, got: dict) -> None:
    half = folder / "batch.part"
    with half.open("wb") as f:
        np.savez_compressed(f, **got)
    half.replace(_file(folder, i))


def _open(folder: Path) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    kept, now = folder / "pins.json", pins()
    if not kept.exists():
        output.write_json(kept, now)
    elif output.read_json(kept) != now:
        raise SystemExit(f"{folder} được chạy bằng mã khác. Đổi tên thư mục đó rồi chạy lại từ đầu.")


def _score(part: str, folder: Path, jobs: dict, workers: int, total: int) -> None:
    done = total - len(jobs)
    with pool(workers) as running:
        # The repeated external cases go first and alone: nothing new is scored on a machine that differs.
        if 0 in jobs:
            got = running.submit(score.batch, jobs[0]).result()
            if issues := protocol.differs(part, got):
                raise SystemExit("Máy này không ra lại số External, dừng:\n" + "\n".join(issues))
            _save(folder, 0, got)
            done += 1
            print(f"Lô kiểm máy khớp số External. Lô {done}/{total}", flush=True)
        futures = {running.submit(score.batch, job): i for i, job in jobs.items() if i}
        failed = None
        for future in as_completed(futures):
            if error := future.exception():
                failed = failed or error
                continue
            _save(folder, futures[future], future.result())
            done += 1
            print(f"Lô {done}/{total}", flush=True)
        if failed:  # every other batch is saved by now
            raise failed


def _loaded(folder: Path, numbers: Iterable[int]) -> list[dict]:
    out = []
    for i in numbers:
        with np.load(_file(folder, i)) as z:
            out.append({k: z[k] for k in z.files})
    return out


def run(part: str, events: Path, workers: int) -> Path:
    folder = RESULTS / part
    _open(folder)
    batches = cohort.batches(cohort.order(events), part)
    jobs = {i: (part, ids, events) for i, ids in enumerate(batches) if not _file(folder, i).exists()}
    if jobs:
        _score(part, folder, jobs, workers, len(batches))
    metrics = score.metrics(part, _loaded(folder, range(1, len(batches))), score.released()[0].broken)
    metrics["audit"] |= output.read_json(folder / "pins.json")
    output.write_json(folder / "metrics.json", metrics)
    out = folder / "REPORT.md"
    out.write_text(report.markdown(metrics), encoding="utf-8", newline="\n")
    return out


def main(argv: list | None = None) -> int:
    ap = argparse.ArgumentParser(
        prog="python -m wide", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("part", choices=tuple(cohort.SIZE))
    ap.add_argument("--events", type=Path, default=EVENTS, help="bpic2017_events.parquet")
    ap.add_argument("--workers", type=int, default=3, choices=range(1, 33), metavar="1-32")
    args = ap.parse_args(argv)
    if not args.events.exists():
        raise SystemExit(f"Không thấy {args.events}. Dùng --events <đường dẫn>.")
    print(f"Xong: {run(args.part, args.events, args.workers)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
