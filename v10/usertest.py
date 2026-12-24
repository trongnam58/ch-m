"""Does the suggested step help a person? Anonymous forms, an answer key, and the scoring.

python -m v10.usertest make --tasks 12     forms for two groups, and the key, from damaged dev cases
python -m v10.usertest score X.csv Y.csv   filled-in answer sheets against the key
python -m v10.usertest try                 a rehearsal with invented respondents. Not a result: it needs
                                           a new folder (--out), and every file there says it is simulated

Both groups get the same tasks. A task shows the suggestion to one group only, so every person works
with and without it. A form holds activity types, day numbers and offer letters: no case number, no
person, no date. Respondents are P01, P02 and so on; who they are is never written down here.
"""

import argparse
import csv
import json
import math
import statistics
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from pathlib import Path
from random import Random

from openlaw import questions
from v90 import repair
from v90.base import rights
from v90.base.gate import CONCLUDED
from v90.base.report import table
from v90.core.graph import ACT, CREATE, LIFE, catalog
from v90.core.sql import sql
from v90.logic.assumptions import NO, OFF, YES, activities

from . import RESULTS, VERSION, actions, choose, desk, intake, trial

GROUPS, WITH, WITHOUT = ("X", "Y"), "có gợi ý", "không gợi ý"
RIGHT, WRONG, UNSURE = ANSWERS = ("đạt", "không đạt", "chưa đủ")
COLUMNS = ("person", "task", "minutes", "requests", "routed", "answer")
RULES = ("R05", "R07", "R09", "R17")  # their two steps can be read without training
SIMULATED = "rehearsal, invented people"
NOTICE = "# BẢN MÔ PHỎNG: người bịa, không phải kết quả. Không phát cho ai.\n\n"
Task = dict


def _shown(rows: Sequence[Mapping], code: str) -> list[list[str]]:
    """The records this check reads, without anything that names a case, a person or a date."""
    reads, field = activities(code) | {CREATE}, actions.FIELDS.get(code)
    times = [t for r in rows if (t := repair.when(r)) is not None]
    letters = {o: chr(65 + i) for i, o in enumerate(dict.fromkeys(filter(None, map(repair.offer, rows))))}
    out = []
    for r in (r for r in rows if r[ACT] in reads):
        t, o = repair.when(r), repair.offer(r)
        day = "?" if t is None else str((t - min(times)) // 86_400_000_000_000)
        value = "" if field is None or r[ACT] != CREATE else str(r.get(field, "?"))
        out.append(
            [r[ACT], day, letters.get(o, "?") if r[ACT].startswith("O_") else "", str(r.get(LIFE)), value]
        )
    return out


def helpful(
    seen: Sequence[Mapping],
    rows: Sequence[Mapping],
    clean: Sequence[Mapping],
    code: str,
    truth: str,
    withheld: Iterable[str],
) -> dict[str, list[str]]:
    """What one request does for this person. `seen`: their part of the damaged log `rows`.

    useful    a type whose records settle the check and did not settle it before. A withheld type is
              here when passing the task on settles it: what is behind it is new to this person.
    confirms  the visible part already reads right, so these requests can only confirm it.
    """
    kinds = sorted(activities(code) | {CREATE})
    hidden = [a for a in kinds if a in set(withheld)]

    def after(log: Sequence[Mapping], *acts: str) -> bool:
        return sql(trial.restored(log, clean, [actions.Step(actions.FIND_RECORD, acts)]), True)[code] == truth

    before = after(seen)
    # With a part withheld, the visible part may read right by chance. A request counts only when the
    # whole log, which the person cannot see, reads right after it too.
    settles = [a for a in kinds if a not in hidden and after(seen, a) and after(rows, a)]
    if hidden:
        passed_on = after(rows) or any(after(rows, a) for a in kinds)
        return {
            "useful": sorted([*(hidden if passed_on else ()), *(() if before else settles)]),
            "confirms": [],
        }
    return {"useful": [], "confirms": settles} if before else {"useful": settles, "confirms": []}


def _task(
    j: trial._Judge, code: str, rows: list, access: rights.Access | None, clean: list, truth: str
) -> Task:
    intake.require(rows)  # the same gate as the command line, before anybody is shown a loan
    seen = rights.view(rows, access) if access else rows
    view = j.look(seen, access)
    level, said = view.levels[code][:2]
    # Where v9.0 had to fill in a link or a time first, the form in front of the person does not say it.
    concluded = level == CONCLUDED and bool(seen) and sql(seen, True)[code] == said
    # The choice of this version (choose.py), on the same view and with nothing answered yet.
    known, model, gate_, book = j.parts
    d = desk.Desk(j.policy, model, known, gate_, book, [], {})
    asked = choose.best(choose.duties(d, "", seen, access, codes=[code], view=view), choose.Costs())
    withheld = sorted(view.hidden & (activities(code) | {CREATE}))
    helps = {"useful": [], "confirms": []}
    if seen and not concluded:
        helps = helpful(seen, rows, clean, code, truth, withheld)
    return {
        "rule": code,
        "rows": _shown(seen, code),
        "withheld": withheld,
        "hint": desk.say(asked[0].step) if asked else desk.DONE,
        "answer": {YES: RIGHT, NO: WRONG}.get(said, UNSURE) if concluded else UNSURE,
        **helps,
    }


def make(setting: trial.Setting, count: int, seed: str) -> list[Task]:
    """Half of the tasks for a person who sees all, half for one who does not. Open checks that one
    request can neither settle nor confirm are left out, so that a missed request means something."""
    base, rng, out = setting.world.base, Random(seed), []
    cases = sorted(base.clean)
    rng.shuffle(cases)
    want = {(s, v): count // 4 + (i < count % 4) for i, (s, v) in enumerate(trial.NAMES)}
    for case in cases:
        for situation in trial.DAMAGE:
            for _, viewer, rows, access in trial._views(setting, situation, [case]):
                truths = {c: base.gold[case][c] for c in RULES if base.gold[case].get(c, OFF) != OFF}
                if not want[situation, viewer] or not truths:
                    continue
                code = rng.choice(sorted(truths))
                t = _task(trial._Judge(setting, case), code, rows, access, base.clean[case], truths[code])
                if t["rows"] and (t["useful"] or t["confirms"] or t["answer"] != UNSURE):
                    out.append(t)
                    want[situation, viewer] -= 1
                    break  # one task from one case
        if not any(want.values()):
            break
    rng.shuffle(out)
    return [t | {"task": f"T{i:02}", "hint for": GROUPS[i % 2]} for i, t in enumerate(out, 1)]


def form(tasks: Sequence[Task], group: str) -> str:
    lines = [
        f"# Phiếu nhóm {group}",
        (
            "Mỗi việc: đọc bảng, rồi ghi bạn sẽ xin xem loại bản ghi nào, có chuyển cho người khác không, và kết "
            f"luận: {', '.join(ANSWERS)}. Bấm giờ từng việc. Không tra cứu ngoài phiếu."
        ),
    ]
    for t in tasks:
        rule = catalog()[t["rule"]]
        head = ("Hoạt động", "Ngày thứ", "Offer", "Trạng thái", "Giá trị")
        lines.append(f"## {t['task']}\n\nKiểm tra: {rule.a}, {rule.b or ''} ({rule.template}).")
        lines.append(table(head, t["rows"]))
        if t["withheld"]:
            lines.append(f"Bạn không có quyền xem: {', '.join(t['withheld'])}.")
        if t["hint for"] == group:
            lines.append(f"Gợi ý của hệ thống: {t['hint']}")
    return "\n\n".join(lines) + "\n"


def _read(row: Mapping[str, str], known: Iterable[str]) -> dict:
    bad = f"Dòng sai mẫu: {dict(row)}"
    if row["task"] not in known or row["answer"] not in ANSWERS or row["routed"] not in ("có", "không"):
        raise ValueError(bad)
    person, minutes = ((row["person"] or "").strip().upper(), float(row["minutes"] or "nan"))
    if not person or not math.isfinite(minutes) or minutes < 0:
        raise ValueError(bad)
    asked = {x.strip() for x in (row["requests"] or "").split(";") if x.strip()}
    return {**row, "person": person, "asked": asked, "minutes": minutes}


def _people(sheets: Mapping[str, Sequence[Mapping]]) -> int:
    """How many took part. Everybody belongs to one group and answers a task once."""
    given = Counter((r["person"], r["task"]) for s in sheets.values() for r in s)
    if twice := [k for k, n in given.items() if n > 1]:
        raise ValueError(f"Có người trả lời một việc hai lần: {twice}")
    groups = Counter(p for s in sheets.values() for p in {r["person"] for r in s})
    if both := sorted(p for p, n in groups.items() if n > 1):
        raise ValueError(f"Có người nằm ở hai nhóm: {both}")
    return len(groups)


def _marks(t: Task, row: Mapping) -> dict:
    """One answer against the key. The last lines are what the counts above them are out of."""
    asked, useful, withheld = row["asked"], set(t["useful"]), set(t["withheld"])
    confirms = set(t.get("confirms", ()))
    open_, routed = t["answer"] == UNSURE, row["routed"] == "có"
    may_route = bool(useful & withheld)  # somebody else can settle it
    return {
        "minutes": row["minutes"],
        "redundant": len(asked - useful - confirms),
        "confirm only": len(asked & confirms),
        "missed": bool(open_ and useful and not asked & (useful - withheld) and not (routed and may_route)),
        "needless route": routed and not may_route,
        "unsupported": open_ and row["answer"] != UNSURE,
        "wrong": not open_ and row["answer"] != t["answer"],
        "no right": bool(asked & withheld) and not routed,
        "open": open_,
        "can settle": open_ and bool(useful),
        "concluded": not open_,
        "could route": may_route,
    }


def score(tasks: Sequence[Task], sheets: Mapping[str, Sequence[Mapping[str, str]]]) -> dict:
    """group -> its answer sheet. One line for each way of working, over all people."""
    key, found = {t["task"]: t for t in tasks}, {WITH: [], WITHOUT: []}
    read = {g: [_read(r, key) for r in sheet] for g, sheet in sheets.items()}
    given = Counter(r["person"] for sheet in read.values() for r in sheet)
    # Who stopped early is counted, not left out: the answers they did give stay in the lines below.
    out: dict = {
        "people": _people(read),
        "stopped early": sum(n < len(tasks) for n in given.values()),
        "answers missing": sum(len(tasks) - n for n in given.values()),
    }
    for group, sheet in read.items():
        for row in sheet:
            t = key[row["task"]]
            found[WITH if t["hint for"] == group else WITHOUT].append(_marks(t, row))
    for way, rows in found.items():
        out[way] = {"answers": len(rows)}
        if rows:
            out[way]["median minutes"] = statistics.median(r["minutes"] for r in rows)
            out[way] |= {k: sum(r[k] for r in rows) for k in rows[0] if k != "minutes"}
    return out


def rehearsed(tasks: Sequence[Task], group: str) -> list[dict[str, str]]:
    """Two invented people: one opens everything and always decides, one does the first useful thing."""
    out = []
    for t in tasks:
        reads = "; ".join(sorted(activities(t["rule"])))
        out.append(dict(zip(COLUMNS, (f"P91{group}", t["task"], "3", reads, "không", RIGHT), strict=True)))
        first = (t["useful"] or t["confirms"])[:1]
        routed = "có" if set(first) & set(t["withheld"]) else "không"
        one = "" if routed == "có" else "; ".join(first)
        out.append(
            dict(zip(COLUMNS, (f"P92{group}", t["task"], "1.5", one, routed, t["answer"]), strict=True))
        )
    return out


def _sheet(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as f:
        head, *rows = [r for r in csv.reader(f) if any(x.strip() for x in r)] or [[]]
    if sorted(head) != sorted(COLUMNS):
        raise ValueError(f"{path.name}: cần đúng các cột {', '.join(COLUMNS)}")
    if odd := [i for i, r in enumerate(rows, 2) if len(r) != len(head)]:
        raise ValueError(f"{path.name}: bản ghi ở dòng {odd[0]} có số ô khác số cột")
    return [dict(zip(head, r, strict=True)) for r in rows]


def _save(folder: Path, tasks: Sequence[Task], rehearsal: bool) -> None:
    """The forms, the key and the answer sheets. Real sheets are blank. Those of a rehearsal hold the
    invented answers, and the name and the content of every file say that they are not real."""
    from .__main__ import _audit, _write

    mark, kind = ("-mo-phong", {"kind": SIMULATED}) if rehearsal else ("", {})
    head = {"audit": _audit(), "hints from": f"v10/choose.py, {VERSION}", "tasks": tasks}
    _write(folder / "key.json", kind | head)
    for g in GROUPS:
        text = (NOTICE if rehearsal else "") + form(tasks, g)
        (folder / f"phieu-{g}{mark}.md").write_text(text, encoding="utf-8", newline="\n")
        with (folder / f"tra-loi-{g}{mark}.csv").open("w", encoding="utf-8-sig", newline="") as f:
            w = csv.DictWriter(f, COLUMNS)
            w.writeheader()
            w.writerows(rehearsed(tasks, g) if rehearsal else ())


def main(argv: Sequence[str] | None = None) -> int:
    from .__main__ import _dev, _write

    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("mode", choices=("make", "score", "try"))
    parser.add_argument("sheets", nargs="*", type=Path, help="the answer sheets of group X and group Y")
    parser.add_argument("--tasks", type=int, default=12)
    parser.add_argument("--seed", default="v10 usertest")
    parser.add_argument(
        "--out", type=Path, default=RESULTS / "usertest", help="where forms, key and scores go"
    )
    args = parser.parse_args(argv)
    folder = args.out / ("try" if args.mode == "try" else "real")
    if args.mode == "score":
        if len(args.sheets) != len(GROUPS):
            raise SystemExit("Cần hai bảng trả lời, nhóm X rồi nhóm Y.")
        tasks = json.loads((folder / "key.json").read_text(encoding="utf-8"))["tasks"]
        sheets = {g: _sheet(p) for g, p in zip(GROUPS, args.sheets, strict=True)}
    else:
        if (folder / "key.json").is_file():
            raise SystemExit(
                f"Đã có phiếu ở {folder}. Giữ phiếu đang dùng; đổi tên thư mục nếu muốn làm lại."
            )
        world, gates = _dev()
        habit = json.loads(trial.HABIT.read_text(encoding="utf-8"))
        tasks = make(trial.Setting(world, gates, questions.load(), habit), args.tasks, args.seed)
        _save(folder, tasks, args.mode == "try")
        if args.mode == "make":
            print(f"{len(tasks)} việc. Phát phieu-X.md và phieu-Y.md trong {folder}. Không phát key.json.")
            return 0
        sheets = {g: rehearsed(tasks, g) for g in GROUPS}
    result = {"kind": SIMULATED if args.mode == "try" else "real"} | score(tasks, sheets)
    _write(folder / "score.json", result)
    print(json.dumps(result, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
