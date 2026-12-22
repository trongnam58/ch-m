"""python -m v89 dev|external|live|policy|approve|ask|audit|report|verify

dev       cross-fitted evaluation on the 125 dev cases; writes the release model. Offline.
external  owner run on other real cases with the frozen dev model. Offline, no D4.
live      owner run of the language model on its two jobs. Sends requests.
policy    propose roles from the dev log, as a file for an administrator to read and edit.
approve   record the administrator's approval of exactly that file.
ask       one question about one dev case, asked as one person.
audit     check the access log that `ask` writes.
report    re-render REPORT.md and the figure from metrics.json.
verify    check files against the manifest and the current code; print the code digest.
"""

import argparse
import json
import sys
from pathlib import Path

from v5.graph import key

from . import output

DESK = output.RESULTS / "desk"
# The working policy, a copy of every approved one, and the access log.
POLICY, APPROVED, LEDGER = DESK / "policy.json", DESK / "approved", DESK / "access.jsonl"


def _line(metrics: dict) -> str:
    from .protocol import NAMES, OURS, pct

    checks = metrics["preregistered"]["checks"]
    cells = [
        f"{NAMES[s]} {pct(r[OURS]['coverage'], 1)}/{pct(r[OURS]['risk'])}"
        for s, r in metrics["methods"].items()
    ]
    failed = [c["key"] for c in checks if not c["passed"]]
    return (
        f"v8.9 {metrics['audit']['split']}, phủ/sai: {'; '.join(cells)}. "
        f"Giả thuyết đạt {len(checks) - len(failed)}/{len(checks)}"
        + (f", không đạt: {', '.join(failed)}." if failed else ".")
    )


def _release():
    """The dev model, only while its files and the code behind it are unchanged."""
    from . import gate

    folder = output.RESULTS / "dev"
    if issues := output.problems(folder):
        raise SystemExit("Chạy `python -m v89 dev` trước:\n" + "\n".join(issues))
    return gate.load((folder / output.MODEL).read_text(encoding="utf-8"))


def dev(args) -> int:
    from . import evaluate, facts

    code = output.code_digest()
    metrics, model = evaluate.run(facts.dev(), args.workers)
    evaluate.frozen_check(metrics)
    out = args.out or output.RESULTS / "dev"
    output.save(metrics, out, code, model)
    print(_line(metrics), out / "REPORT.md", sep="\n")
    return 0


def external(args) -> int:
    from . import evaluate
    from . import external as cohort

    out = output.RESULTS / "external"
    if (out / "metrics.json").exists():
        raise SystemExit(f"{out} đã có kết quả. Lượt này chỉ chạy một lần; giữ kết quả đó.")
    code, release = output.code_digest(), _release()
    world, audit = cohort.load(args.events, args.public)
    metrics, _ = evaluate.run(world, args.workers, release)
    metrics["audit"]["cohort"] = audit
    output.save(metrics, out, code)
    print(_line(metrics), out / "REPORT.md", sep="\n")
    return 0


def _client(args):
    """None unless this command line confirms the outside service."""
    from . import llm

    if not args.confirm_external:
        return None
    return llm.Client(output.RESULTS / "live" / "cache", True, args.limit)


def live(args) -> int:
    from . import facts, service
    from . import live as measure

    client = _client(args)
    if client is None:
        raise SystemExit("Lệnh này gửi câu hỏi và dữ kiện đã lọc ra ngoài. Thêm --confirm-external.")
    world = facts.dev()
    desk = service.Desk(world.policy, facts.mined(world.clean), _release())
    reading = measure.reading(client)
    counts, samples = measure.wording(client, world, desk, args.texts)
    result = {"reading": reading, "wording": counts, "requests": client.used, "samples": samples}
    folder = args.out or output.RESULTS / "live"
    output.write_json(folder / "live.json", result)
    text = measure.report(result)
    (folder / "LIVE.md").write_text(text, encoding="utf-8", newline="\n")
    print(text)
    return 0


def _policy(path: Path):
    from . import rights

    if not path.exists():
        raise SystemExit("Chưa có chính sách. Chạy `python -m v89 policy`, đọc file, rồi `approve`.")
    return rights.load(json.loads(path.read_text(encoding="utf-8")))


def policy(args) -> int:
    from . import facts, rights

    if POLICY.exists():
        raise SystemExit(f"{POLICY} đã có. Sửa file đó hoặc tự xóa nếu muốn đề xuất lại.")
    DESK.mkdir(parents=True, exist_ok=True)
    output.write_json(POLICY, rights.dump(rights.propose(facts.dev().clean)))
    print(f"Đề xuất ở {POLICY}. Chưa cấp quyền cho ai. Đọc, sửa, rồi chạy `approve`.")
    return 0


def approve(args) -> int:
    from . import rights

    approved = rights.approve(_policy(POLICY))
    for role, types in sorted(approved.roles.items()):
        members = sum(r == role for r in approved.people.values())
        print(f"{role}: {members} người, xem {len(types)} loại: {', '.join(sorted(types))}")
    print(f"Kiểm toán: {sorted(approved.auditors) or 'chưa chỉ định'}. Thu hồi: {len(approved.revoked)}.")
    print(f"Được gửi dữ kiện đã lọc cho LLM bên ngoài: {'có' if approved.external else 'không'}.")
    APPROVED.mkdir(parents=True, exist_ok=True)
    output.write_json(APPROVED / f"{rights.version(approved)}.json", rights.dump(approved))
    output.write_json(POLICY, rights.dump(approved))
    print("Đã ghi phê duyệt cho đúng nội dung trên và lưu một bản để kiểm toán về sau.")
    return 0


def _ledger():
    from . import service

    try:
        return service.Ledger(LEDGER)
    except ValueError as e:
        raise SystemExit(f"Nhật ký truy cập {LEDGER} hỏng: {e}") from e


def ask(args) -> int:
    from . import facts, service

    if not (args.person and args.case and args.question):
        raise SystemExit("Cần --person, --case và --question.")
    world = facts.dev()
    desk = service.Desk(_policy(POLICY), facts.mined(world.clean), _release())
    session = service.Session(desk, world.clean, _ledger(), _client(args))
    # shortcut: the name on the command line is trusted; add a login before real use
    answer = session.ask(args.person, args.purpose, key(args.case), args.question)
    print("\n".join(answer["text"]))
    return 0


def audit(args) -> int:
    from . import facts, rights, service

    policies = {rights.version(p): p for p in map(_policy, APPROVED.glob("*.json"))}
    ledger = _ledger()
    lines = ledger.lines()
    found = service.audit(lines, policies, facts.dev().clean)
    summary = {"lines": len(lines), "newest_hash": ledger.last["hash"], **found}
    print(json.dumps(summary, ensure_ascii=False, indent=1))
    return 1 if any(found.values()) else 0


def report(args) -> int:
    output.render(args.out or output.RESULTS / "dev")
    return 0


def verify(args) -> int:
    folder = args.out or output.RESULTS / "dev"
    issues = output.problems(folder)
    print("\n".join(issues) if issues else f"OK {folder}")
    print("v8.9 code digest: " + output.code_digest())
    return 1 if issues else 0


MODES = (dev, external, live, policy, approve, ask, audit, report, verify)


def main(argv: list | None = None) -> int:
    from . import external as cohort
    from .live import WORDINGS

    ap = argparse.ArgumentParser(
        prog="python -m v89",
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
        allow_abbrev=False,
    )
    ap.add_argument("mode", choices=[f.__name__ for f in MODES])
    ap.add_argument("--out", type=Path)
    ap.add_argument("--workers", type=int, default=3)
    ap.add_argument("--events", type=Path, help="bpic2017_events.parquet, external only")
    ap.add_argument("--public", type=Path, default=output.ROOT / cohort.PUBLIC)
    ap.add_argument("--confirm-external", action="store_true", help="send requests to the LLM service")
    ap.add_argument("--limit", type=int, default=0, help="new requests at most")
    ap.add_argument("--texts", type=int, default=WORDINGS)
    ap.add_argument("--person")
    ap.add_argument("--purpose", choices=("handle", "audit"), default="handle")
    ap.add_argument("--case")
    ap.add_argument("--question")
    args = ap.parse_args(argv)
    if args.mode == "external" and (args.events is None or args.out):
        ap.error("external needs --events and always writes to its own folder")
    return {f.__name__: f for f in MODES}[args.mode](args)


if __name__ == "__main__":
    sys.exit(main())
