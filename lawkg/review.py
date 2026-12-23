"""What a person reads, decides and signs before a drafted rule may run."""

import hashlib
import json
from collections import Counter
from collections.abc import Mapping
from pathlib import Path

from . import VERSION, readings, source, verify

ROOT = source.ROOT
RESULTS = ROOT / "results" / "loan" / "lawkg"
YES, NO = "có", "không"


def text_sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def code_digest() -> str:
    h = hashlib.sha256()
    for p in sorted((ROOT / "lawkg").glob("*.py")):
        h.update(p.name.encode() + text_sha(p).encode())
    return h.hexdigest()


def every_reading(clauses: Mapping[str, Mapping]) -> dict[str, list[readings.Reading]]:
    """norm id -> readings, for the norms that passed the checks."""
    return {
        key: readings.of(drafted, key)
        for drafted in clauses.values()
        for key, norm in drafted["norms"].items()
        if not norm["problems"]
    }


def say(r: readings.Reading) -> str:
    def group(g: tuple[str, ...]) -> str:
        return " hoặc ".join(f"`{a}`" for a in g)

    first = " và ".join(group(g) for g in r.earlier)
    where = "các bước O_ phải cùng offer" if r.by_offer else "xét chung cả hồ sơ"
    if r.by_offer and not all(a.startswith("O_") for a in r.later):
        where += "; bước sau thuộc cả hồ sơ thì bước trước ở offer nào cũng được"
    when = f'Nếu "{r.condition}": ' if r.condition else ""
    if r.kind == readings.ORDER:
        return f"{when}Mỗi {group(r.later)} phải có {first} xảy ra trước, {where}."
    return f"{when}{group(r.later)} trong {r.days} ngày kể từ mốc muộn hơn của {first}, {where}."


def tally(group: list[readings.Reading], logs: list) -> tuple[dict[str, Counter], Counter]:
    """(verdicts per reading, verdicts all readings share) over the cases."""
    each, shared = {r.id: Counter() for r in group}, Counter()
    for rows in logs:
        observations = [readings.observe(r, rows) for r in group]
        for r, obs in zip(group, observations, strict=True):
            each[r.id][obs.label()] += 1
        shared[readings.combine(observations).label()] += 1
    return each, shared


def _count(c: Counter) -> str:
    return ", ".join(f"{k} {n}" for k, n in c.most_common())


def _handmade() -> dict[str, tuple[str, bool, set[str]]]:
    """clause -> (kind, every event has a trace, activities) as this project wrote it earlier."""
    catalog = json.loads((ROOT / "configs" / "loan_rule_catalog.json").read_text(encoding="utf-8"))
    domain = json.loads((ROOT / "configs" / "loan_domain.json").read_text(encoding="utf-8"))
    out = {}
    for name in source.CLAUSES:
        lists = [set(domain[role]["candidates"]) for role in catalog[name]["roles"]]
        kind = readings.WINDOW if catalog[name]["kind"] == "right" else readings.ORDER
        out[name] = (kind, all(lists), set().union(*lists))
    return out


def compare(clauses: Mapping[str, Mapping]) -> list[dict]:
    """Beside the earlier handwritten catalogue. Agreement between two drafts, not accuracy."""
    out, group = [], every_reading(clauses)
    for name, (kind, traced, acts) in _handmade().items():
        mine = [k for k in clauses.get(name, {"norms": {}})["norms"] if k in group]
        used = {a for k in mine for r in group[k] for a in r.activities}
        out.append(
            {
                "clause": name,
                "kind": any(clauses[name]["norms"][k]["kind"] == kind for k in mine),
                "checkable": bool(used) == traced,
                "shared": sorted(used & acts),
                "only_model": sorted(used - acts) if traced else sorted(used),
                "only_hand": sorted(acts - used) if traced else [],
            }
        )
    return out


def _norm_lines(key: str, norm: Mapping, links: Mapping | None, group: list, logs: list) -> list[str]:
    lines = [f"### {key}", "", f"> {norm['quote']}", ""]
    if norm["problems"]:
        return [
            *lines,
            "**Bị loại**, không qua bước đối chiếu với luật:",
            *(f"- {p}" for p in norm["problems"]),
            "",
        ]
    lines.append(f"- Máy tóm tắt: {norm['meaning']}")
    lines.append(f"- Ai (LLM chọn): {norm['bearer']}. Loại: {norm['modality']}, {norm['kind']}.")
    if norm["condition"]:
        lines.append(f'- Chỉ áp dụng khi: "{norm["condition"]}"')
    if not verify.names(norm["bearer"], norm["quote"]):
        lines.append("- Câu trích không nêu ai phải làm, nên phần này cần người đọc cả điều luật.")
    if rest := verify.limits(norm["quote"], [norm["condition"]]):
        lines.append("- Chữ giới hạn khác, xem có phải điều kiện không: " + ", ".join(f'"{w}"' for w in rest))
    if words := verify.open_words(norm["quote"]):
        lines.append("- Log không quyết được: " + ", ".join(f'"{w}"' for w in words))
    if norm["kind"] == readings.CONTENT and verify.speaks_of_order(norm["quote"]):
        lines.append("- Câu này có chữ về thứ tự hoặc thời hạn nhưng được ghi là nội dung. Xem lại loại.")
    if reason := readings.unsupported(norm):
        return [*lines, f"- **Không kiểm từ log.** {reason}", ""]
    if links is None:
        return [*lines, "- **Chưa nối được với log**: câu trả lời của LLM không qua kiểm tra.", ""]
    for event, words in readings.event_ids(key, norm).items():
        link = links[event]
        found = "; ".join(" hoặc ".join(o["activities"]) for o in link["options"]) or "không có dấu vết"
        need = f" Cần thêm: {link['missing']}" if link["missing"] else ""
        lines.append(f'- "{words}" → {found}.{need}')
    if not group:
        return [*lines, "- **Không kiểm được từ log**: có sự kiện không để lại dấu vết.", ""]
    each, _ = tally(group, logs)
    lines += ["", "| Cách hiểu | Quy tắc | Chưa chứng minh được | Thử trên dev |", "|---|---|---|---|"]
    for r in group:
        lines.append(f"| {r.id} | {say(r)} | {' '.join(r.gaps) or '–'} | {_count(each[r.id])} |")
    return [*lines, ""]


def markdown(state: Mapping, logs: list) -> str:
    clauses, groups = state["clauses"], every_reading(state["clauses"])
    norms = [n for d in clauses.values() for n in d["norms"].values()]
    lines = [
        "# Từ luật đến quy tắc: bản nháp chờ duyệt",
        "",
        (
            f"Mô hình {state['model']} đọc nguyên văn {len(clauses)} khoản của Chỉ thị 2008/48/EC. "
            f"Có {len(norms)} quy phạm, {sum(bool(n['problems']) for n in norms)} bị loại khi đối chiếu với luật. "
            f"{sum(bool(d['first_try']) for d in clauses.values())}/{len(clauses)} khoản qua ngay lần đầu."
        ),
        "",
        (
            "**Chưa quy tắc nào có hiệu lực.** Số ở cột thử chỉ để người duyệt hình dung, trên "
            f"{len(logs)} hồ sơ dev. Đúng thứ tự chỉ mô tả dấu vết. Vẫn cần kiểm tra chứng từ và phạm vi áp dụng."
        ),
        "",
    ]
    _, excluded = source.law_view()
    for entry in excluded:
        edge = entry["edge"]
        lines.append(f"- Đã tách {edge['source']} → {edge['target']} vì dẫn văn bản {entry['document']}.")
    if excluded:
        lines.append("")
    for name, drafted in clauses.items():
        lines += [f"## {name}", ""]
        if cited := source.clause(name).cited_by:
            lines += ["Khoản khác dẫn tới đây, có thể là ngoại lệ, cần đọc: " + ", ".join(cited) + ".", ""]
        for key, norm in drafted["norms"].items():
            lines += _norm_lines(key, norm, drafted["links"], groups.get(key, []), logs)
        if left := verify.missed(source.clause(name).text, list(drafted["norms"].values())):
            lines += [
                "**Câu có nghĩa vụ hoặc quyền mà bản nháp chưa rút ra:**",
                "",
                *(f"- {s}" for s in left),
                "",
            ]
        if not drafted["norms"]:
            lines += ["LLM không trả về quy phạm nào dùng được.", ""]
    lines += [
        "## Bên cạnh bản viết tay cũ của dự án",
        "",
        "Hai bản nháp giống nhau tới đâu, **không phải** độ chính xác. Bản viết tay chưa được chuyên gia duyệt.",
        "",
        "| Khoản | Cùng loại | Cùng ý kiểm được hay không | Hoạt động chung | Chỉ LLM | Chỉ bản tay |",
        "|---|---|---|---|---|---|",
    ]
    for c in compare(clauses):
        cells = [YES if c["kind"] else NO, YES if c["checkable"] else NO]
        cells += [", ".join(c[k]) or "–" for k in ("shared", "only_model", "only_hand")]
        lines.append(f"| {c['clause']} | {' | '.join(cells)} |")
    return "\n".join(lines) + "\n"


def blank(state: Mapping, sha: str) -> dict:
    """The form. `correct`: the norm says what the law says. `approve`: this reading may run."""
    groups = every_reading(state["clauses"])
    return {
        "draft": sha,
        "reviewer": "",
        "norms": {k: {"correct": "", "note": ""} for k in groups},
        "readings": {r.id: {"approve": "", "note": ""} for g in groups.values() for r in g},
    }


def approve(state: Mapping, sha: str, form: Mapping) -> dict:
    """The signed decision, or an error that names what is wrong with the form."""
    expected = blank(state, sha)
    if form.get("draft") != sha:
        raise ValueError("Phiếu này thuộc bản nháp khác.")
    if not str(form.get("reviewer", "")).strip():
        raise ValueError("Ghi tên người duyệt vào reviewer.")
    for part, field in (("norms", "correct"), ("readings", "approve")):
        if not isinstance(form.get(part), dict) or not all(isinstance(v, dict) for v in form[part].values()):
            raise ValueError(f"Phiếu sai cấu trúc ở phần {part}.")
        if form[part].keys() != expected[part].keys():
            raise ValueError(f"Phần {part} không khớp với bản nháp.")
        if open_ := [k for k, v in form[part].items() if v.get(field) not in (YES, NO)]:
            raise ValueError(f"Ghi '{YES}' hoặc '{NO}' cho {field}: {', '.join(open_)}")
    allowed = []
    for key, group in every_reading(state["clauses"]).items():
        chosen = [r for r in group if form["readings"][r.id]["approve"] == YES]
        if chosen and form["norms"][key]["correct"] != YES:
            raise ValueError(f"{key} bị chấm sai luật nên không duyệt được {chosen[0].id}.")
        if bad := [f for r in chosen for f in readings.failures(r)]:
            raise ValueError(f"{key} không qua phản ví dụ: {bad[0]}")
        allowed += [r.id for r in chosen]
    return {
        "version": VERSION,
        "draft": sha,
        "code": code_digest(),
        "reviewer": form["reviewer"].strip(),
        "readings": allowed,
    }
