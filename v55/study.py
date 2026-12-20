"""BPIC55. Independent technical readings first, optional model comparison last."""

from collections import Counter, defaultdict
from pathlib import Path
from statistics import median

from src.loan_v3.common import key as case_key
from v5.evidence import parse_json
from v5.graph import ACT, DEV_SHA, Graph, encode, key, sha
from v52 import release
from v52.controls import visible
from v52.publication import publish
from v54.study import JUDGE, PEOPLE, READERS, _bytes, _check, _read

ID = "BPIC55"
LIMIT = 120_000
ARMS = ("log", "trigger", "candidates")
LABELS = ("SATISFIED", "VIOLATION", "UNKNOWN", "CONFLICT", "INACTIVE")
REFER = ("UNKNOWN", "CONFLICT")
SOURCES = ("application", "offers", "dispatch", "call_log", "credit", "costs")
TRIGGER = {
    "R12": "A_Validating",
    "R15": "A_Cancelled",
    "R17": "A_Pending",
    "R20": "A_Create Application",
    "R21": "O_Create Offer",
}
SENT = "O_Sent (mail and online)"
CREATED = "O_Create Offer"
CANDIDATES = {
    "R12": (
        "A_Create Application",
        CREATED,
        SENT,
        "O_Sent (online only)",
        "W_Call after offers",
    ),
    "R15": (CREATED, SENT, "O_Sent (online only)"),
    "R17": (CREATED, "O_Accepted"),
    "R20": (),
    "R21": ("O_Created",),
}
FIELDS = {
    "R12": (),
    "R15": (),
    "R17": ("CreditScore",),
    "R20": ("case:RequestedAmount",),
    "R21": ("MonthlyCost", "OfferedAmount"),
}
QUESTIONS = {
    "R12": (
        "Với mỗi A_Validating, cần chuỗi hoàn tất theo thời gian tăng nghiêm ngặt "
        "A_Create Application duy nhất → O_Create Offer → W_Call after offers → A_Validating. "
        "Nếu có bất kỳ lần gửi nào trong hồ sơ, kể cả sau A_Validating, "
        "cần ít nhất một O_Sent hoàn tất (chấp nhận cả "
        "hai kênh), liên kết với đúng offer sau khi tạo và trước cuộc gọi. "
        "Thiếu mốc thì chọn chưa đủ dữ kiện."
    ),
    "R15": (
        "Trong 14 ngày (1.209.600 giây) trước mỗi A_Cancelled, hồ sơ phải có O_Sent "
        "(mail and online) hoàn tất, liên kết duy nhất tới O_Create Offer hoàn tất "
        "trước lần gửi. Xét toàn hồ sơ. Gửi ngoài hạn hoặc chỉ trực tuyến không đủ "
        "để xác nhận. Thiếu bằng chứng không chứng minh vi phạm."
    ),
    "R17": (
        "Với mỗi A_Pending, truy ngược O_Accepted duy nhất trước đó tới đúng O_Create "
        "Offer. Kiểm tra CreditScore lúc tạo. Dương là đạt, âm là mâu thuẫn. "
        "Điểm 0 chưa rõ ý nghĩa hoặc thiếu dữ liệu thì chọn chưa đủ dữ kiện. "
        "Nếu nhiều offer đã tạo tại thời điểm chấp nhận, cần xác nhận liên kết độc lập "
        "trước khi kết luận đạt."
    ),
    "R20": (
        "Kiểm tra RequestedAmount của hồ sơ trên tất cả các dòng và tại A_Create "
        "Application. Các giá trị ghi nhận khác nhau là mâu thuẫn. Cần số tiền "
        "nhất quán và dương. Thiếu hoặc không dương thì chọn chưa đủ dữ kiện."
    ),
    "R21": (
        "Kiểm tra MonthlyCost của mọi O_Create Offer được ghi nhận. Nếu cả MonthlyCost "
        "và OfferedAmount cùng không dương trên một lần tạo thì chọn mâu thuẫn. Một giá trị MonthlyCost "
        "đáng tin cậy ≤ 0 là vi phạm kỹ thuật. Mọi lần tạo phải có giá trị dương "
        "để kết luận đạt. Thiếu dữ liệu mà chưa có phản ví dụ thì chưa đủ dữ kiện."
    ),
}
N = len(TRIGGER) * len(ARMS)


def _sample(logs):
    """Use activation names only. Do not look at assignments, queues or predictions."""
    pool = dict(logs)
    for cycle in range(len(ARMS)):
        for code, trigger in TRIGGER.items():
            candidates = [
                cid
                for cid, rows in pool.items()
                if any(r[ACT] == trigger for r in rows)
            ]
            if not candidates:
                raise ValueError("Insufficient distinct dev applications")
            cid = min(candidates, key=lambda c: key(ID, code, cycle, c))
            rows = pool.pop(cid)
            graph = Graph.build(visible(rows), key("blind-view"))
            events = sorted(graph.events, key=lambda e: e.pos)
            if len(events) != len(rows) or any(
                not e.eid or graph.one(e.eid) is not e or e.time is None for e in events
            ):
                raise ValueError("Ambiguous study event rows")
            ids = {e.eid: e.pos + 1 for e in events}
            log = [
                {
                    "seconds": (e.time - events[0].time) / 1e9,
                    "activity": e.act,
                    "life": e.life,
                    "offer": ids.get(e.owner, "?" if e.owner else None),
                    "attributes": {
                        field.removeprefix("case:"): e.values[field]
                        for field in FIELDS[code]
                        if e.values.get(field) is not None
                    },
                }
                for e in events
            ]
            yield (
                case_key(cid),
                {
                    "task": key(ID, cid, code),
                    "rule": code,
                    "question": QUESTIONS[code],
                    "log": log,
                },
            )


def _trial(task, arm):
    # Attention aids depend solely on event names and field presence.
    code = task["rule"]
    shown = dict(task, arm=arm)
    if arm in ("trigger", "candidates"):
        shown["triggers"] = [
            i for i, e in enumerate(task["log"], 1) if e["activity"] == TRIGGER[code]
        ]
    if arm == "candidates":
        shown["related"] = [
            i
            for i, e in enumerate(task["log"], 1)
            if e["activity"] in CANDIDATES[code] or e["attributes"]
        ]
    return shown


def _packet(design, person, tasks):
    return {
        "study": ID,
        "person": person,
        "token": key(design, person, tasks),
        "limit": LIMIT if person in PEOPLE else None,
        "tasks": tasks,
    }


def _design(dev_dir, pin):
    if dev_dir.name != "dev" or dev_dir.is_symlink() or not pin:
        raise ValueError("Requires frozen dev artifacts")
    manifest = parse_json(_read(dev_dir / "manifest.json"))
    if manifest.get("split") != "dev":
        raise ValueError("Unexpected study split")
    logs, sample = release.load("dev", False)
    if sample["source"] != DEV_SHA:
        raise ValueError("Unexpected development log")
    pairs = list(_sample(logs))
    design = {
        "study": ID,
        "lock": pin,
        "dev": DEV_SHA,
        "decisions_sha256": manifest["files"]["decisions.jsonl"],
        "limit": LIMIT,
        "arms": ARMS,
        "index": {t["task"]: [cid, t["rule"]] for cid, t in pairs},
    }
    packs = {}
    for j, p in enumerate(PEOPLE + READERS):
        tasks = []
        for i, (_, t) in enumerate(pairs):
            cycle, pos = divmod(i, len(TRIGGER))
            arm = ARMS[(cycle + pos + j) % 3] if p in PEOPLE else "blind"
            tasks.append(_trial(t, arm))
        if p in READERS:
            tasks.sort(key=lambda t: key(ID, p, t["task"]))
        packs[p] = _packet(design, p, tasks)
    design["packets"] = {p: pack["token"] for p, pack in packs.items()}
    return design, packs


def _page(pack):
    html = Path(__file__).with_name("form.html").read_text(encoding="utf8")
    return html.replace("__PACKET__", encode(pack).replace("<", "\\u003c")).encode()


def _answers(home, pack):
    folder = "participants" if pack["person"] in PEOPLE else "references"
    path = home / folder / f"{ID}-{pack['person']}.json"
    data = parse_json(_read(path))
    if (
        not isinstance(data, dict)
        or set(data) != {"study", "person", "token", "answers"}
        or any(data[k] != pack[k] for k in ("study", "person", "token"))
        or not isinstance(data["answers"], list)
    ):
        raise ValueError("Wrong BPIC55 packet")
    out = {}
    for t, a in zip(pack["tasks"], data["answers"], strict=True):
        if (
            not isinstance(a, dict)
            or set(a) != {"task", "label", "source", "rows", "ms", "hidden"}
            or a["task"] != t["task"]
            or a["task"] in out
            or type(a["ms"]) is not int
            or not 0 < a["ms"] < 2**53
            or type(a["hidden"]) is not bool
        ):
            raise ValueError("Invalid task order or duration")
        label, rows = a["label"], a["rows"]
        if label == "TIMEOUT":
            if (
                not pack["limit"]
                or a["ms"] != LIMIT
                or rows != []
                or a["source"] is not None
            ):
                raise ValueError("Invalid timeout")
        elif (
            label not in LABELS
            or a["source"] not in SOURCES
            or (pack["limit"] and a["ms"] >= LIMIT)
            or not isinstance(rows, list)
            or not rows
            or any(type(r) is not int or not 1 <= r <= len(t["log"]) for r in rows)
            or rows != sorted(set(rows))
        ):
            raise ValueError("Invalid technical response")
        out[a["task"]] = a
    return out


def _decision(a):
    return {k: a[k] for k in ("label", "source", "rows")}


def _compare(home, design, packs):
    a, b = [_answers(home, packs[p]) for p in READERS]
    if a == b:
        raise ValueError("Identical reader responses including timing")
    agreed, disputes = {}, []
    for t in packs[READERS[0]]["tasks"]:
        k = t["task"]
        if _decision(a[k]) == _decision(b[k]):
            agreed[k] = _decision(a[k])
        else:
            disputes.append(t)
    matches = {
        field: sum(a[k][field] == b[k][field] for k in a)
        for field in ("label", "source", "rows")
    }
    left, right = [Counter(v["label"] for v in d.values()) for d in (a, b)]
    expected = sum(left[x] * right[x] for x in LABELS) / N**2
    observed = matches["label"] / N
    receipt = {
        "design": key(design),
        "readers": [key(a), key(b)],
        "labels": agreed,
        "agreement": {
            "tasks": N,
            "matches": matches,
            "label_rate": observed,
            "label_kappa": (observed - expected) / (1 - expected)
            if expected < 1
            else None,
            "exact": len(agreed),
            "disputes": len(disputes),
        },
        "reader_ms": {k: a[k]["ms"] + b[k]["ms"] for k in a},
        "reader_hidden": sum(x["hidden"] for d in (a, b) for x in d.values()),
    }
    return receipt, _packet(receipt, JUDGE, disputes)


def _resolve(home, design, packs):
    receipt, judge = _compare(home, design, packs)
    root = home / "adjudication"
    _check(root / "private/comparison.json", _bytes(receipt))
    answers = {}
    if judge["tasks"]:
        _check(root / f"{JUDGE}.html", _page(judge))
        answers = _answers(home, judge)
    elif (home / "references" / f"{ID}-{JUDGE}.json").exists():
        raise ValueError("Unexpected adjudication response")
    labels = receipt["labels"] | {k: _decision(a) for k, a in answers.items()}
    judge_ms = sum(a["ms"] for a in answers.values())
    total = sum(receipt["reader_ms"].values()) + judge_ms
    return receipt | {
        "labels": labels,
        "judge": key(answers),
        "effort": {
            "reader_ms": sum(receipt["reader_ms"].values()),
            "judge_ms": judge_ms,
            "person_minutes": total / 60000,
            "minutes_per_reference": total / 60000 / N,
            "reader_hidden": receipt["reader_hidden"],
            "judge_hidden": sum(a["hidden"] for a in answers.values()),
            "need_more_evidence": sum(a["label"] in REFER for a in labels.values()),
        },
    }


def _machine(dev_dir, design, gold):
    raw = _read(dev_dir / "decisions.jsonl")
    if sha(raw) != design["decisions_sha256"]:
        raise ValueError("Changed model decisions")
    by_case = {}
    for row in map(parse_json, raw.splitlines()):
        if row["case_key"] in by_case:
            raise ValueError("Duplicate decisions")
        by_case[row["case_key"]] = row["decisions"]
    counts = Counter()
    confusion = defaultdict(Counter)
    for k, (cid, rule) in design["index"].items():
        pred = by_case.get(cid, {}).get(rule)
        if pred not in LABELS:
            raise ValueError("Invalid or missing decision")
        ref = gold["labels"][k]["label"]
        confusion[ref][pred] += 1
        counts["label_matches"] += pred == ref
        counts["human_review_requests"] += pred in REFER
        counts["reviewed_with_definite_reference"] += (
            pred in REFER and ref in LABELS[:2]
        )
        counts["automatic_on_uncertain_reference"] += pred not in REFER and ref in REFER
        counts["automatic_disagreements"] += pred not in REFER and pred != ref
    return {"tasks": N, **counts, "by_reference_then_prediction": dict(confusion)}


def _metrics(records):
    total = sum(r["ms"] for r in records)
    hits = sum(r["exact"] for r in records)
    return {
        "tasks": len(records),
        "label_matches": sum(r["label_match"] for r in records),
        "source_matches": sum(r["source_match"] for r in records),
        "row_matches": sum(r["row_match"] for r in records),
        "exact_matches": hits,
        "exact_rate": hits / len(records),
        "timeouts": sum(r["timeout"] for r in records),
        "hidden": sum(r["hidden"] for r in records),
        "escalations": sum(r["escalate"] for r in records),
        "total_ms": total,
        "median_ms": median(r["ms"] for r in records),
        "minutes_per_exact": total / 60000 / hits if hits else None,
    }


def _score(home, dev_dir, design, packs, gold, digest):
    _check(home / "sealed/gold.json", _bytes(gold))
    if sha(_bytes(gold)) != digest:
        raise ValueError("Wrong reference digest")
    pairs = defaultdict(dict)
    responses = {}
    for p in PEOPLE:
        _check(home / f"sealed/forms/{p}.html", _page(packs[p]))
        answers = _answers(home, packs[p])
        responses[p] = key(answers)
        for task in packs[p]["tasks"]:
            k = task["task"]
            a, ref = answers[k], gold["labels"][k]
            pairs[k][task["arm"]] = {
                "ms": a["ms"],
                "hidden": a["hidden"],
                "timeout": a["label"] == "TIMEOUT",
                "escalate": a["label"] in (*REFER, "TIMEOUT"),
                "label_match": a["label"] == ref["label"],
                "source_match": a["source"] == ref["source"],
                "row_match": a["rows"] == ref["rows"],
                "exact": _decision(a) == ref,
            }
    if len(set(responses.values()) | set(gold["readers"])) != len(PEOPLE + READERS):
        raise ValueError("Duplicated response including timing")
    result = {
        "study": ID,
        "pilot_only": True,
        "gold_sha256": digest,
        "agreement": gold["agreement"],
        "effort": gold["effort"],
        "arms": {arm: _metrics([r[arm] for r in pairs.values()]) for arm in ARMS},
        "machine": _machine(dev_dir, design, gold),
    }
    with publish(home / "report") as dest:
        (dest / "scores.json").write_bytes(
            _bytes(result | {"by_task": pairs, "submissions": responses})
        )
    return result


def run(mode: str, home: Path, dev_dir: Path, pin: str, gold_sha256: str | None = None):
    if (
        home.is_symlink()
        or mode not in ("study", "adjudicate", "seal", "score")
        or (mode == "score") != (gold_sha256 is not None)
    ):
        raise ValueError("Invalid BPIC55 options")
    design, packs = _design(dev_dir, pin)
    if mode == "study":
        with publish(home) as dest:
            (dest / "design.json").write_bytes(_bytes(design))
            (dest / "participants").mkdir()
            (dest / "references").mkdir()
            for p in READERS:
                (dest / f"{p}.html").write_bytes(_page(packs[p]))
        return {"study": ID, "tasks": N, "design": key(design), "readers": READERS}
    _check(home / "design.json", _bytes(design))
    for p in READERS:
        _check(home / f"{p}.html", _page(packs[p]))
    if mode != "score" and any((home / "participants").iterdir()):
        raise ValueError("Responses before reference seal")
    if mode == "adjudicate":
        receipt, judge = _compare(home, design, packs)
        with publish(home / "adjudication") as dest:
            (dest / "private").mkdir()
            (dest / "private/comparison.json").write_bytes(_bytes(receipt))
            if judge["tasks"]:
                (dest / f"{JUDGE}.html").write_bytes(_page(judge))
        return {"study": ID, **receipt["agreement"]}
    gold = _resolve(home, design, packs)
    if mode == "seal":
        with publish(home / "sealed") as dest:
            (dest / "forms").mkdir()
            (dest / "gold.json").write_bytes(_bytes(gold))
            for p in PEOPLE:
                (dest / f"forms/{p}.html").write_bytes(_page(packs[p]))
        return {
            "study": ID,
            "gold_sha256": sha(_bytes(gold)),
            "participants": PEOPLE,
            "agreement": gold["agreement"],
            "effort": gold["effort"],
        }
    return _score(home, dev_dir, design, packs, gold, gold_sha256)
