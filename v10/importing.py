"""Other laws: a file is read into a candidate graph, and everything after it works from that folder.

python -m v10 read FILE --law DIR           the file becomes DIR/law.json, with what could not be placed
python -m v10 propose --law DIR --links T   norms by sentence patterns, offline, and a form to fill in
python -m v10 why NAME --law DIR            from a rule back to the words of the law and who approved it

With --law, nothing is taken from the old policy file, from an old draft or from the six clauses of the
pilot. Only the names of the bank's activities come from outside, and the table that joins them to events.
"""

import json
from collections import Counter
from collections.abc import Mapping, Sequence
from pathlib import Path

from lawkg import propose, readers, relations, source

from . import references, study

LAW = "law.json"
KINDS = ("Article", "Paragraph", "Point", "Subpoint", "Annex", "LegalConcept")


def read(data: bytes, sha256: str | None = None) -> dict:
    """The candidate graph of one file, with every reference resolved inside this edition."""
    made = readers.load(data, sha256)
    with source.using(source.Law(made, Path())):
        nodes, edges = relations.graph(references.links(), {n["id"] for n in made["nodes"]})
        open_ = [
            {"unit": x.source, "at": f"{x.start}-{x.end}", "why": _why(x)} for x in references.unresolved()
        ]
    return {
        **made,
        "nodes": made["nodes"] + [n.to_dict() for n in nodes],
        "edges": made["edges"] + [e.to_dict() for e in edges],
        "unresolved": made["unresolved"] + open_,
    }


def _why(x: references.Link) -> str:
    if x.status == references.reader.MISSING:
        return f"{x.target}{''.join(x.points)} is not in this edition"
    return f"'that provision' most likely means {x.target}; a person has to say"


def save(law: Mapping, folder: Path) -> Path:
    """An older edition in the same folder is kept under its own name."""
    path = folder / LAW
    folder.mkdir(parents=True, exist_ok=True)
    if path.is_file():
        old = json.loads(path.read_text(encoding="utf-8"))["document"]["sha256"]
        if old != law["document"]["sha256"]:
            path.replace(folder / f"law-{old[:12]}.json")
    text = json.dumps(law, ensure_ascii=False, indent=1)
    path.write_text(text + "\n", encoding="utf-8", newline="\n")
    return path


def load(folder: Path) -> source.Law:
    path = folder / LAW
    if not path.is_file():
        raise SystemExit(f"{path} chưa có. Chạy `python -m v10 read <tệp luật> --law {folder}` trước.")
    return source.Law(json.loads(path.read_text(encoding="utf-8")), folder)


def summary(law: Mapping) -> list[str]:
    about, kinds = law["document"], Counter(n["label"] for n in law["nodes"])
    refs = [u for e in law["edges"] if e["type"] in relations.TYPES for u in e["props"]["uses"]]
    effects = Counter(
        u["effect"] for e in law["edges"] if e["type"] == relations.REFERS for u in e["props"]["uses"]
    )
    return [
        f"{about['uid']}, {about['media']}, sha256 {about['sha256'][:16]}. Bản ứng viên, chưa ai xác nhận.",
        ", ".join(f"{kinds[k]} {k}" for k in KINDS),
        f"{len(refs)} chỗ dẫn: " + ", ".join(f"{n} {k}" for k, n in effects.most_common()),
        f"{len(law['unresolved'])} chỗ chưa đọc được hoặc cần người xem, ghi trong mục unresolved.",
    ]


def clauses() -> list[str]:
    """Every article and paragraph with words of its own."""
    return [u for u, t in source.texts().items() if t.strip() and not u.startswith("Annex")]


def proposed(names: Sequence[str], rows: Sequence[Mapping]) -> dict[str, dict]:
    """Drafts by sentence patterns, each marked with the text it was made for."""
    return {n: propose.draft(n, rows) | {"claims": {}, "mark": study.law_mark(n)} for n in names}


def fresh(drafted: Mapping[str, Mapping]) -> tuple[dict, list[str]]:
    """(drafts made for the text as it stands, clauses whose text or ground has changed since)"""
    held = {n: d for n, d in drafted.items() if n in source.texts() and d.get("mark") == study.law_mark(n)}
    return held, [n for n in drafted if n not in held]


def why(name: str, found: Mapping[str, Mapping], form: Mapping, signed: Mapping) -> list[str]:
    """From one candidate back to the edition, the words of the law, the open points and the approval."""
    if name not in found:
        raise SystemExit(f"Không có {name}. Các mã hiện có: {', '.join(list(found)[:20])}")
    x, item = found[name], form.get("items", {}).get(name, {})
    law = source.imported()
    about = law.graph["document"] if law else {"uid": source.title(), "sha256": x["law"]}
    out = [
        f"{name}: {x['type']} của {source.cite(x['clause'])}",
        f"văn bản: {about['uid']}, sha256 {about['sha256']}",
    ]
    out.append(f"câu luật: {x['quote']}")
    for field, at in x.get("places", {}).items():
        where = f"ký tự {at['start']}-{at['end']}" if at["start"] >= 0 else "không có chỗ nào"
        out.append(f"  {field}: {at['status']}, {where}, {at['words'][:80]}")
    if x.get("rule"):
        out.append(f"điều kiện: {x['rule']['condition'] or 'không ghi'}")
    out += [f"còn mở: {d}" for d in x.get("doubts", ())]
    said = item.get("decision") or "chưa quyết định"
    out.append(
        f"duyệt: {said}, người duyệt: {form.get('reviewer') or 'chưa có'}, đang dùng: {'có' if name in signed else 'không'}"
    )
    return out
