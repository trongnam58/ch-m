"""The expert form for AI models, and their answers next to our labels and the upstream checker.

python -m research.expert.ai prompts   write phan-A.md and phan-B.md to paste into a chat
python -m research.expert.ai score     read <model>-A.json and <model>-B.json, write KET-QUA-AI.md

Several models that agree are not an expert: they learn from much the same texts. The upstream
labels follow the same 22 rules as ours, so they are no independent check either. Neither one
changes a rule or a label.
"""

import argparse
import json
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path

from v90.base.report import share, table
from v90.logic.assumptions import NO, UNK, YES

from . import form, score

OUT = form.OUT / "ai"
SAID = {**score.SAID, UNK: "unknown"}
# How the upstream rules, labels and checker (1310a41) answer part A. Their events have no call state.
UPSTREAM = {"Q1": "no", "Q2": "yes", "Q3": "yes", "Q4": "yes", "Q5": "no", "Q6": "no"}

REPLY = """## Cách trả lời

- Trả lời đủ mọi câu. Đừng đoán: có lựa chọn riêng cho trường hợp chưa đủ thông tin.
- `answer` phải là một trong các mã ghi ở câu hỏi. `note` là lý do ngắn, một hoặc hai câu.
- Không dẫn án lệ hay tài liệu nếu không chắc nó có thật.
- Chỉ trả về một khối JSON đúng mẫu sau, không thêm lời nào khác:

```json
{{"form": "{form}", "answers": {{"{first}": {{"answer": "…", "note": "…"}}, "…": {{"answer": "…", "note": "…"}}}}}}
```
"""


def _options(options: Mapping) -> str:
    return "\n".join(f"- `{code}`: {text}" for code, text in options.items())


def prompts(page: Mapping) -> tuple[str, str]:
    """Part A and part B. B states our conventions, so a model must answer A first, in another chat."""
    a = [
        "# Sáu điểm chưa rõ về Chỉ thị 2008/48/EC",
        (
            "Hãy trả lời theo hiểu biết của bạn về luật tín dụng tiêu dùng của Liên minh châu Âu. "
            "Không có đáp án mẫu. Tóm tắt tiếng Việt là của nhóm tác giả; khi có chỗ khác nhau, theo nguyên văn "
            "tiếng Anh. Số đếm lấy từ 125 hồ sơ vay thật đã ẩn danh của bộ dữ liệu công khai BPI Challenge 2017."
        ),
    ]
    for q in page["readings"]:
        law = "\n\n".join(f"{c['ref']}: {c['gist']}\n\n> {c['text']}" for c in q["cites"])
        a += [f"## {q['id']}", law, f"Nhật ký cho thấy: {q['context']}", f"**{q['question']}**"]
        a.append(_options(q["options"]))
    b = [
        "# Đọc hồ sơ vay theo quy ước cho sẵn",
        (
            "Mỗi nhóm có một quy ước và vài hồ sơ. Hãy trả lời theo đúng quy ước, kể cả khi bạn hiểu luật khác. "
            "Mỗi dòng sự kiện gồm: ngày (ngày 0 là ngày tạo hồ sơ), giờ UTC, việc xảy ra. "
            "Các dòng đã xếp đúng thứ tự thời gian, kể cả khi cùng phút."
        ),
    ]
    for i, g in enumerate(page["groups"], 1):
        b += [f"## Nhóm {i}", f"**Quy ước:** {g['convention']}", f"**Câu hỏi:** {g['question']}"]
        b.append(_options(page["answers"]))
        for c in g["cases"]:
            events = "\n".join(f"{day} | {clock} | {what}" for day, clock, what in c["events"])
            b.append(f"### {c['id']}\n\n{c['heading']}\n\n```\n{events}\n```")
    first = page["groups"][0]["cases"][0]["id"]
    a.append(REPLY.format(form=page["form"], first=page["readings"][0]["id"]))
    b.append(REPLY.format(form=page["form"], first=first))
    return "\n\n".join(a), "\n\n".join(b)


def _reply(path: Path) -> dict:
    """The JSON in a pasted reply, whatever words stand around it."""
    if not path.exists():
        raise SystemExit(f"Thiếu {path.name}: mỗi mô hình cần cả phần A và phần B.")
    text = path.read_text(encoding="utf-8-sig")
    try:
        data = json.loads(text[text.index("{") : text.rindex("}") + 1])
        return {"form": data["form"], "answers": dict(data["answers"])}
    except (ValueError, KeyError, TypeError) as error:
        raise SystemExit(f"{path.name}: không đọc được JSON ({error}).") from error


def load(folder: Path, secret: Mapping) -> dict:
    """model -> name -> (answer, note)"""
    names = sorted({p.stem[:-2] for p in folder.glob("*.json") if p.stem.endswith(("-A", "-B"))})
    if not names:
        raise SystemExit(f"Chưa có câu trả lời nào trong {folder}.")
    out = {}
    for name in names:
        merged = {}
        for part, expected in (("A", secret["readings"]), ("B", secret["items"])):
            path = folder / f"{name}-{part}.json"
            data = _reply(path)
            if not data["answers"].keys() <= expected.keys():
                raise SystemExit(f"{path.name}: có câu không thuộc phần {part}.")
            said = score.check(data, secret, path.name)
            merged |= {n: said[n] for n in expected}
        out[name] = merged
    return out


def upstream_answers(clean: Mapping, secret: Mapping, check: Callable) -> dict:
    """What the upstream checker says about the same cases, as they came from the log."""
    seen = {i["case"]: check(clean[i["case"]]) for i in secret["items"].values()}
    return {n: SAID.get(seen[i["case"]][i["rule"]], "off") for n, i in secret["items"].items()}


def _most(said: Sequence) -> str:
    """The answer of more than half of the models, or none."""
    answer, count = Counter(said).most_common(1)[0]
    return f"{answer or 'bỏ trống'} {count}/{len(said)}" if count * 2 > len(said) else "không có"


def _notes(models: Mapping, name: str) -> str:
    return "; ".join(f"{m}: {score._cell(r[name][1])}" for m, r in models.items() if r[name][1])


def _agreement(models: Mapping, theirs: Mapping, secret: Mapping) -> str:
    readers = {**models, "kienquang": {n: (a, "") for n, a in theirs.items()}}
    rows = []
    for name, reader in readers.items():
        c = sum(score.against(reader, secret).values(), Counter())
        cells = [f"{c[f'{v} same']}/{c[f'{v} judged']}" for v in (NO, YES)]
        same = c[f"{NO} same"] + c[f"{YES} same"]
        rows.append((name, *cells, share(same, c["judged"]), c["open"], c["blank"]))
    header = ("Ai trả lời", 'Trùng nhãn "không"', 'Trùng nhãn "có"', "Tỉ lệ trùng", "Để ngỏ", "Bỏ trống")
    return table(header, rows)


def report(models: Mapping, theirs: Mapping, secret: Mapping) -> str:
    readings, cases = [], []
    for name, q in secret["readings"].items():
        said = [r[name][0] for r in models.values()]
        shown = [s or "bỏ trống" for s in said]
        readings.append((name, ", ".join(q["rules"]), q["ours"], UPSTREAM[name], *shown, _most(said)))
    for name, item in secret["items"].items():
        said = [r[name][0] for r in models.values()]
        label = SAID[item["label"]]
        if {*said, theirs[name]} != {label}:
            shown = [s or "bỏ trống" for s in said]
            cases.append((name, item["rule"], label, theirs[name], *shown, _notes(models, name)))
    alike = sum(len({r[n][0] for r in models.values()}) == 1 for n in secret["items"])
    notes = [f"- **{n}** {_notes(models, n)}" for n in secret["readings"] if _notes(models, n)]
    parts = [
        f"# {len(models)} mô hình AI đọc phiếu {secret['form']}, không phải chuyên gia",
        (
            "Các mô hình học từ nguồn gần giống nhau, nên trùng ý không chứng minh là đúng luật. "
            "Quy tắc của kienquang và của ta cùng một bộ, nên cột đó cũng không phải kiểm chứng độc lập. "
            "Kết quả này không đổi quy tắc hay nhãn nào."
        ),
        "## Phần A: cách hiểu luật\n\n"
        + table(("Câu", "Quy tắc", "Ta", "kienquang", *models, "Đa số mô hình"), readings),
        "### Lý do các mô hình đưa ra\n\n" + ("\n".join(notes) or "Không có."),
        "## Phần B: đọc hồ sơ theo quy ước in sẵn\n\n"
        + _agreement(models, theirs, secret)
        + f"\n\nCác mô hình trả lời giống hệt nhau ở {alike}/{len(secret['items'])} hồ sơ. "
        "Bộ kiểm của kienquang chạy theo quy tắc của họ, không theo quy ước in trong phiếu.",
        "### Hồ sơ có ít nhất một bên khác nhãn\n\n"
        + (table(("Hồ sơ", "Quy tắc", "Nhãn", "kienquang", *models, "Ghi chú"), cases) if cases else "Không có."),
    ]
    return "\n\n".join(parts) + "\n"


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("mode", choices=("prompts", "score"))
    args = parser.parse_args(argv)
    from v90.base import facts

    secret = json.loads((form.OUT / "KHONG-GUI-dap-an.json").read_text(encoding="utf-8"))
    world = facts.dev()
    if args.mode == "prompts":
        count = Counter((i["rule"], i["label"]) for i in secret["items"].values())
        page, again = form.build(world, *(max(n for (_, v), n in count.items() if v == w) for w in (NO, YES)))
        if again["form"] != secret["form"]:
            raise SystemExit("Phiếu đã đổi. Chạy lại `python -m research.expert.form` trước.")
        OUT.mkdir(parents=True, exist_ok=True)
        for part, text in zip("AB", prompts(page), strict=True):
            (OUT / f"phan-{part}.md").write_text(text, encoding="utf-8", newline="\n")
        print(OUT)
        return 0
    from research.compare_github import upstream

    models = load(OUT, secret)
    text = report(models, upstream_answers(world.clean, secret, upstream.checker()), secret)
    (OUT / "KET-QUA-AI.md").write_text(text, encoding="utf-8", newline="\n")
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
