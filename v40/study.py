"""BPIC40. Separate blind references, adjudication and participant responses."""

from hashlib import sha256

from scipy.optimize import linear_sum_assignment

from src.loan_v3 import common as c
from v38 import model as m
from v38 import study as previous
from v39 import workflow as prior

from . import CODES, HOME, PLAN, workflow
from . import provenance as pv

ID = "BPIC40"
PEOPLE = ("P001", "P002", "P003")
READERS = ("P004", "P005")
JUDGE = "P006"
BASE = c.ROOT / "results/loan" / ID
LIMIT = PLAN["study"]["seconds"] * 1000
STATUSES = ("SATISFIED", "VIOLATION", "INACTIVE", "UNKNOWN", "CONFLICT", "TIMEOUT")
QUESTIONS = previous.QUESTIONS | {
    "R01": "Trước mỗi A_Concept đã có A_Create Application?",
    "R02": "Sau mỗi A_Denied, hồ sơ có tránh được việc chuyển sang A_Pending?",
    "R03": "Sau mỗi O_Accepted, sự kiện liền kề là A_Pending và truy được duy nhất offer đã tạo? Nếu thiếu chuỗi xác nhận, chọn chưa đủ dữ kiện.",
    "R06": "Trước A_Pending, chính offer đã được chấp nhận có từng bị O_Refused? Nếu có, chọn mâu thuẫn. Nếu chỉ thiếu dấu vết từ chối, chọn chưa đủ dữ kiện.",
    "R08": "Sau mỗi A_Accepted có một O_Create Offer hoàn tất?",
    "R10": "Hồ sơ có tránh được việc xuất hiện cả A_Cancelled và A_Pending?",
    "R11": "Tại A_Cancelled, mọi offer đã tạo còn mở đều có O_Cancelled sau đó? Loại các offer đã kết thúc trước đó. Nếu thiếu xác nhận đóng, chọn chưa đủ dữ kiện.",
    "R12": "Trước mỗi A_Validating có W_Call after offers ở trạng thái complete?",
    "R13": "Với hồ sơ Limit raise, sau mỗi A_Create Application có A_Accepted?",
    "R14": "Ở mỗi A_Pending, offer đã được chấp nhận duy nhất trước đó có OfferedAmount > 0 khi tạo?",
    "R15": "Trong 14 ngày trước mỗi A_Cancelled có O_Sent (mail and online)?",
    "R17": "Ở mỗi A_Pending, offer đã được chấp nhận duy nhất trước đó có CreditScore > 0 khi tạo?",
    "R19": "Ở mỗi A_Pending, offer đã được chấp nhận duy nhất trước đó có Selected bằng true khi tạo?",
    "R20": "Có ít nhất một A_Create Application với RequestedAmount > 0?",
    "R21": "Mỗi O_Create Offer đều có MonthlyCost > 0?",
    "R22": "Mọi offer còn mở khi A_Cancelled đều có O_Cancelled trong 30 ngày sau đó? Nếu thiếu xác nhận trong hạn, chọn chưa đủ dữ kiện.",
    "R25": "Sau mỗi A_Validating có W_Call incomplete files ở trạng thái complete trong 30 ngày?",
    "R29": "Khi RequestedAmount > 0, sau mỗi O_Sent (mail and online) đã liên kết với offer, có W_Call after offers hoàn tất ở cùng hồ sơ? Chỉ xét cuộc gọi có mã offer phù hợp hoặc không ghi mã.",
    "R30": "Có ít nhất một O_Create Offer với NumberOfTerms > 0?",
}
TRIGGERS = (
    "A_Concept",
    "A_Denied",
    m.ACCEPT,
    m.CREATED,
    m.CREATED,
    "A_Pending",
    m.ACCEPT,
    "A_Accepted",
    m.CREATE,
    "A_Pending",
    "A_Cancelled",
    "A_Validating",
    "A_Create Application",
    "A_Pending",
    "A_Cancelled",
    m.CANCEL,
    "A_Pending",
    m.SENT,
    "A_Pending",
    "A_Create Application",
    m.CREATE,
    "A_Cancelled",
    "A_Validating",
    m.SENT,
    m.CREATE,
)
FIELDS = (
    "case:RequestedAmount",
    "case:ApplicationType",
    "MonthlyCost",
    "NumberOfTerms",
    "OfferedAmount",
    "CreditScore",
    "Selected",
)


def assign(logs):
    """Sample by observed triggers alone, before invoking any checker."""
    if len(logs) < len(CODES):
        raise ValueError("Insufficient distinct cases")
    pool = sorted(logs)
    costs = []
    for code, trigger in zip(CODES, TRIGGERS, strict=True):

        def eligible(r, code=code, trigger=trigger):
            return (
                (
                    r[m.wf.ACT] == trigger
                    or code == "R10"
                    and r[m.wf.ACT] == "A_Cancelled"
                )
                and (code != "R13" or r.get("case:ApplicationType") == "Limit raise")
                and (
                    code != "R29" or (m.number(r.get("case:RequestedAmount")) or 0) > 0
                )
            )

        costs.append(
            [
                int(c.key(PLAN["seed"], code, cid)[:8], 16)
                if any(map(eligible, logs[cid]))
                else float("inf")
                for cid in pool
            ]
        )
    a, b = linear_sum_assignment(costs)
    return [(CODES[i], pool[j]) for i, j in zip(a, b, strict=True)]


def task(code, cid, rows):
    events = sorted(prior.observations(rows), key=m.chronological)
    ordinals = {e.pos: j for j, e in enumerate(events, 1)}
    names = {e.eid: "E" + str(ordinals[e.pos]) for e in events}
    if (
        len(names) != len(events)
        or None in names
        or any(e.time is None for e in events)
    ):
        raise ValueError("Need uniquely identified, dated pilot events")
    raw = {r["_position"]: r for r in rows}
    log = []
    for e in events:
        details = {
            k.removeprefix("case:"): v
            for k in FIELDS
            if (v := pv.value(raw[e.pos].get(k))) is not None
        }
        log.append(
            {
                "seconds": (e.time - events[0].time) / 1e9,
                "activity": e.act,
                "life": e.life,
                "offer": names.get(e.owner),
                "details": details,
            }
        )
    refs = pv.index(cid, rows, c.CONFIG["dev_sha256"])
    result = workflow.combine(rows, c.CONFIG["dev_sha256"], m.MAIN, refs=refs)["rules"][
        code
    ]
    by_id = {r["uid"]: ordinals[i] for i, r in refs.items()}
    proof = [
        list(dict.fromkeys(by_id[x] for x in a["citations"])) for a in result["anchors"]
    ]
    return (
        {
            "task": c.key(ID, cid, code),
            "rule": code,
            "question": QUESTIONS[code],
            "log": log,
        },
        result["status"],
        proof,
    )


def packet(person, tasks):
    return {
        "study": ID,
        "person": person,
        "token": c.key(ID, person, tasks),
        "seconds": LIMIT // 1000,
        "tasks": tasks,
    }


def design(logs, pin):
    tasks = [task(k, cid, logs[cid]) for k, cid in assign(logs)]
    tasks.sort(key=lambda x: c.key(PLAN["seed"], x[0]["task"]))
    packets = {}
    for j, p in enumerate(PEOPLE + READERS):
        trials = []
        for i, (base, status, proof) in enumerate(tasks):
            arm = PLAN["study"]["arms"][(i + j) % 3] if p in PEOPLE else "blind"
            item = base | {"arm": arm}
            if arm in ("B", "C"):
                item["suggestion"] = status
            if arm == "C":
                item["proof"] = proof
            trials.append(item)
        trials.sort(key=lambda x: c.key(PLAN["seed"], p, x["task"]))
        packets[p] = packet(p, trials)
    return {
        "study": ID,
        "source": pin,
        "dev": c.CONFIG["dev_sha256"],
        "packets": packets,
    }


def render(data):
    payload = c.encode(data).replace("<", "\\u003c")
    return (
        (HOME / "reviewer.html")
        .read_text(encoding="utf8")
        .replace("__PACKET__", payload)
        .encode()
    )


def forms(d):
    pages = {p + ".html": render(data) for p, data in d["packets"].items()}
    pages["P006.html"] = (
        """<!doctype html><html lang="vi"><meta charset="utf-8"><title>BPIC40 · P006</title>
    <main style="max-width:42rem;margin:12vh auto;font:20px/1.6 system-ui"><h1>BPIC40 · P006</h1>
    <p>Bạn phụ trách phân xử độc lập. Hiện chưa có câu cần trả lời.</p><p>Chờ điều phối viên gửi phiếu riêng sau khi hai người đọc xong. Chỉ đánh giá những câu họ bất đồng, dựa trên hồ sơ trong phiếu. Không trao đổi với người đọc. Nếu họ đồng ý toàn bộ, bạn không cần làm gì.</p></main></html>"""
    ).encode()
    return pages


def prepare(folder, logs, pin):
    d = design(logs, pin)
    pages = forms(d)
    with c.fresh(folder) as dest:
        for name, data in pages.items():
            (dest / name).write_bytes(data)
        c.dump(dest / "design.json", d)
        for name in ("participants", "references"):
            (dest / name).mkdir()
        (dest / "HUONG_DAN.md").write_bytes(
            (HOME / "pilot.md").read_bytes().replace(b"\r\n", b"\n")
        )
    return {
        "study": ID,
        "design": c.digest(folder / "design.json"),
        "forms": sorted(pages),
    }


def verify(folder, pin, digest):
    d = c.read(c.check_sha(folder / "design.json", digest))
    if d["source"] != pin or d["study"] != ID or d["dev"] != c.CONFIG["dev_sha256"]:
        raise ValueError("Wrong study or version")
    for name, body in forms(d).items():
        c.check_sha(folder / name, sha256(body).hexdigest())
    return d


def replies(folder, pack):
    path = folder / (ID + "-" + pack["person"] + ".json")
    data = c.read(path)
    if (
        not isinstance(data, dict)
        or set(data) != {"study", "person", "token", "answers"}
        or any(data[k] != pack[k] for k in ("study", "person", "token"))
    ):
        raise ValueError("Wrong participant or study")
    out = {}
    if not isinstance(data["answers"], list):
        raise TypeError("Expected a full answer list")
    for t, a in zip(pack["tasks"], data["answers"], strict=True):
        if (
            not isinstance(a, dict)
            or set(a) != {"task", "label", "ms", "opened", "rows", "confidence"}
            or a["task"] != t["task"]
            or a["task"] in out
            or a["label"] not in STATUSES
        ):
            raise ValueError("Bad trial, order or label")
        if (
            any(type(a[k]) is not int for k in ("ms", "opened", "confidence"))
            or not 1 <= a["ms"] <= LIMIT
            or a["opened"] < 0
        ):
            raise ValueError("Invalid trial measurements")
        rows = a["rows"]
        if (
            not isinstance(rows, list)
            or any(type(i) is not int or not 1 <= i <= len(t["log"]) for i in rows)
            or len(set(rows)) != len(rows)
        ):
            raise ValueError("Invalid evidence citations")
        if a["label"] == "TIMEOUT":
            if a["ms"] != LIMIT or a["confidence"] != 0 or rows:
                raise ValueError("Bad timeout")
        elif (
            a["ms"] == LIMIT
            or not 1 <= a["confidence"] <= 5
            or (a["label"] in ("SATISFIED", "VIOLATION", "CONFLICT") and not rows)
        ):
            raise ValueError("Answer needs time, confidence and supporting citations")
        out[t["task"]] = a
    return out


def comparison(folder, d):
    packets = d["packets"]
    a, b = (replies(folder / "references", packets[p]) for p in READERS)
    items = []
    gold = {}
    for t in packets[READERS[0]]["tasks"]:
        k = t["task"]
        if (
            a[k]["label"] != b[k]["label"]
            or a[k]["label"] == "TIMEOUT"
            or sorted(a[k]["rows"]) != sorted(b[k]["rows"])
        ):
            items.append(t)
        else:
            gold[k] = a[k]
    return {
        "input": c.key(a, b),
        "disputes": len(items),
        "agreed": gold,
        "judge": packet(JUDGE, sorted(items, key=lambda t: c.key(JUDGE, t["task"]))),
    }


def adjudicate(folder, d):
    info = comparison(folder, d)
    with c.fresh(folder / "adjudication") as dest:
        c.dump(dest / "comparison.json", info)
        if info["disputes"]:
            (dest / "P006.html").write_bytes(render(info["judge"]))
    return {"disputes": info["disputes"]}


def resolved(folder, d):
    info = comparison(folder, d)
    root = folder / "adjudication"
    if c.encode(info) != c.encode(c.read(root / "comparison.json")):
        raise ValueError("Changed references")
    labels = info["agreed"].copy()
    if info["disputes"]:
        c.check_sha(root / "P006.html", sha256(render(info["judge"])).hexdigest())
        labels.update(replies(folder / "references", info["judge"]))
    return {
        "study": ID,
        "design": c.key(d),
        "references": info["input"],
        "disputes": info["disputes"],
        "labels": labels,
    }


def seal(folder, d):
    gold = resolved(folder, d)
    with c.fresh(folder / "sealed") as dest:
        c.dump(dest / "gold.json", gold)
    return {"gold": c.digest(folder / "sealed/gold.json"), "tasks": len(gold["labels"])}


def measure(items):
    total = sum(a["ms"] for a, g in items)
    scored = [(a, g) for a, g in items if g["label"] in ("SATISFIED", "VIOLATION")]
    correct = sum(a["label"] == g["label"] for a, g in scored)
    return {
        "tasks": len(items),
        "decidable": len(scored),
        "other_reference": len(items) - len(scored),
        "timeouts": sum(a["label"] == "TIMEOUT" for a, g in items),
        "correct": correct,
        "accuracy": correct / len(scored) if scored else None,
        "active_ms": total,
        "correct_per_hour": correct * 3600000 / total if total else None,
        "opens": sum(a["opened"] for a, g in items),
        "exact_citations": sum(set(a["rows"]) == set(g["rows"]) for a, g in scored),
        "correct_with_exact_citations": sum(
            a["label"] == g["label"] and set(a["rows"]) == set(g["rows"])
            for a, g in scored
        ),
    }


def score(folder, d, digest):
    gold = c.read(c.check_sha(folder / "sealed/gold.json", digest))
    if c.encode(gold) != c.encode(resolved(folder, d)):
        raise ValueError("Reference drift")
    arms = {k: [] for k in PLAN["study"]["arms"]}
    pairs = {k: {} for k in gold["labels"]}
    submissions = {}
    for p in PEOPLE:
        pack = d["packets"][p]
        replies_by_task = replies(folder / "participants", pack)
        submissions[p] = c.key(replies_by_task)
        for t in pack["tasks"]:
            k, arm = t["task"], t["arm"]
            a, g = replies_by_task[k], gold["labels"][k]
            arms[arm].append((a, g))
            pairs[k][arm] = {
                "ms": a["ms"],
                "opens": a["opened"],
                "correct": a["label"] == g["label"]
                if g["label"] in ("SATISFIED", "VIOLATION")
                else None,
            }
    if any(set(x) != set(arms) for x in pairs.values()):
        raise ValueError("Unbalanced study")
    result = {
        "pilot_only": True,
        "gold": digest,
        "submissions": submissions,
        "disputes": gold["disputes"],
        "arms": {k: measure(v) for k, v in arms.items()},
        "paired_by_task": pairs,
    }
    with c.fresh(folder / "report") as dest:
        c.dump(dest / "scores.json", result)
    return result["arms"]
