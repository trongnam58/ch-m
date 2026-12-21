"""Import the two BPIC84 round 01 answer sheets without running a predictor.

Usage: python -m research.bpic84_forms.intake DIRECTORY_WITH_BOTH_TXTS OUTPUT
The destination is new per reader. Keep it private and separate from code.
"""

import argparse
import hashlib
import json
import re
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
RESULTS = HERE.parents[1] / "results/loan/workflow_v84"
SYN = HERE / "Phieu_BPIC84_01.txt"
REAL = RESULTS / "Phieu_BPIC2017_that_01.txt"
STATES = {
    "D": "SATISFIED",
    "V": "VIOLATION",
    "T": "UNKNOWN",
    "K": "INACTIVE",
    "M": "CONFLICT",
}
KINDS = {"E": "exact", "S": "status", "X": "withheld"}
B = (
    "UNASSESSED",
    "OUTSIDE_PILOT",
    "NEED_SCOPE",
    "NEED_PARTY",
    "EXEMPT_SUPPLIER",
    "DISTANCE_CONDITION_INACTIVE",
    "NEED_CONDITIONS",
    "NEED_EVIDENCE",
    "FORM_RECORDED",
    "REVIEW_MISSING_FORM",
    "MISSING_REFERENCE",
)
FOLLOW = {f"B{i}": v for i, v in enumerate(B)}
REFS = {"5", "5(1)", "5(3)", "5(6)", "7", "8(1)", "14(1)"}
ANSWER = re.compile(r"^\[(H?\d{2})\]")


def require(condition, why):
    if not condition:
        raise ValueError(why)


def read_lines(data):
    return data.decode("utf-8-sig").splitlines()


def answers(template, filled, *, notes=None, pending=None):
    """Allow notes immediately after a response, never changes to the log."""

    def lines(data):
        return [s.strip() for s in read_lines(data) if s.strip()]

    original, returned = lines(template), lines(filled)
    out = {}
    pos = 0
    prior = None
    latest = None
    footer = False
    for i, src in enumerate(original):
        if pos >= len(returned):
            raise ValueError("Thiếu dòng trong phiếu")
        if latest:
            while (
                pos < len(returned)
                and returned[pos] != src
                and re.match(r"(?i)^(?:note\b|ghi chú\b|lý do\b)", returned[pos])
                and returned[pos] not in original
            ):
                if notes is not None:
                    notes.setdefault(latest, []).append(returned[pos])
                pos += 1
        require(pos < len(returned), "Thiếu dòng trong phiếu")
        m = ANSWER.match(src)
        if not m:
            if prior or footer:
                while pos < len(returned) and returned[pos] != src:
                    note = returned[pos]
                    require(
                        not ANSWER.match(note)
                        and not re.match(
                            r"^(?:E\d+ \[|H\d+ +\||G\d+ +\||[A-Z]\d+ +\d\d/)", note
                        ),
                        "Thay đổi cấu trúc phiếu",
                    )
                    if notes is not None:
                        notes.setdefault(prior or "general", []).append(note)
                    pos += 1
            require(
                pos < len(returned) and src == returned[pos],
                f"Đề bài thay đổi ở dòng {i + 1}",
            )
            prior = None
            footer = src.startswith("Ghi chú thêm")
            pos += 1
            continue
        item = m[1]
        if prior:
            while pos < len(returned) and not ANSWER.match(returned[pos]):
                if notes is not None:
                    notes.setdefault(prior, []).append(returned[pos])
                pos += 1
        require(pos < len(returned) and item not in out, f"Thiếu hoặc trùng {item}")

        def literal(part):
            return (
                r"\s+".join(re.escape(x) for x in part.strip().split())
                .replace(r"\s+\|", r"\s*\|")
                .replace(r"\|\s+", r"\|\s*")
            )

        pattern = r"\s*(.*?)\s*".join(literal(p) for p in src.split("___"))
        match = re.fullmatch(pattern, returned[pos])
        require(match is not None, f"{item} sai cấu trúc")
        fields = [v.strip() for v in match.groups()]
        require(all("|" not in v for v in fields), f"{item} thừa trường")
        if any(v in {"", "?", "___"} for v in fields):
            require(pending is not None, f"{item} cần xem lại")
            pending.append(item)
        out[item] = fields
        pos += 1
        latest = prior = item
        footer = False
    if pos < len(returned):
        require(
            footer and not any(ANSWER.match(s) for s in returned[pos:]), "Dòng thừa"
        )
        if notes is not None:
            notes.setdefault("general", []).extend(returned[pos:])
    require(len(out) == 24, "Cần 24 câu")
    return out


def check_release(status, release, permitted, item):
    require(
        release != "E" or (status in {"D", "V"} and permitted),
        f"{item} mâu thuẫn giữa bằng chứng, trạng thái và quyền",
    )


def split_items(text, domain):
    vals = [x.strip() for x in text.split(",")]
    require(
        len(set(vals)) == len(vals) and set(vals) <= domain, f"Mã sai hoặc trùng {text}"
    )
    return sorted(vals)


def proofs(text, permitted, required):
    if not required:
        require(text == "-", "Phải ghi - khi không có bộ bằng chứng")
        return []
    paths = sorted(split_items(part, permitted) for part in text.split("/"))
    require(len({tuple(p) for p in paths}) == len(paths), "Bộ ID bị lặp")
    require(len({len(p) for p in paths}) == 1, "Độ dài các bộ ID khác nhau")
    return paths


def import_synthetic(template, fields):
    questions = [s for s in read_lines(template) if ANSWER.match(s)]
    docs = json.loads((HERE / "scenarios_01.json").read_text(encoding="utf-8"))
    index = 0
    for doc in docs:
        audience = doc["audience"]
        grant = set(audience["grant"]["events"])
        for w in doc["worlds"]:
            require("expected" not in w, "Tệp tình huống phải để trống đáp án")
            w["expected"] = []
        for rule, request in doc["queries"]:
            for j, world in enumerate(doc["worlds"]):
                index += 1
                tag = f"{index:02d}"
                require(
                    questions[index - 1].startswith(f"[{tag}] {rule} {chr(65 + j)} |"),
                    tag,
                )
                status, b, refs, release, ids = fields[tag]
                require(status in STATES and b in FOLLOW and release in KINDS, tag)
                g = audience["grant"]
                check_release(
                    status,
                    release,
                    request == "explain"
                    and rule in audience["evidence"]
                    and g["role"] == "auditor"
                    and not g["acted"],
                    tag,
                )
                events = {r["EventID"] for r in world["rows"]}
                try:
                    public = proofs(ids, events & grant, release == "E")
                    sources = ["Art" + x for x in split_items(refs, REFS)]
                except ValueError as error:
                    raise ValueError(f"{tag} {error}") from error
                world["expected"].append(
                    {
                        "status": STATES[status],
                        "follow_up": FOLLOW[b],
                        "sources": sources,
                        "kind": KINDS[release],
                        "minimum": len(public[0]) if public else None,
                        "proofs": public,
                    }
                )
    require(index == len(fields) and len(docs) == 12, "Sai số phiên bản")
    return docs


def import_real(template, fields):
    # Keep local aliases. Legal context was not elicited on the BPIC sheet.
    text = template.decode("utf-8-sig").replace("\r\n", "\n")
    refs = dict(re.findall(r"\b(H\d\d) ([a-f0-9]{16})\b", text))
    require(len(refs) == len(set(refs.values())) == 24, "Sai mã tra cứu")
    blocks = re.findall(
        r"^(H\d\d)  \|  (R\d\d)  \|  (.+?)  \|  (\d+)/\d+ [^\n]+\n"
        r"((?:  E\d+ .+\n)+)\[(H\d\d)\]",
        text,
        re.MULTILINE,
    )
    require([b[0] for b in blocks] == list(fields), "Sai thứ tự hồ sơ")
    out = []
    for tag, code, role, count, content, tail in blocks:
        status, private, release, public = fields[tag]
        require(status in STATES and release in KINDS and tail == tag, tag)
        markers = re.findall(r"^  (E\d+) \[([+-])\]", content, re.MULTILINE)
        events = {k for k, _ in markers}
        require(len(markers) == len(events) == int(count), tag)
        allowed = {k for k, flag in markers if flag == "+"}
        check_release(
            status,
            release,
            bool(allowed) and "đối soát" not in role and "đã xử lý" not in role,
            tag,
        )
        try:
            inside = proofs(private, events, status in {"D", "V"})
            visible = proofs(
                private if public == "=" else public, allowed, release == "E"
            )
            require(public != "=" or release == "E", "Dấu = chỉ dành cho E")
            if visible and len(visible[0]) <= len(inside[0]):
                require(
                    all(p in inside for p in visible),
                    "Bộ gửi ngắn bằng hoặc hơn phải có trong bộ nội bộ",
                )
        except ValueError as error:
            raise ValueError(f"{tag} {error}") from error
        out.append(
            {
                "item": tag,
                "rule": code,
                "ref": refs[tag],
                "recipient": role,
                "allowed_shown_ids": sorted(allowed),
                "status": STATES[status],
                "internal_proofs": inside,
                "kind": KINDS[release],
                "proofs": visible,
            }
        )
    return out


def digest(data):
    return hashlib.sha256(data).hexdigest()


def run(folder, output, *, draft=False):
    raw = {p.name: (folder / p.name).read_bytes() for p in (SYN, REAL)}
    syn, real = SYN.read_bytes(), REAL.read_bytes()
    notes = {"synthetic": {}, "bpic2017_dev": {}}
    pending = [] if draft else None
    a = answers(syn, raw[SYN.name], notes=notes["synthetic"], pending=pending)
    b = answers(real, raw[REAL.name], notes=notes["bpic2017_dev"], pending=pending)
    if draft:
        info = {
            "stage": "draft",
            "pending": pending,
            "notes": notes,
            "synthetic": a,
            "bpic2017_dev": b,
        }
        output.mkdir(parents=True, exist_ok=False)
        for name, data in raw.items():
            (output / name).write_bytes(data)
        (output / "draft.json").write_text(
            json.dumps(info, ensure_ascii=False, indent=2), encoding="utf8"
        )
        return {"stage": "draft", "pending": pending}
    docs = import_synthetic(syn, a)
    cases = import_real(real, b)

    def counts(records):
        return {
            "n": len(records),
            "status": Counter(r[0] for r in records.values()),
            "release": Counter(r[-2] for r in records.values()),
        }

    info = {
        "stage": "single_reader_unadjudicated",
        "synthetic": {"families": len(docs), **counts(a)},
        "bpic2017_dev": {
            "event_rows": len(re.findall(rb"^  E\d+ \[", real, re.MULTILINE)),
            **counts(b),
        },
        "inputs": {k: digest(v) for k, v in raw.items()},
        "templates": {
            SYN.name: digest(syn),
            REAL.name: digest(real),
            "scenarios_01.json": digest((HERE / "scenarios_01.json").read_bytes()),
        },
    }
    output.mkdir(parents=True, exist_ok=False)
    originals = output / "originals"
    originals.mkdir()
    for name, data in raw.items():
        (originals / name).write_bytes(data)
    for name, rows in (("synthetic", docs), ("bpic2017_dev", cases)):
        encoded = (json.dumps(rows, ensure_ascii=False, indent=2) + "\n").encode()
        (output / f"{name}.json").write_bytes(encoded)
        info[name]["sha256"] = digest(encoded)
    if any(notes.values()):
        encoded = (json.dumps(notes, ensure_ascii=False, indent=2) + "\n").encode()
        (output / "notes.json").write_bytes(encoded)
        info["notes_sha256"] = digest(encoded)
    (output / "receipt.json").write_text(
        json.dumps(info, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return info


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--draft", action="store_true")
    args = parser.parse_args()
    print(json.dumps(run(args.folder, args.output, draft=args.draft), indent=2))
