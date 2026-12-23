"""python -m lawkg draft|show|join|approve|check

draft    owner run: the model reads the six clauses. Sends law text only, never case data.
show     rebuild REVIEW.md and graph.json from the saved draft, offline
join     the questions the draft puts to the rules of v9.0, and which handwritten one each equals
approve  record the decisions a person wrote in review.json
check    run the approved readings, and only those, on the 125 dev cases
"""

import argparse
import json
import sys

from . import VERSION, extract, review, source

DRAFT, FORM, APPROVED = "draft.json", "review.json", "approved.json"


def _write(name: str, data: object) -> None:
    review.RESULTS.mkdir(parents=True, exist_ok=True)
    text = json.dumps(data, ensure_ascii=False, indent=1)
    (review.RESULTS / name).write_text(text, encoding="utf-8", newline="\n")


def _read(name: str, hint: str) -> dict:
    path = review.RESULTS / name
    if not path.is_file():
        raise SystemExit(f"Chưa có {path}. {hint}")
    return json.loads(path.read_text(encoding="utf-8"))


def _draft() -> tuple[dict, str]:
    state = _read(DRAFT, "Chạy `python -m lawkg draft --confirm-external` trước.")
    if state["source"] != review.text_sha(source.POLICY):
        raise SystemExit("Văn bản luật đã đổi sau bản nháp. Soạn lại.")
    return state | {"clauses": extract.rechecked(state["clauses"])}, review.text_sha(review.RESULTS / DRAFT)


def _logs() -> list:
    from v90.base import facts

    return [rows for _, rows in sorted(facts.dev().clean.items())]


def show(args: argparse.Namespace) -> int:
    from . import graph

    state, sha = _draft()
    text = review.markdown(state, _logs())
    (review.RESULTS / "REVIEW.md").write_text(text, encoding="utf-8", newline="\n")
    _write("graph.json", graph.build(state["clauses"]).to_dict())
    if not (review.RESULTS / FORM).exists():
        _write(FORM, review.blank(state, sha))
    elif _read(FORM, "")["draft"] != sha:
        raise SystemExit(f"{FORM} thuộc bản nháp cũ và được giữ nguyên. Cất nó đi rồi chạy `show` lại.")
    print(f"Đọc {review.RESULTS / 'REVIEW.md'}, điền {FORM}, rồi chạy `approve`.")
    return 0


def draft(args: argparse.Namespace) -> int:
    from v90.base.llm import MODEL, Client, ServiceError

    if not args.confirm_external:
        raise SystemExit("Lệnh này gửi văn bản luật và tên hoạt động ra ngoài. Thêm --confirm-external.")
    client = Client(review.RESULTS / "cache", True, args.limit)
    clauses = {}
    for name in source.CLAUSES:
        try:
            clauses[name] = extract.draft(client, name)
        except ServiceError as e:
            raise SystemExit(
                f"Dừng ở {name}: {e} Câu trả lời đã nhận vẫn được lưu; chạy lại để tiếp."
            ) from None
        print(
            f"{name}: {len(clauses[name]['norms'])} quy phạm, {clauses[name]['tries']} lượt soạn", flush=True
        )
    _write(
        DRAFT,
        {"version": VERSION, "model": MODEL, "source": review.text_sha(source.POLICY), "clauses": clauses},
    )
    print(f"{client.used} lượt gọi mới.")
    return show(args)


def join(args: argparse.Namespace) -> int:
    from . import join as bridge

    state, _ = _draft()
    found = bridge.questions_for(state["clauses"])
    if not found:
        raise SystemExit("Không quy phạm nào của bản nháp đặt câu hỏi cho quy tắc của v9.0.")
    for q in found:
        print("\n".join(f"{step}: {text}" for step, text in bridge.trace(state["clauses"], q)))
        if not bridge.supported(q):
            print("openlaw chưa đọc loại hoạt động này, nên câu hỏi chỉ được in ra.\n")
        elif same := bridge.handwritten(q):
            print(f"Trùng với câu {same} viết tay, xét riêng {q.rule}.\n")
        else:
            print("Câu hỏi mới, chưa có trong openlaw. Cần người duyệt trước khi dùng.\n")
    return 0


def approve(args: argparse.Namespace) -> int:
    state, sha = _draft()
    try:
        signed = review.approve(state, sha, _read(FORM, "Chạy `python -m lawkg show` trước."))
    except ValueError as e:
        raise SystemExit(str(e)) from None
    _write(APPROVED, signed)
    print(f"{signed['reviewer']} duyệt {len(signed['readings'])} cách hiểu.")
    return 0


def check(args: argparse.Namespace) -> int:
    signed = _read(APPROVED, "Chưa quy tắc nào được duyệt.")
    state, sha = _draft()
    try:
        valid = signed == review.approve(state, sha, _read(FORM, "Phiếu duyệt đã mất. Duyệt lại."))
    except ValueError:
        valid = False
    if not valid:
        raise SystemExit("Phiếu, bản nháp hoặc mã đã đổi sau khi duyệt. Duyệt lại.")
    logs = _logs()
    for key, group in review.every_reading(state["clauses"]).items():
        chosen = [r for r in group if r.id in signed["readings"]]
        if chosen:
            _, shared = review.tally(chosen, logs)
            print(f"{key}, {len(chosen)} cách hiểu được duyệt. Quan sát trên log {dict(shared)}")
            for reading in chosen:
                if reading.condition:
                    print(f"  {reading.id} chỉ xét nếu {reading.condition}")
                for gap in reading.gaps:
                    print(f"  {reading.id} chưa chứng minh được {gap}")
    if not signed["readings"]:
        print("Người duyệt không cho chạy cách hiểu nào.")
    return 0


COMMANDS = {"draft": draft, "show": show, "join": join, "approve": approve, "check": check}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=COMMANDS)
    ap.add_argument("--confirm-external", action="store_true")
    ap.add_argument("--limit", type=int, default=40, help="new requests at most")
    args = ap.parse_args(argv)
    return COMMANDS[args.command](args)


if __name__ == "__main__":
    sys.exit(main())
