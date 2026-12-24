"""Lỗi của v10.0 tại 7eeaa3a, chạy trên đúng mã cũ. Chỉ in số đếm và tên bước, không in mã hồ sơ.

Từ thư mục gốc:  python -X utf8 -B research/iciit2027/handoff/bang-chung/truoc_sua.py

Mã v10 cũ được lấy từ git vào một thư mục tạm. v90, openlaw và lawkg không đổi từ mốc đó nên dùng bản hiện tại.
Mọi quyết định duyệt ở đây là giả lập và chỉ nằm trong bộ nhớ hoặc thư mục tạm.
"""

import io
import subprocess
import sys
import tarfile
import tempfile
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
OLD = tempfile.TemporaryDirectory()
archive = subprocess.run(["git", "archive", "7eeaa3a", "v10"], cwd=ROOT, capture_output=True, check=True)
with tarfile.open(fileobj=io.BytesIO(archive.stdout)) as files:
    files.extractall(OLD.name, filter="data")
sys.path[:0] = [OLD.name, str(ROOT)]

from lawkg import review
from openlaw import questions
from v10 import actions, correlation, desk, find, rules, store, study
from v90 import facts
from v90.base import rights

assert Path(study.__file__).is_relative_to(Path(OLD.name).resolve()), "không phải mã cũ"
RULE, SENT, ONLINE = "Art5(1).N1.Q1", "O_Sent (mail and online)", "O_Sent (online only)"
VIEWER = rights.Access("", rights.AUDITOR, rights.HANDLE, None)


def clauses() -> dict:
    import json

    from lawkg import extract

    return extract.rechecked(
        json.loads((review.RESULTS / "draft.json").read_text(encoding="utf-8"))["clauses"]
    )


def signed(found: dict, **decisions: str) -> dict:
    form = store.form(found) | {"reviewer": "giả lập"}
    for x in form["items"].values():
        x["decision"] = decisions.get(x["type"], "")
    return form


def v01(laws: dict, found: dict) -> None:
    from v10 import cases

    world, gate = facts.dev(), cases.release()
    form = store.form(found) | {"reviewer": "giả lập"}
    form["items"][RULE]["decision"] = "có"
    docs = study.documents(laws, store.verified(found, form))
    d = desk.desk(world, world.base.policy, gate, questions.load(), docs, {})

    def kinds(rows: list, answers: dict, held: tuple = ()) -> tuple:
        return tuple(s.kind for s in desk.work(d, rows, VIEWER, ["R07"], answers, held))

    out: Counter = Counter()
    for rows in world.base.clean.values():
        one = (
            kinds(rows, {}),
            kinds(rows, {"Q1": "có"}),
            kinds(rows, {"Q1": "có"}, ("R07",)),
            kinds(rows, {"Q1": "không"}),
        )
        out[one] += 1
    print("V01 · 125 hồ sơ dev, R07 (chưa trả lời; Q1 có; Q1 có và đã xem tài liệu; Q1 không):")
    for paths, n in out.most_common():
        print("   ", n, paths)


def v02(laws: dict, found: dict) -> None:
    given = []
    for reading in ("có", "không"):
        ok = store.verified(found, signed(found, rule="có", reading=reading))
        given.append((study.documents(laws, ok), sorted(questions.load())))
    print("V02 · duyệt hết và bác hết cách hiểu cho cùng một đầu vào của lệnh next:", given[0] == given[1])


def v03(laws: dict) -> None:
    print("V03 · tài liệu chỉ lấy từ ô 'gap' của bản soạn; mức hỗ trợ của proofs.py có trong bản soạn:",
          any("claims" in x for x in laws.values()))  # fmt: skip


def event(act: str, day: int, offer: str | None) -> dict:
    row = {"concept:name": act, "time:timestamp": f"2016-01-{day:02}T09:00:00+00:00", "OfferID": offer}
    return row | {
        "EventID": offer if act == "O_Create Offer" else f"{act}{day}",
        "lifecycle:transition": "complete",
    }


def v04() -> None:
    rule = rules.catalogue()["R07"]
    lost = [event("O_Create Offer", 5, "A"), event(SENT, 7, None), event("O_Accepted", 9, "A")]
    early = [event(SENT, 3, "A"), event("O_Create Offer", 5, "A"), event("O_Accepted", 9, "A")]
    print(
        "V04 · gửi không có mã offer:",
        rules.verdict(rule, lost),
        "| gửi trước khi tạo:",
        rules.verdict(rule, early),
    )


def v05(found: dict) -> None:
    orphan = store.verified(found, signed(found, rule="không", reading="có"))
    form = signed(found, rule="có")
    form["items"][RULE]["question"] = "một câu hỏi khác hẳn"
    print("V05 · cách hiểu vẫn được nhận khi quy tắc cha bị bác:", len(orphan),
          "| quy tắc bị sửa câu chữ vẫn được nhận:", RULE in store.verified(found, form))  # fmt: skip


def v06() -> None:
    key = correlation.load()
    shown = correlation.ranking(key, lambda q: find.scores(q["heading"]))
    full = sum(set(q["answer"]) <= set(find.rank(q["heading"])[:5]) for q in key.values() if q["answer"])
    picks = {n: q["answer"] or ["Art1"] for n, q in key.items()}
    print(f"V06 · README gọi {shown['recall'][5]:.1%} là 'đủ đáp án', trong khi số câu đủ thật là {full}/32")
    print(
        "     đúng mọi câu có đáp án và bịa ở cả 15 câu trống vẫn được F1 =",
        correlation.chosen(key, picks)["f1"],
    )


def main() -> None:
    laws = clauses()
    found = study.candidates(laws)
    v01(laws, found)
    v02(laws, found)
    v03(laws)
    v04()
    v05(found)
    v06()
    parts = {n: hasattr(study, n) for n in ("checks", "by_hand")} | {"SCOPE": hasattr(actions, "SCOPE")}
    print("V07, V09 · phần đã có ở mã cũ:", parts)


if __name__ == "__main__":
    main()
