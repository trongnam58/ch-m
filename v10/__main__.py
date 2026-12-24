"""python -m v10 read|propose|why|find|study|law|next|answer|questions|habit|dev|chain|new

read       a law file (PDF, XHTML or FORMEX of the EU Publications Office) into DIR/law.json, offline
propose    norms of that law by sentence patterns, offline, and the form to fill in
why        from a rule or an exception back to the words of the law, the open points and the approval
find       provisions for a question, with their exceptions. English offline; any language with the model
study      owner run: the model drafts rules and readings for the clauses of a question, or --clause
law        offline: candidates of the saved draft as a form to fill in, and the graph
fields     which role may use, hear about and read each field; `fields approve` signs the file
cases      loans of another source (CSV or JSONL) into --data DIR; schema in v10/dataset.py
model      writes what v9.0 learned on dev, so that --data never opens the dev cases
policy     with --data: who may see which events there; `policy approve` signs the file
next       what one person should do next about one case
plan       the valid requests of one loan or of all (--batch), the most duties for their cost first
answer     settle one open question of policy, for all cases
questions  the open questions somebody has raised
habit      relearn the strongest baseline on dev
dev        measure the choice of next steps on the 125 dev cases
chain      all six parts in one line on dev, with simulated approvals
new        `dev` once, on 3,000 cases not used to build v10. Offline, D4 is never read

--data DIR  loans, rights, approvals, answers and the access log of one source, apart from every other
--law DIR  work with the law read into DIR, and keep its draft, form, graph and answers there
"""

import argparse
import hashlib
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from contextvars import ContextVar
from pathlib import Path

from lawkg import extract, review, source
from v90 import output
from v90.base import rights
from v90.core.graph import ACT, key

from . import RESULTS, VERSION, dataset, evidence, fields, files, find, importing, passages, store, study

HOME = Path(__file__).parent
DRAFT, FORM, GRAPH, ANSWERS, FIELDS, MODEL = (
    RESULTS / n
    for n in ("draft.json", "review.json", "graph.json", "answers.json", "fields.json", "model.json")
)
CALLS = 200


def code_digest() -> str:
    h = hashlib.sha256()
    for p in sorted([*HOME.glob("*.py"), *HOME.glob("*.json")]):
        h.update(p.name.encode() + p.read_bytes().replace(b"\r\n", b"\n"))
    return h.hexdigest()


def _client(args: argparse.Namespace):
    from v90.base.llm import Client, ServiceError

    if getattr(args, "replay_cache", None) is not None:
        if not args.replay_cache.is_dir():
            raise SystemExit("Thư mục cache để phát lại không tồn tại.")

        def offline(_body):
            raise ServiceError("Chỉ phát lại, không gửi yêu cầu ra ngoài.")

        class Replay(Client):
            def ask(self, body, secrets=frozenset()):
                try:
                    reply = super().ask(body, secrets)
                except (OSError, ValueError) as error:
                    raise ServiceError("Không đọc được phản hồi đã lưu.") from error
                if not isinstance(reply, dict) or "content" not in reply:
                    raise ServiceError("Phản hồi đã lưu thiếu content.")
                return reply

        return Replay(args.replay_cache, True, 0, send=offline)

    if not args.confirm_external:
        raise SystemExit(
            "Lệnh này gửi câu hỏi, văn bản luật và tên hoạt động ra ngoài. Thêm --confirm-external."
        )
    return Client(RESULTS / "cache", True, args.limit)


def _write(path: Path, data: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(data, ensure_ascii=False, indent=1)
    path.write_text(text + "\n", encoding="utf-8", newline="\n")


DATA: ContextVar[Path | None] = ContextVar("DATA", default=None)  # the folder of loans of another source


def _at(path: Path) -> Path:
    """The file of this name for the law that is open."""
    law = source.imported()
    return law.folder / path.name if law else path


def _own(path: Path) -> Path:
    """The same for what a person decides: approvals and answers given for one source of loans are none
    for another, so each folder of loans keeps its own."""
    law, data = source.imported(), DATA.get()
    if data is None:
        return _at(path)
    if not law:
        return data / path.name
    where = law.folder.resolve()  # two laws may lie in folders of one name
    return data / f"{where.name}-{key(str(where))[:8]}" / path.name


def _imported_draft() -> dict:
    """Only what was drafted for this law, and only the clauses whose text and ground still stand."""
    path = _at(DRAFT)
    if not path.is_file():
        raise SystemExit(f"{path} chưa có. Chạy `propose` hoặc `study` với --law trước.")

    def current(data: object) -> dict:
        state = _drafted(data)
        held, gone = importing.fresh(state["clauses"])
        if gone:
            print(f"Văn bản hoặc căn cứ đã đổi, cần soạn lại: {', '.join(gone)}")
        return state | {"clauses": extract.rechecked(held)}

    return files.load(path, current)


def _drafted(data: object) -> dict:
    """A saved draft: what it was made for, its clauses and the open points."""
    state = dict(files.mapping(data))
    files.entries(state["clauses"])
    files.mapping(state.get("open", {}))
    if not isinstance(state["source"], str):
        raise TypeError("source phải là chữ")
    return state


def _draft() -> dict:
    """The draft of this version, or the six clauses drafted for lawkg."""
    if source.imported():
        return _imported_draft()
    path = next((p for p in (DRAFT, review.RESULTS / "draft.json") if p.is_file()), None)
    if path is None:
        raise SystemExit("Chưa có bản nháp. Chạy `python -m v10 study --confirm-external` trước.")

    def current(data: object) -> dict:
        state = _drafted(data)
        if state["source"] != review.text_sha(source.POLICY):
            raise SystemExit("Văn bản luật đã đổi sau bản nháp. Soạn lại.")
        return state | {"clauses": extract.rechecked(state["clauses"])}

    return files.load(path, current)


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
    path = _own(FORM)
    if not path.is_file():
        return {}, store.verified(found, {})

    def signed(data: object) -> tuple[dict, dict]:
        form = dict(files.mapping(data))
        files.entries(form.get("items", {}), "decision")
        return form, store.verified(found, form)

    return files.load(path, signed)


def _confirmed() -> tuple[list, dict[str, list]]:
    """The same without what still waits: what may be used."""
    return _form()[:2]


def _form() -> tuple[list, dict[str, list], list]:
    """(the rules a person confirmed, clause -> the exceptions a person confirmed, the duties for which
    the form does not pick exactly one way to link them)"""
    state = _draft()
    clauses = state["clauses"]
    proposed = _proposed(state, clauses)
    found = study.candidates(clauses, proposed)
    form, signed = _signed(found)
    exceptions: dict[str, list] = {}
    for x in signed.values():
        if x["type"] == "exception":
            exceptions.setdefault(source.cite(x["clause"]), []).append(x)
    refused = store.decided(found, form, "không")
    begun = str(form.get("reviewer", "")).strip()  # an untouched form asks nobody anything
    waits = study.choices(clauses, signed, refused) if begun else []
    return study.checks(clauses, proposed, signed, refused), exceptions, waits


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
        if at := passages.place(p["unit"], passages.whole(p["unit"]), p["quote"]):
            print(f"  đoạn {at.id}" + (f", điểm {at.point}" if at.point else ""))
        for e in x["limits"]:
            print(f"  có thể loại trừ, {e['source']}, {e['kind']}: {e['quote'][:160]}")
        if x["unread"]:
            print(f"  dẫn tới khoản này, cần người đọc: {', '.join(x['unread'])}")
        for e in evidence.gather([p["unit"]]):
            if e.why != evidence.LIMIT:  # those are listed above, with their kind
                print(f"  căn cứ, {e.why}, {e.id}{e.point and ', điểm ' + e.point}: {e.words[:160]}")
        if x["needs"]:
            print(f"  dựa vào: {', '.join(x['needs'][:12])}")
    return 0


def study_(args: argparse.Namespace) -> int:
    from v90.base.llm import MODEL, ServiceError

    from . import assume

    client = _client(args)
    if args.replay_cache is not None:
        if args.law is None or args.data is not None:
            raise SystemExit("Phát lại cache cần --law trong thư mục riêng, không dùng --data.")
        if any(_at(p).exists() for p in (DRAFT, FORM, GRAPH, ANSWERS, FORM.with_name("waiting.json"))):
            raise SystemExit("Phát lại cần thư mục --law mới chỉ có law.json để bảo toàn kết quả cũ.")
    try:
        clauses = _clauses(args) or (importing.clauses() if source.imported() else list(study.cited()))
        if args.text:
            picks = find.choose(client, args.text)
            clauses = [p["unit"] for p in picks or () if not p["unit"].startswith("Annex")]
            if not clauses:
                raise SystemExit("Không tìm được khoản nào cho câu hỏi này.")
        drafted, opened = {}, {}
        # Spend the budget on coverage first. Optional interpretations must
        # never consume the last requests before the other clauses are read.
        clauses = list(dict.fromkeys(clauses))
        for c in clauses:
            drafted[c] = study.draft(client, [c])[c] | {"mark": study.law_mark(c)}
            print(f"{c}: {len(drafted[c]['norms'])} quy phạm", flush=True)
        for c, made in study.compiled(drafted).items():
            for rule in made:
                if args.symbolic_readings or not study.ask_readings(drafted[c], rule):
                    print(f"{rule.id}: giữ các cách hiểu symbolic để người duyệt đối chiếu.")
                    continue
                found = assume.propose(client, source.clause(c).text, rule)
                if found is not None:
                    fields = ("axis", "choice", "words", "why")
                    opened[rule.id] = [{k: getattr(v, k) for k in fields} for v in found]
    except ServiceError as error:
        if args.replay_cache is not None:
            raise SystemExit(f"Không thể phát lại từ cache ({error}). Chưa gửi yêu cầu mới.") from None
        raise SystemExit(f"Dừng: {error} Chạy lại để tiếp, câu đã nhận được giữ.") from None
    _keep(
        drafted,
        opened,
        clauses,
        {
            "model": MODEL,
            "question": args.text,
            "replayed": args.replay_cache is not None,
            "symbolic_readings": args.symbolic_readings,
        },
    )
    print(f"{client.used} lượt gọi mới.")
    return law(args)


def _text_id() -> str:
    """What a draft was made for. Of an imported law every clause carries a mark of its own."""
    return source.act() if source.imported() else review.text_sha(source.POLICY)


def _keep(drafted: dict, opened: dict, clauses: list[str], more: dict) -> None:
    """Saves the draft. Other clauses drafted before, for the same law, stay."""
    path = _at(DRAFT)
    before = files.load(path, _drafted) if path.is_file() else {}
    if before.get("source") == _text_id():
        drafted = before["clauses"] | drafted
        opened = {k: v for k, v in before["open"].items() if k.split(".N")[0] not in clauses} | opened
    state = {"version": VERSION, "source": _text_id(), "edition": source.edition()}
    _write(path, state | more | {"clauses": drafted, "open": opened})


def _clauses(args: argparse.Namespace) -> list[str]:
    known = [u for u in source.texts() if not u.startswith("Annex")]
    if odd := [c for c in args.clause or () if c not in known]:
        raise SystemExit(f"--clause: văn bản này không có {', '.join(odd)}.")
    return args.clause or []


def read(args: argparse.Namespace) -> int:
    if not (args.text and args.law):
        raise SystemExit("Cần tệp luật và --law <thư mục>: python -m v10 read luat.pdf --law thu-muc")
    path = Path(args.text)
    if not path.is_file():
        raise SystemExit(f"Không thấy tệp {path}.")
    try:
        made = importing.read(path.read_bytes(), args.sha256)
    except (ValueError, OSError, SyntaxError) as error:
        raise SystemExit(f"Không đọc được {path}: {error}") from None
    _checked_law(args.law)  # the edition already there is read before it is moved aside
    print(importing.save(made, args.law))
    print("\n".join(importing.summary(made)))
    return 0


def propose(args: argparse.Namespace) -> int:
    from lawkg import propose as patterns

    if not source.imported():
        raise SystemExit("Lệnh này cần --law <thư mục> đã đọc bằng `read`.")
    try:
        rows = patterns.table(args.links) if args.links else []
    except (ValueError, KeyError, TypeError, AttributeError, OSError) as error:
        raise SystemExit(f"Không dùng được bảng nối: {error}") from None
    names = _clauses(args) or importing.clauses()
    drafted = importing.proposed(names, rows)
    _keep(drafted, {}, names, {"model": patterns.BY, "question": ""})
    print(f"{sum(len(d['norms']) for d in drafted.values())} quy phạm từ {len(names)} khoản, {patterns.BY}.")
    return law(args)


def why(args: argparse.Namespace) -> int:
    state = _draft()
    found = study.candidates(state["clauses"], _proposed(state, state["clauses"]))
    print("\n".join(importing.why(args.text, found, *_signed(found))))
    return 0


def law(args: argparse.Namespace) -> int:
    state = _draft()
    clauses = state["clauses"]
    found = study.candidates(clauses, _proposed(state, clauses))
    old, signed = _signed(found)
    _write(_own(FORM), store.form(found, old))
    whole, waits = study.build(clauses, found, signed), study.waiting(clauses)
    _answers()  # retires the answers of what the form no longer accepts
    _write(_own(GRAPH), {"candidate": whole.to_dict(), "verified": study.trusted(whole).to_dict()})
    _write(_own(FORM).with_name("waiting.json"), waits)
    kinds = {k: sum(x["type"] == k for x in found.values()) for k in ("exception", "rule", "reading")}
    print(
        f"{kinds['exception']} chỗ có thể loại trừ, {kinds['rule']} quy tắc, {kinds['reading']} cách hiểu khác."
    )
    print(
        f"Trong đó {sum(x.get('link') == study.HAND for x in found.values())} quy tắc nối bằng tay, không phải máy soạn."
    )
    print(
        f"Đã duyệt {len(signed)}/{len(found)}. Điền {_own(FORM)}: tên người duyệt, rồi có hoặc không cho từng mục."
    )
    for c in study.choices(clauses, signed, store.decided(found, old, "không")):
        print(f"{c.id}: {c.ask}")
    print(f"{len(waits)} quy phạm chưa thành quy tắc, lý do ghi trong waiting.json cùng thư mục.")
    return 0


def _answers():
    """The six questions written by hand, and one for each open reading of a confirmed rule."""
    from openlaw import questions

    from . import lawcheck

    drafted = _at(DRAFT).is_file() or not source.imported() and (review.RESULTS / "draft.json").is_file()
    book = questions.load() | (lawcheck.book(_confirmed()[0]) if drafted else {})
    answers = store.Answers(_own(ANSWERS), book, _text_id())
    answers.retire()  # so that approving a reading again later does not revive an old answer
    return answers


def _settled(given: list[str], exceptions: dict[str, list]) -> dict[str, str]:
    """code of a confirmed exception -> does it take this loan out of the clause, as the person says"""
    from . import desk, scope

    says, known = ({"trong": scope.CLEAR, "ngoài": scope.APPLIES}, set(desk.codes_of(exceptions).values()))
    pairs = [x.rpartition("=") for x in given]
    if odd := [n + e + s for n, e, s in pairs if n not in known or s not in says]:
        raise SystemExit(
            f"--scope nhận mã=trong hoặc mã=ngoài, với mã của một ngoại lệ đã duyệt: {', '.join(odd)}"
        )
    if len({n for n, _, _ in pairs}) < len({(n, s) for n, _, s in pairs}):
        raise SystemExit("--scope: một ngoại lệ được ghi hai cách trái nhau.")
    return {n: says[s] for n, _, s in pairs}


def _access():
    """The policy on events: of v9.0 for dev, or the one in the folder of the loans."""
    from v90 import __main__ as v90

    if DATA.get() is None:
        return v90._policy(v90.POLICY)
    path = DATA.get() / "policy.json"
    if not path.is_file():
        raise SystemExit(
            f"{path} chưa có chính sách. Chạy `python -m v10 policy --data ...`, đọc, rồi `policy approve`."
        )
    return files.load(path, rights.load)


def policy(args: argparse.Namespace) -> int:
    """For loans of another source only. What people did there is a proposal and grants nothing."""
    if DATA.get() is None:
        raise SystemExit("Lệnh này cần --data. Chính sách của dev nằm ở `python -m v90 policy`.")
    path = DATA.get() / "policy.json"
    if args.text == "approve":
        _write(path, rights.dump(rights.approve(_access())))
        print(f"Đã duyệt {path}.")
        return 0
    if path.is_file():
        raise SystemExit(f"{path} đã có. Sửa file đó, rồi chạy `policy approve`.")
    _write(path, rights.dump(rights.propose(_loans()["cases"], minimum=1)))
    print(f"Đề xuất ở {path}. Chưa cấp quyền cho ai.")
    return 0


def _loans() -> dict:
    try:
        return dataset.load(DATA.get())
    except ValueError as error:
        raise SystemExit(str(error)) from None


def cases_(args: argparse.Namespace) -> int:
    if not (args.text and args.data and args.source):
        raise SystemExit("Cần tệp hồ sơ, --data <thư mục> và --source <tên nguồn>.")
    names = files.load(args.map, _names) if args.map else {}
    try:
        made = dataset.read(Path(args.text), args.source, names)
        print(dataset.save(made, args.data))
        known = (
            dataset.load_model(MODEL)[0].vocabulary
            if MODEL.is_file()
            else frozenset(r[ACT] for rs in made["cases"].values() for r in rs)
        )
    except (ValueError, OSError) as error:
        raise SystemExit(f"Không nhập được {args.text}: {error}") from None
    print("\n".join(dataset.summary(made, known)))
    return 0


def _names(data: object) -> dict:
    """The map of columns: {theirs: ours}."""
    if not all(isinstance(v, str) for v in files.mapping(data).values()):
        raise ValueError("mỗi cột nối với một tên cột")
    return dict(data)


def model(args: argparse.Namespace) -> int:
    from v90 import facts, repair
    from v90.base import facts as facts89

    clean = facts.dev().base.clean
    dataset.save_model(MODEL, facts89.mined(clean), repair.mine(clean.values()), f"dev, {len(clean)} hồ sơ")
    print(f"{MODEL}: các mẫu v9.0 học từ {len(clean)} hồ sơ dev. Hồ sơ nguồn khác không làm đổi file này.")
    return 0


def _opened(checks: list, exceptions: dict, waits: list) -> tuple:
    """(desk, cases, ledger, how a case is named) for dev, or for the loans of --data. Dev is not opened
    for the second."""
    from openlaw import questions
    from v90 import __main__ as v90
    from v90 import facts
    from v90.base import service
    from v90.core.graph import key

    from . import cases, desk

    rest = questions.load(), checks, exceptions, waits
    if DATA.get() is None:
        world = facts.dev()
        d = desk.desk(world, _access(), cases.release(), *rest, _grants())
        return d, world.base.clean, v90._ledger(), key
    loans = _loans()
    try:
        learned = dataset.load_model(MODEL)
    except ValueError as error:
        raise SystemExit(str(error)) from None
    d = desk.Desk(_access(), *learned, cases.release(), *rest, _grants())
    log = DATA.get() / "access.jsonl"
    try:
        ledger = service.Ledger(log)
        ledger.last["hash"], ledger.last["time"]  # `add` reads both of the last line
    except (OSError, ValueError, TypeError, KeyError) as error:
        raise SystemExit(f"{log}: nhật ký truy cập hỏng, không ghi thêm được: {error}") from None
    return d, loans["cases"], ledger, str


def _grants() -> fields.Grants:
    path = _fields()
    if not path.is_file():
        raise SystemExit(
            "Chưa có quyền theo trường. Chạy `python -m v10 fields`, đọc, sửa, rồi `fields approve`."
        )
    return files.load(path, fields.load)


def _fields() -> Path:
    return DATA.get() / FIELDS.name if DATA.get() else FIELDS


def fields_(args: argparse.Namespace) -> int:
    """`fields` writes a proposal that grants nothing. `fields approve` signs the file as it stands."""
    path = _fields()
    if args.text == "approve":
        _write(path, fields.dump(fields.approve(_grants())))
        print(f"Đã duyệt {path}. Sửa file sau lúc này thì phải duyệt lại.")
        return 0
    if path.is_file():
        raise SystemExit(f"{path} đã có. Sửa file đó, rồi chạy `fields approve`.")
    _write(path, fields.dump(fields.propose(_access())))
    print(f"Đề xuất ở {path}. Chưa cấp quyền cho ai. Không trường nào được xem giá trị gốc.")
    return 0


def next_(args: argparse.Namespace) -> int:
    from . import desk, explain

    if not (args.person and args.case):
        raise SystemExit("Cần --person và --case.")
    checks, exceptions, waits = _form()
    d, loans, ledger, name = _opened(checks, exceptions, waits)
    if args.rule and args.rule not in desk.names(d):
        raise SystemExit(f"Không có kiểm tra {args.rule}. Chọn trong: {', '.join(desk.names(d))}")
    known = {*desk.names(d), *(c.rule.id for c in checks)} | d.policy.vocabulary
    if odd := [x for x in args.have if x not in known]:
        raise SystemExit(f"--have nhận mã kiểm tra, mã quy tắc hoặc tên hoạt động: {', '.join(odd)}")
    # shortcut: as in v9.0, the name on the command line is trusted
    who, settled = ((args.person, args.purpose, name(args.case)), _settled(args.scope, exceptions))
    answers = _answers()
    lines = desk.ask(d, loans, ledger, answers, *who, args.rule, args.have, settled)
    if args.explain:
        codes = [args.rule] if args.rule else desk.names(d)
        lines += explain.say(d, loans, who, codes, answers.current(), args.have, settled)
    print("\n".join(lines))
    return 0


def plan_(args: argparse.Namespace) -> int:
    """What to ask for next over the loans this person may work on, and why. It asks nobody."""
    from . import choose, desk, plan, session

    if not args.person or bool(args.case) == args.batch:
        raise SystemExit("Cần --person, và --case <mã> hoặc --batch.")
    if args.batch and (args.have or args.scope):
        raise SystemExit("--have và --scope là của một hồ sơ, không dùng với --batch.")
    if not args.budget >= 0:  # neither a negative one nor "nan"
        raise SystemExit("--budget phải là số từ 0 trở lên.")
    prices = files.load(args.costs, choose.costs) if args.costs else choose.costs({})
    checks, exceptions, waits = _form()
    d, loans, ledger, name = _opened(checks, exceptions, waits)
    if args.rule and args.rule not in desk.names(d):
        raise SystemExit(f"Không có kiểm tra {args.rule}. Chọn trong: {', '.join(desk.names(d))}")
    if odd := prices.weights.keys() - set(desk.names(d)):
        raise SystemExit(f"{args.costs}: weights có kiểm tra không tồn tại: {', '.join(sorted(odd))}")
    names = list(loans) if args.batch else [name(args.case)]
    known = choose.Known(held=frozenset(args.have), scope=_settled(args.scope, exceptions))
    setting = session.Setting(
        lambda: d, _answers(), args.person, args.purpose, session.nobody, args.budget, prices,
        codes=[args.rule] if args.rule else None,
    )  # fmt: skip
    text = plan.lines(setting, loans, names, known, ledger)
    print("\n".join(text))
    if args.out:
        if args.out.exists():
            raise SystemExit(f"{args.out} đã có. Mỗi lần ghi vào một tệp mới.")
        try:
            args.out.write_text("\n".join(text) + "\n", encoding="utf-8", newline="\n")
        except OSError as error:
            raise SystemExit(f"Không ghi được {args.out}: {error}") from None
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


def chain(args: argparse.Namespace) -> int:
    from . import chain as whole

    state, (world, learned) = _draft(), _dev()
    clauses = state["clauses"]
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        result = whole.measure(world, learned, clauses, _proposed(state, clauses), pool)
    _write(RESULTS / "chain" / "metrics.json", result | {"audit": _audit(), "draft": state.get("version")})
    text = whole.markdown(result)
    (RESULTS / "chain" / "REPORT.md").write_text(text, encoding="utf-8", newline="\n")
    print(text)
    return 0


def new(args: argparse.Namespace) -> int:
    from collections import Counter

    import numpy as np

    from . import cases, trial

    # The run belongs to v10.0 and is kept in the folder of that version. No later version repeats it.
    if any((r / "new" / "metrics.json").exists() for r in (RESULTS, RESULTS.with_name("v10"))):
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


MODES = {
    f.__name__.strip("_"): f
    for f in (
        read,
        propose,
        why,
        find_,
        study_,
        law,
        cases_,
        model,
        policy,
        fields_,
        next_,
        plan_,
        answer,
        questions,
        habit,
        dev,
        chain,
        new,
    )
}
OLD_LAW_ONLY = ("habit", "dev", "chain", "new")  # they measure the controls of v9.0


def main(argv: list[str] | None = None) -> int:
    from .cases import EVENTS

    ap = argparse.ArgumentParser(
        prog="python -m v10",
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    ap.add_argument("mode", choices=MODES)
    ap.add_argument(
        "text",
        nargs="?",
        default="",
        help="the question, its code for `answer`, a file for `read`, a rule for `why`",
    )
    ap.add_argument("--law", type=Path, help="the folder of a law read with `read`")
    ap.add_argument(
        "--batch",
        action="store_true",
        help="for `plan`: every loan this person may work on",
    )
    ap.add_argument(
        "--costs",
        type=Path,
        help="for `plan`: JSON of assumed costs; without it each part costs 1",
    )
    ap.add_argument(
        "--budget",
        type=float,
        default=float("inf"),
        help="for `plan`, in the unit of the costs",
    )
    ap.add_argument("--out", type=Path, help="for `plan`: also write the text to this new file")
    ap.add_argument(
        "--data",
        type=Path,
        help="the folder of loans taken in with `cases`; without it, dev",
    )
    ap.add_argument("--source", help="for `cases`: the name of the source of these loans")
    ap.add_argument(
        "--map",
        type=Path,
        help="for `cases`: JSON that joins their column names to ours",
    )
    ap.add_argument("--sha256", help="of a law file that is not in lawkg/readers/sources.json")
    ap.add_argument(
        "--links",
        type=Path,
        help="table that joins events of a law to activities of the log",
    )
    service = ap.add_mutually_exclusive_group()
    service.add_argument("--confirm-external", action="store_true")
    service.add_argument(
        "--replay-cache",
        type=Path,
        help="study: exact saved replies only, no API calls",
    )
    ap.add_argument(
        "--symbolic-readings",
        action="store_true",
        help="study: keep all local variants without asking the model to rank them",
    )
    ap.add_argument("--limit", type=int, default=CALLS, help="new requests at most")
    ap.add_argument("--top", type=int, default=5)
    ap.add_argument("--clause", action="append")
    ap.add_argument("--person")
    ap.add_argument("--purpose", choices=("handle", "audit"), default="handle")
    ap.add_argument("--case")
    ap.add_argument("--rule", help="R01 to R22, or a confirmed rule such as Art8(1).N1.Q1")
    ap.add_argument(
        "--have",
        action="append",
        default=[],
        help="a check or a confirmed rule whose document was seen, or an activity whose missing record was looked for",
    )
    ap.add_argument(
        "--scope",
        action="append",
        default=[],
        help='a confirmed exception somebody has looked into: "Art2(2)(c)=trong", or "=ngoài" the clause',
    )
    ap.add_argument(
        "--explain",
        action="store_true",
        help="what each result rests on and what is in its way",
    )
    ap.add_argument("--say", choices=("có", "không"))
    ap.add_argument("--workers", type=int, default=3)
    ap.add_argument("--events", type=Path, default=EVENTS)
    args = ap.parse_args(argv)
    if args.mode != "study" and (args.symbolic_readings or args.replay_cache is not None):
        ap.error("--replay-cache và --symbolic-readings chỉ áp dụng cho study")
    if args.data and args.mode in OLD_LAW_ONLY:
        raise SystemExit(f"`{args.mode}` đo trên dữ liệu của dự án, không dùng với --data.")
    token = DATA.set(args.data)
    try:
        return _run(args)
    except files.Broken as error:
        raise SystemExit(str(error)) from None
    finally:
        DATA.reset(token)


def _checked_law(folder: Path) -> None:
    path = folder / importing.LAW
    if path.is_file():
        files.load(
            path, lambda d: (files.mapping(d["document"])["sha256"], list(d["nodes"]), list(d["edges"]))
        )


def _run(args: argparse.Namespace) -> int:
    if args.law is None or args.mode == "read":
        return MODES[args.mode](args)
    if args.mode in OLD_LAW_ONLY:
        raise SystemExit(f"`{args.mode}` đo trên luật của v9.0, không dùng với --law.")
    _checked_law(args.law)
    with source.using(importing.load(args.law)):
        return MODES[args.mode](args)


if __name__ == "__main__":
    sys.exit(main())
