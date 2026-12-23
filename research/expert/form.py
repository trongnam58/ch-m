"""Build one self-contained page for the experts, and the key that must not reach them.

python -m research.expert.form [--violations 3] [--others 2] [--out DIR]

The page asks first about six open readings, then about real dev cases, a few per rule that has
violations. It names no rule code, no verdict and no original case number. Cases are drawn by a
fixed hash, so the same arguments give the same form. D4 and the external cases are never read.
"""

import argparse
import json
from collections.abc import Mapping, Sequence
from pathlib import Path

import pandas as pd

from v90.base import facts
from v90.core.graph import ACT, CREATE, DAY, LIFE, TIME, clause_index, identifier, key, scalar
from v90.core.sql import timestamp
from v90.logic.assumptions import NO, YES
from v90.output import ROOT, write_json

HOME = Path(__file__).parent
OUT = ROOT / "results" / "loan" / "expert"
CALL = "W_Call after offers"
SEED = "expert-1"


def questions() -> dict:
    return json.loads((HOME / "questions.json").read_text(encoding="utf-8"))


def draw(gold: Mapping, rules: Sequence[str], violations: int, others: int) -> list[tuple[str, str]]:
    """(rule, case) pairs, by rule. A case is reused only when a rule has no fresh one left."""
    used, out = set(), []
    for rule in rules:
        order = sorted(gold, key=lambda c: key(SEED, rule, c))
        chosen = []
        for label, count in ((NO, violations), (YES, others)):
            fit = [c for c in order if gold[c].get(rule) == label]
            chosen += sorted(fit, key=lambda c: c in used)[:count]
        used.update(chosen)
        out += [(rule, c) for c in sorted(chosen, key=lambda c: key(SEED, "order", rule, c))]
    return out


def _value(row: Mapping, name: str) -> str | None:
    x = scalar(row.get(name))
    return None if x is None else f"{x:,.0f}".replace(",", ".")


def _details(row: Mapping) -> str:
    names = {"OfferedAmount": "số tiền", "NumberOfTerms": "số kỳ", "MonthlyCost": "trả mỗi tháng"}
    names["CreditScore"] = "điểm tín dụng"
    shown = [f"{text} {_value(row, n) or 'không ghi'}" for n, text in names.items()]
    return ", ".join(shown)


def timeline(rows: Sequence[Mapping], words: Mapping) -> list[list[str]]:
    """[day, time, what happened] for application and offer events and the calls after offers."""
    times = [t for r in rows if (t := timestamp(r.get(TIME))) is not None]
    first = min(times) // DAY * DAY
    offers = {}
    for r in rows:
        if r[ACT] == CREATE:
            offers.setdefault(identifier(r.get("EventID")), len(offers) + 1)
    out = []
    for r in rows:
        if r[ACT] not in words["activities"]:
            continue
        what = words["activities"][r[ACT]]
        if r[ACT] == CALL:
            life = str(r.get(LIFE) or "").lower()
            what += f": {words['calls'].get(life, life)}"
        if r[ACT].startswith("O_"):
            number = offers.get(identifier(r.get("EventID" if r[ACT] == CREATE else "OfferID")))
            what += f" · đề nghị {number}" if number else " · không rõ đề nghị nào"
        if r[ACT] == CREATE:
            what += f" ({_details(r)})"
        t = timestamp(r.get(TIME))
        day, clock = (
            ("?", "?")
            if t is None
            else (str((t - first) // DAY), pd.Timestamp(t, tz="UTC").strftime("%H:%M"))
        )
        out.append([day, clock, what])
    return out


def _heading(row: Mapping, words: Mapping) -> str:
    kind = str(row.get("case:ApplicationType"))
    amount = _value(row, "case:RequestedAmount") or "không ghi"
    return f"Loại: {words['kinds'].get(kind, kind)}. Số tiền yêu cầu vay: {amount}."


def build(world: facts.World, violations: int, others: int) -> tuple[dict, dict]:
    """(what the experts see, what only the owner keeps)"""
    words, law = questions(), clause_index()
    rules = {r["id"]: r for r in words["rules"]}
    pairs = draw(world.gold, list(rules), violations, others)
    groups, items = {}, {}
    for n, (rule, case) in enumerate(pairs, 1):
        rows, name = world.clean[case], f"C{n:02d}"
        items[name] = {"rule": rule, "case": case, "label": world.gold[case][rule]}
        shown = {"id": name, "heading": _heading(rows[0], words), "events": timeline(rows, words)}
        groups.setdefault(rule, []).append(shown)
    page = {
        "readings": [
            {k: q[k] for k in ("id", "question", "context", "options", "cites")} | {"law": law[q["clause"]]["text"]}
            for q in words["readings"]
        ],
        "groups": [
            {k: rules[r][k] for k in ("question", "gist", "convention")} | {"cases": cases}
            | {"clause": rules[r]["clause"].removeprefix("Art"), "law": law[rules[r]["clause"]]["text"]}
            for r, cases in groups.items()
        ],
        "answers": words["answers"],
    }
    form = key(page)[:12]
    readings = {q["id"]: {"rules": q["rules"], "ours": q["ours"]} for q in words["readings"]}
    return {"form": form, **page}, {"form": form, "readings": readings, "items": items}


def render(page: Mapping) -> str:
    data = json.dumps(page, ensure_ascii=False).replace("<", "\\u003c")
    return (HOME / "page.html").read_text(encoding="utf-8").replace("__DATA__", data)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--violations", type=int, default=3)
    parser.add_argument("--others", type=int, default=2)
    parser.add_argument("--out", type=Path, default=OUT)
    args = parser.parse_args(argv)
    if min(args.violations, args.others) < 1:
        parser.error("Both counts must be at least 1.")
    page, secret = build(facts.dev(), args.violations, args.others)
    args.out.mkdir(parents=True, exist_ok=True)
    kept = args.out / "KHONG-GUI-dap-an.json"
    if kept.exists() and json.loads(kept.read_text(encoding="utf-8"))["form"] != page["form"]:
        raise SystemExit(f"{args.out} đã có một phiếu khác. Giữ phiếu đó, hoặc chọn --out khác.")
    (args.out / "Phieu-chuyen-gia.html").write_text(render(page), encoding="utf-8", newline="\n")
    write_json(kept, secret)
    print(f"Phiếu {page['form']}: {len(secret['items'])} hồ sơ, {len(page['readings'])} câu về cách hiểu.")
    print(args.out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
