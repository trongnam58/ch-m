"""python -m v10 find|study|law|next|answer|questions|habit|dev|new

find       provisions for a question, with their exceptions. English offline; any language with the model
study      owner run: the model drafts rules and readings for the clauses of a question, or --clause
law        offline: candidates of the saved draft as a form to fill in, and the graph
next       what one person should do next about one dev case
answer     settle one open question of policy, for all cases
questions  the open questions somebody has raised
habit      relearn the strongest baseline on dev
dev        measure the choice of next steps on the 125 dev cases
new        the same, once, on 3,000 cases not used to build v10. Offline, D4 is never read
"""

import argparse
import hashlib
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from lawkg import extract, review, source
from v90 import output

from . import RESULTS, VERSION, find, store, study

HOME = Path(__file__).parent
DRAFT, FORM, GRAPH, ANSWERS = (
    RESULTS / n for n in ("draft.json", "review.json", "graph.json", "answers.json")
)
CALLS = 200


def code_digest() -> str:
    h = hashlib.sha256()
    for p in sorted([*HOME.glob("*.py"), *HOME.glob("*.json")]):
        h.update(p.name.encode() + p.read_bytes().replace(b"\r\n", b"\n"))
    return h.hexdigest()


def _client(args: argparse.Namespace):
    from v90.base.llm import Client

    if not args.confirm_external:
        raise SystemExit(
            "Lệnh này gửi câu hỏi, văn bản luật và tên hoạt động ra ngoài. Thêm --confirm-external."
        )
    return Client(RESULTS / "cache", True, args.limit)


def _write(path: Path, data: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(data, ensure_ascii=False, indent=1)
    path.write_text(text + "\n", encoding="utf-8", newline="\n")


def _draft() -> dict:
    """The draft of this version, or the six clauses drafted for lawkg."""
    path = next((p for p in (DRAFT, review.RESULTS / "draft.json") if p.is_file()), None)
    if path is None:
        raise SystemExit("Chưa có bản nháp. Chạy `python -m v10 study --confirm-external` trước.")
    state = json.loads(path.read_text(encoding="utf-8"))
    if state["source"] != review.text_sha(source.POLICY):
        raise SystemExit("Văn bản luật đã đổi sau bản nháp. Soạn lại.")
    return state | {"clauses": extract.rechecked(state["clauses"])}


def _proposed(state: dict, clauses: dict) -> dict:
    """The model's own list of open points, matched again to the rules of today."""
    from . import assume

    out = {}
    for made in study.compiled(clauses).values():
        for rule in made:
            kept = state.get("open", {}).get(rule.id)
            if kept is not None:
                known = {(v.axis, v.choice): v for v in assume.variants(rule)}
                out[rule.id] = [
                    known[x["axis"], x["choice"]]._replace(words=x["words"], why=x["why"])
                    for x in kept
                    if (x["axis"], x["choice"]) in known
                ]
    return out


def _signed(found: dict) -> tuple[dict, dict]:
    form = json.loads(FORM.read_text(encoding="utf-8")) if FORM.is_file() else {}
    return form, store.verified(found, form)


def find_(args: argparse.Namespace) -> int:
    if not args.text:
        raise SystemExit("Cần một câu hỏi.")
    if args.confirm_external:
        picks = find.choose(_client(args), args.text)
        if picks is None:
            raise SystemExit("Mô hình không trả lời được đúng mẫu.")
    else:
        picks = [{"unit": u, "role": "", "quote": ""} for u in find.rank(args.text)[: args.top]]
    if not picks:
        print("Không thấy khoản nào. Không dùng mô hình thì chỉ tìm được bằng tiếng Anh.")
        return 0
    packs = find.pack([p["unit"] for p in picks])
    for p in picks:
        x = packs[p["unit"]]
        print(f"{p['unit']} {p['role']} {p['quote']}".rstrip())
        for e in x["limits"]:
            print(f"  có thể loại trừ, {e['source']}, {e['kind']}: {e['quote'][:160]}")
        if x["unread"]:
            print(f"  dẫn tới khoản này, cần người đọc: {', '.join(x['unread'])}")
        if x["needs"]:
            print(f"  dựa vào: {', '.join(x['needs'][:12])}")
    return 0


def study_(args: argparse.Namespace) -> int:
    from v90.base.llm import MODEL, ServiceError

    from . import assume

    client = _client(args)
    try:
        clauses = args.clause or list(study.cited())
        if args.text:
            picks = find.choose(client, args.text)
            clauses = [p["unit"] for p in picks or () if not p["unit"].startswith("Annex")]
            if not clauses:
                raise SystemExit("Không tìm được khoản nào cho câu hỏi này.")
        drafted, opened = {}, {}
        for c in clauses:
            drafted |= study.draft(client, [c])
            for rule in study.compiled({c: drafted[c]})[c]:
                found = assume.propose(client, source.clause(c).text, rule)
                if found is not None:
                    fields = ("axis", "choice", "words", "why")
                    opened[rule.id] = [{k: getattr(v, k) for k in fields} for v in found]
            print(f"{c}: {len(drafted[c]['norms'])} quy phạm", flush=True)
    except ServiceError as error:
        raise SystemExit(f"Dừng: {error} Chạy lại để tiếp, câu đã nhận được giữ.") from None
    text = review.text_sha(source.POLICY)
    before = json.loads(DRAFT.read_text(encoding="utf-8")) if DRAFT.is_file() else {}
    if before.get("source") == text:  # other clauses drafted before stay
        drafted = before["clauses"] | drafted
        opened = {k: v for k, v in before["open"].items() if k.split(".N")[0] not in clauses} | opened
    state = {"version": VERSION, "model": MODEL, "source": text}
    _write(DRAFT, state | {"question": args.text, "clauses": drafted, "open": opened})
    print(f"{client.used} lượt gọi mới.")
    return law(args)


def law(args: argparse.Namespace) -> int:
    state = _draft()
    clauses = state["clauses"]
    found = study.candidates(clauses, _proposed(state, clauses))
    old, signed = _signed(found)
    _write(FORM, store.form(found, old))
    whole = study.build(clauses, found, signed)
    _write(GRAPH, {"candidate": whole.to_dict(), "verified": study.trusted(whole).to_dict()})
    kinds = {k: sum(x["type"] == k for x in found.values()) for k in ("exception", "rule", "reading")}
    print(
        f"{kinds['exception']} chỗ có thể loại trừ, {kinds['rule']} quy tắc, {kinds['reading']} cách hiểu khác."
    )
    print(
        f"Đã duyệt {len(signed)}/{len(found)}. Điền {FORM}: tên người duyệt, rồi có hoặc không cho từng mục."
    )
    return 0


def _answers():
    from openlaw import questions

    return store.Answers(ANSWERS, questions.load(), review.text_sha(source.POLICY))


def next_(args: argparse.Namespace) -> int:
    from openlaw import questions
    from v90 import __main__ as v90
    from v90 import facts
    from v90.core.graph import key

    from . import cases, desk

    if not (args.person and args.case):
        raise SystemExit("Cần --person và --case.")
    state = _draft()
    clauses = state["clauses"]
    _, signed = _signed(study.candidates(clauses, _proposed(state, clauses)))
    exceptions: dict[str, list] = {}
    for x in signed.values():
        if x["type"] == "exception":
            exceptions.setdefault(x["clause"], []).append(x)
    world = facts.dev()
    d = desk.desk(
        world,
        v90._policy(v90.POLICY),
        cases.release(),
        questions.load(),
        study.documents(clauses, signed),
        exceptions,
    )
    # shortcut: as in v9.0, the name on the command line is trusted
    lines = desk.ask(
        d,
        world.base.clean,
        v90._ledger(),
        _answers(),
        args.person,
        args.purpose,
        key(args.case),
        args.rule,
        args.have,
    )
    print("\n".join(lines))
    return 0


def answer(args: argparse.Namespace) -> int:
    if not (args.text and args.say and args.person):
        raise SystemExit(
            'Cần mã câu hỏi, --say có hoặc không, và --person: python -m v10 answer Q1 --say có --person "..."'
        )
    try:
        _answers().settle(args.text, args.say, args.person)
    except ValueError as error:
        raise SystemExit(str(error)) from None
    print(f"Đã ghi. Câu {args.text} không được hỏi lại, trừ khi câu hỏi hoặc văn bản luật đổi.")
    return 0


def questions(args: argparse.Namespace) -> int:
    answers = _answers()
    for name in answers.waiting():
        print(f"{name}: {answers.book[name].ask}")
    if not answers.waiting():
        print("Không có câu nào đang chờ.")
    return 0


def _dev() -> tuple:
    from openlaw import __main__ as openlaw
    from openlaw import gates
    from v90 import facts

    world = facts.dev()
    return world, gates.folds(world, openlaw._release(), openlaw.RESULTS / "gates.json", 2)


def habit(args: argparse.Namespace) -> int:
    from . import trial

    world, learned = _dev()
    _write(trial.HABIT, trial.habits(world, learned, args.workers))
    print(trial.HABIT)
    return 0


def _finish(split: str, table, lost, audit: dict) -> int:
    from . import protocol, report, trial

    result = trial.summary(table, lost) | {"split": split, "audit": audit}
    result |= {"checks": protocol.judge(result)}
    _write(RESULTS / split / "metrics.json", result)
    text = report.markdown(result)
    (RESULTS / split / "REPORT.md").write_text(text, encoding="utf-8", newline="\n")
    print(text)
    return 0


def _audit() -> dict:
    from openlaw.__main__ import code_digest as openlaw

    return {"v10": code_digest(), "v90": output.code_digest(), "openlaw": openlaw(), "version": VERSION}


def dev(args: argparse.Namespace) -> int:
    from . import trial

    audit, (world, learned) = _audit(), _dev()
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        table, lost = trial.count(world, learned, pool)
    return _finish("dev", table, lost, audit)


def new(args: argparse.Namespace) -> int:
    from collections import Counter

    import numpy as np

    from . import cases, trial

    if (RESULTS / "new" / "metrics.json").exists():
        raise SystemExit("Lượt này đã chạy. Chỉ chạy một lần; giữ kết quả đó.")
    tried, audit = RESULTS / "dev" / "metrics.json", _audit()
    if not tried.exists() or output.read_json(tried)["audit"] != audit:
        raise SystemExit("Mã này chưa chạy trên dev. Chạy `python -m v10 dev` trước.")
    gate, (chosen, worlds) = cases.release(), cases.new(args.events)
    tables, lost = [], Counter()
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        for i, world in enumerate(worlds, 1):
            table, more = trial.count(world, [gate], pool)
            tables.append(table)
            lost.update(more)
            print(f"Lô {i}/{cases.NEW // cases.BATCH}", flush=True)
    return _finish("new", np.concatenate(tables), lost, audit | {"cases": chosen})


MODES = {f.__name__.strip("_"): f for f in (find_, study_, law, next_, answer, questions, habit, dev, new)}


def main(argv: list[str] | None = None) -> int:
    from .cases import EVENTS

    ap = argparse.ArgumentParser(
        prog="python -m v10", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("mode", choices=MODES)
    ap.add_argument("text", nargs="?", default="", help="the question, or its code for `answer`")
    ap.add_argument("--confirm-external", action="store_true")
    ap.add_argument("--limit", type=int, default=CALLS, help="new requests at most")
    ap.add_argument("--top", type=int, default=5)
    ap.add_argument(
        "--clause", action="append", choices=[u for u in study.references.texts() if "Annex" not in u]
    )
    ap.add_argument("--person")
    ap.add_argument("--purpose", choices=("handle", "audit"), default="handle")
    ap.add_argument("--case")
    ap.add_argument("--rule", choices=[f"R{i:02}" for i in range(1, 23) if i != 6])
    ap.add_argument(
        "--have", action="append", default=[], help="a rule whose document is already in the file"
    )
    ap.add_argument("--say", choices=("có", "không"))
    ap.add_argument("--workers", type=int, default=3)
    ap.add_argument("--events", type=Path, default=EVENTS)
    args = ap.parse_args(argv)
    return MODES[args.mode](args)


if __name__ == "__main__":
    sys.exit(main())
