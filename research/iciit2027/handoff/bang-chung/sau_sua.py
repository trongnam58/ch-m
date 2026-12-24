"""Cùng các ca của truoc_sua.py trên mã hiện tại, rồi chạy các lệnh từ đầu với một chính sách thử.

Từ thư mục gốc:  python -X utf8 -B research/iciit2027/handoff/bang-chung/sau_sua.py

Dùng bản nháp và 125 hồ sơ dev trên máy, không gọi mô hình. Chính sách, phiếu duyệt và câu trả lời đều là giả lập
và nằm trong một thư mục tạm; không đụng tới phiếu thật. Chỉ in số đếm và câu chữ không có mã hồ sơ.
"""

import contextlib
import io
import json
import sys
import tempfile
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[4]))

from openlaw import questions
from v10 import __main__ as cli
from v10 import cases, desk, study
from v90 import __main__ as v90
from v90 import facts
from v90.base import rights
from v90.core import graph

RULE, ONLINE = "Art5(1).N1.Q1", "O_Sent (online only)"
VIEWER = rights.Access("", rights.AUDITOR, rights.HANDLE, None)


def paths(d: desk.Desk, logs: dict) -> Counter:
    def kinds(rows: list, answers: dict, held: tuple = ()) -> tuple:
        return tuple(s.kind for s in desk.work(d, rows, VIEWER, ["R07"], answers, held))

    asks = ({}, ()), ({"Q1": "có"}, ()), ({"Q1": "có"}, ("R07",)), ({"Q1": "không"}, ())
    return Counter(tuple(kinds(rows, *a) for a in asks) for rows in logs.values())


def v01_v02(world: facts.World, laws: dict) -> list[str]:
    """Trả về các hồ sơ phụ thuộc câu hỏi Q1."""
    found, gate = study.candidates(laws), cases.release()
    readings = {n: x for n, x in found.items() if x["type"] == "reading" and x["of"] == RULE}
    online = {n for n, x in readings.items() if x["choice"] == ONLINE}
    forms = {
        "chỉ duyệt quy tắc, cách hiểu để trống": (set(), set()),
        "duyệt cách hiểu 'không tính gửi online', bác các cách khác": (online, readings.keys() - online),
        "bác mọi cách hiểu": (set(), set(readings)),
    }
    for name, (yes, no) in forms.items():
        checks = study.checks(laws, {}, {RULE, *yes}, no)
        d = desk.desk(world, world.base.policy, gate, questions.load(), checks, {})
        print(f"V01, V02 · {name} (chưa trả lời; Q1 có; Q1 có và đã xem tài liệu; Q1 không):")
        for steps, n in paths(d, world.base.clean).most_common():
            print("   ", n, steps)
    d = desk.desk(world, world.base.policy, gate, questions.load(), [], {})
    first = {c: desk.work(d, rows, VIEWER, ["R07"], {}, ()) for c, rows in world.base.clean.items()}
    return [c for c, s in first.items() if s and s[0].kind == "ASK_POLICY"]


def run(main, *argv: str) -> list[str]:
    said = io.StringIO()
    try:
        with contextlib.redirect_stdout(said):
            main(list(argv))
    except SystemExit as stop:
        return [f"dừng: {stop}"]
    return said.getvalue().strip().splitlines()


def from_scratch(world: facts.World, case: str) -> None:
    """Mọi tệp ghi ra nằm trong thư mục tạm. Mã hồ sơ được thay bằng chữ C."""
    real = graph.key
    graph.key = lambda *x: case if x == ("C",) else real(*x)
    facts.dev = lambda: world
    keep = tempfile.TemporaryDirectory(prefix="v10-thu-")
    home = Path(keep.name)
    v90.DESK, v90.POLICY, v90.APPROVED = home, home / "policy.json", home / "approved"
    v90.LEDGER = home / "access.jsonl"
    cli.FORM, cli.GRAPH, cli.ANSWERS = (home / n for n in ("review.json", "graph.json", "answers.json"))
    ask = "next", "--person", "Kiem_toan_thu", "--purpose", "audit", "--case", "C", "--rule", "R07"

    def show(title: str, lines: list[str]) -> None:
        print(f"G01 · {title}:", *[x.replace(str(home), "<tạm>")[:230] for x in lines[:3]], sep="\n    ")

    show("chưa có chính sách", run(cli.main, *ask))
    run(v90.main, "policy")
    show("chính sách chưa duyệt", run(cli.main, *ask))
    policy = json.loads(v90.POLICY.read_text(encoding="utf-8"))
    v90.POLICY.write_text(json.dumps(policy | {"auditors": ["Kiem_toan_thu"]}), encoding="utf-8")
    run(v90.main, "approve")
    show("chính sách thử đã duyệt, phiếu còn trống", run(cli.main, *ask))
    show("lập phiếu", run(cli.main, "law"))
    form = json.loads(cli.FORM.read_text(encoding="utf-8")) | {"reviewer": "giả lập"}
    for name, x in form["items"].items():
        x["decision"] = (
            "có" if name == RULE else "không" if x.get("of") == RULE and x["choice"] != ONLINE else ""
        )
    cli._write(cli.FORM, form)
    show("đã duyệt quy tắc", run(cli.main, *ask))
    show("trả lời câu hỏi", run(cli.main, "answer", "Q1", "--say", "có", "--person", "giả lập"))
    show("sau câu trả lời", run(cli.main, *ask))
    show("đã xem tài liệu", run(cli.main, *ask, "--have", "R07"))
    show("--have gõ sai", run(cli.main, *ask, "--have", "R7"))
    show("cả hồ sơ", run(cli.main, *ask[:-2]))
    show("người lạ", run(cli.main, "next", "--person", "Nguoi_la", "--case", "C"))


def main() -> None:
    world, laws = facts.dev(), cli._draft()["clauses"]
    waiting = v01_v02(world, laws)
    from_scratch(world, waiting[0])


if __name__ == "__main__":
    main()
