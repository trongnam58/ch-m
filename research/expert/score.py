"""Compare the experts' answers with the technical labels and with each other.

python -m research.expert.score answers-1.json [answers-2.json] [--out DIR]

The sample is enriched with violations and small, so the rates describe these cases only.
"""

import argparse
import json
from collections import Counter
from collections.abc import Mapping, Sequence
from pathlib import Path

from v90.base.report import share, table
from v90.logic.assumptions import NO, YES

from .form import OUT, questions

LABEL = {"yes": YES, "no": NO}
SAID = {YES: "yes", NO: "no"}
LONGEST_NOTE = 2000


def distinct(readers: Sequence[Mapping]) -> None:
    """The same answers counted twice would look like two readers in full agreement."""
    if len(readers) == 2 and readers[0] == readers[1]:
        raise SystemExit("Hai file có cùng một bộ câu trả lời. Cần câu trả lời của hai người khác nhau.")


def load(path: Path, secret: Mapping) -> dict:
    """One reader's answers. Anything that does not fit this form is refused."""
    return check(json.loads(path.read_text(encoding="utf-8-sig")), secret, path.name)


def check(data: object, secret: Mapping, source: str) -> dict:
    """name -> (answer, note) for every question of the form"""
    if not isinstance(data, dict) or data.get("form") != secret["form"]:
        raise SystemExit(f"{source}: không phải câu trả lời của phiếu {secret['form']}.")
    words = questions()
    allowed = {q["id"]: set(q["options"]) for q in words["readings"]}
    allowed |= dict.fromkeys(secret["items"], set(words["answers"]))
    given = data.get("answers")
    if not isinstance(given, dict) or not given.keys() <= allowed.keys():
        raise SystemExit(f"{source}: có câu không thuộc phiếu.")
    for name, a in given.items():
        if not isinstance(a, dict) or a.get("answer") not in {None, *allowed[name]}:
            raise SystemExit(f"{source}: câu {name} có lựa chọn lạ.")
    clean = {n: (a.get("answer"), str(a.get("note") or "")[:LONGEST_NOTE]) for n, a in given.items()}
    return {n: clean.get(n, (None, "")) for n in allowed}


def kappa(a: Sequence, b: Sequence) -> float | None:
    """Cohen's kappa, or None when chance agreement is total."""
    n = len(a)
    if not n:
        return None
    seen = sum(x == y for x, y in zip(a, b, strict=True)) / n
    p, q = Counter(a), Counter(b)
    chance = sum(p[k] * q[k] for k in p) / n**2
    return None if chance == 1 else (seen - chance) / (1 - chance)


def _cell(text: str) -> str:
    return " ".join(text.replace("|", "/").replace("<", "&lt;").split())


def against(reader: Mapping, secret: Mapping) -> dict:
    """rule -> counts of agreement with the technical label, by that label"""
    out = {}
    for name, item in secret["items"].items():
        c = out.setdefault(item["rule"], Counter())
        said, label = reader[name][0], item["label"]
        c["blank" if said is None else "open" if said not in LABEL else "judged"] += 1
        if said in LABEL:
            c[f"{label} judged"] += 1
            c[f"{label} same"] += LABEL[said] == label
    return out


def _agreement(readers: Sequence[Mapping], secret: Mapping) -> str:
    rows = []
    for i, reader in enumerate(readers, 1):
        by_rule = against(reader, secret)
        by_rule["Tất cả"] = sum(by_rule.values(), Counter())
        for rule, c in by_rule.items():
            cells = [f"{c[f'{v} same']}/{c[f'{v} judged']}" for v in (NO, YES)]
            same = c[f"{NO} same"] + c[f"{YES} same"]
            rows.append((i, rule, *cells, share(same, c["judged"]), c["open"], c["blank"]))
    header = ("Người đọc", "Quy tắc", 'Đồng ý với "không đạt"', 'Đồng ý với "đạt"', "Tỉ lệ đồng ý")
    return table((*header, "Không áp dụng hoặc thiếu thông tin", "Bỏ trống"), rows)


def _readings(readers: Sequence[Mapping], secret: Mapping) -> str:
    words, rows = {q["id"]: q for q in questions()["readings"]}, []
    for name, q in secret["readings"].items():
        text = words[name]["options"]
        said = [text.get(r[name][0], "bỏ trống") for r in readers]
        notes = "; ".join(_cell(r[name][1]) for r in readers if r[name][1])
        firm = {r[name][0] for r in readers} - {None}
        state = "chưa trả lời" if not firm else "giữ" if firm == {q["ours"]} else "**xem lại**"
        rows.append((name, ", ".join(q["rules"]), text[q["ours"]], " / ".join(said), state, notes))
    return table(("Câu", "Quy tắc", "Cách hiểu đang dùng", "Chuyên gia", "Đáp án chuẩn", "Ghi chú"), rows)


def report(readers: Sequence[Mapping], secret: Mapping) -> str:
    words, rows = questions()["answers"], []
    for name, item in secret["items"].items():
        said = [r[name][0] for r in readers]
        if any(s is not None and s != SAID[item["label"]] for s in said):
            notes = "; ".join(_cell(r[name][1]) for r in readers if r[name][1])
            shown = " / ".join(words.get(s, "bỏ trống") for s in said)
            rows.append((name, item["rule"], words[SAID[item["label"]]], shown, notes))
    parts = [
        f"# Chuyên gia so với đáp án chuẩn · phiếu {secret['form']}",
        (
            "Mẫu nhỏ và cố ý chọn nhiều vi phạm. Các tỉ lệ chỉ mô tả những hồ sơ này, "
            "không phải độ chính xác trên mọi hồ sơ. Phần hồ sơ được chấm theo quy ước in sẵn trong phiếu, nên tỉ lệ "
            "chỉ cho biết đáp án chuẩn có đọc hồ sơ đúng quy ước không, không cho biết quy ước đó đúng luật."
        ),
        "## Cách hiểu quy tắc\n\n" + _readings(readers, secret),
        "## Đồng ý với đáp án chuẩn\n\n" + _agreement(readers, secret),
    ]
    if len(readers) == 2:
        both = [n for n in secret["items"] if all(r[n][0] is not None for r in readers)]
        a, b = ([r[n][0] for n in both] for r in readers)
        k = kappa(a, b)
        same = share(sum(x == y for x, y in zip(a, b, strict=True)), len(both))
        k = "không xác định" if k is None else f"{k:.2f}".replace(".", ",")
        parts.append(f"## Hai người đọc với nhau\n\nTrùng {same} trên {len(both)} hồ sơ. Cohen's kappa: {k}.")
    listed = (
        table(("Hồ sơ", "Quy tắc", "Đáp án chuẩn", "Chuyên gia", "Ghi chú"), rows) if rows else "Không có."
    )
    return "\n\n".join([*parts, "## Các hồ sơ khác nhau\n\n" + listed]) + "\n"


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("answers", type=Path, nargs="+")
    parser.add_argument("--out", type=Path, default=OUT)
    args = parser.parse_args(argv)
    if len(args.answers) > 2:
        parser.error("One or two readers.")
    secret = json.loads((args.out / "KHONG-GUI-dap-an.json").read_text(encoding="utf-8"))
    readers = [load(p, secret) for p in args.answers]
    distinct(readers)
    text = report(readers, secret)
    (args.out / "KET-QUA.md").write_text(text, encoding="utf-8", newline="\n")
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
