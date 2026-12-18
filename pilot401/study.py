"""Independent BPIC401 pilot. Never read a system answer when resolving reference labels."""

from hashlib import sha256
from pathlib import Path

from scipy.optimize import linear_sum_assignment

from src.loan_v3 import common as c
from v38 import model as m
from v39 import workflow as prior
from v40 import provenance as pv
from v40 import study as old
from v401 import CODES, workflow
from v401 import PLAN as CORE

HOME = Path(__file__).resolve().parent
ID = CORE["blind"]["study"]
BASE = c.ROOT / "results/loan" / ID
PEOPLE, READERS, JUDGE = old.PEOPLE, old.READERS, old.JUDGE
FIELDS, QUESTIONS, STATUSES = old.FIELDS, old.QUESTIONS, old.STATUSES
TRIGGERS = old.TRIGGERS[: len(CODES)]
PLAN = {"seed": CORE["blind"]["seed"], "study": {"arms": ["A", "B", "C"]}}
LIMIT = old.LIMIT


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
        {
            "trace": result["status"],
            "observed": result["observed"],
            "strict": result["supported"],
            "needs_coverage": result["needs_activation_coverage"],
        },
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
                item["suggestion"] = status["strict"]
            if arm == "C":
                item["proof"] = proof
                item["needs_coverage"] = status["needs_coverage"]
            trials.append(item)
        trials.sort(key=lambda x: c.key(PLAN["seed"], p, x["task"]))
        if p in PEOPLE:
            first = next(t for t in trials if t["arm"] == PLAN["study"]["arms"][j])
            trials.remove(first)
            trials.insert(0, first)
        packets[p] = packet(p, trials)
    return {
        "study": ID,
        "source": pin,
        "dev": c.CONFIG["dev_sha256"],
        "packets": packets,
        "predictions": {base["task"]: status for base, status, _ in tasks},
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
        """<!doctype html><html lang="vi"><meta charset="utf-8"><title>BPIC401 · P006</title>
    <main style="max-width:42rem;margin:12vh auto;font:20px/1.6 system-ui"><h1>BPIC401 · P006</h1>
    <p>Bạn phụ trách phân xử độc lập. Hiện chưa có câu cần trả lời.</p><p>Chờ điều phối viên gửi phiếu riêng sau khi hai người đọc xong. Chỉ đánh giá những câu chưa thống nhất được nhãn, dựa trên hồ sơ trong phiếu. Không trao đổi với người đọc. Nếu họ đồng ý toàn bộ, bạn không cần làm gì.</p></main></html>"""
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


def comparison(folder, d, absent_reader=None):
    packs = d["packets"]
    if absent_reader is not None and absent_reader not in READERS:
        raise ValueError("Invalid reader")
    a, b = (
        replies(folder / "references", packs[p]) if p != absent_reader else {}
        for p in READERS
    )
    if b and len(a) > 1 and all(a[k] == b[k] for k in a):
        raise ValueError(
            "Identical responses including timestamps. Verify independent collection."
        )
    conflicts = []
    agreed = {}
    evidence_disagreements = []
    for t in packs[READERS[0]]["tasks"]:
        k = t["task"]
        if (
            absent_reader
            or a[k]["label"] != b[k]["label"]
            or a[k]["label"] == "TIMEOUT"
        ):
            conflicts.append(t)
            continue
        alternatives = [sorted(a[k]["rows"])]
        if set(a[k]["rows"]) != set(b[k]["rows"]):
            evidence_disagreements.append(k)
            alternatives.append(sorted(b[k]["rows"]))
        agreed[k] = {"label": a[k]["label"], "alternatives": alternatives}
    return {
        "absent_reader": absent_reader,
        "input": c.key(a, b),
        "disputes": len(conflicts),
        "agreed": agreed,
        "citation_disagreements": evidence_disagreements,
        "judge": packet(
            JUDGE, sorted(conflicts, key=lambda t: c.key(JUDGE, t["task"]))
        ),
    }


def anchor(folder):
    return folder.parent / ("." + ID + "-sealed-" + folder.name + ".json")


def adjudicate(folder, d, absent_reader=None):
    if anchor(folder).exists():
        raise FileExistsError("The reference was already sealed")
    info = comparison(folder, d, absent_reader)
    with c.fresh(folder / "adjudication") as dest:
        c.dump(dest / "comparison.json", info)
        if info["disputes"]:
            (dest / "P006.html").write_bytes(render(info["judge"]))
    return {
        "disputes": info["disputes"],
        "citation_disagreements": len(info["citation_disagreements"]),
        "input": info["input"],
    }


def resolved(folder, d, judge_withdrawn=False):
    root = folder / "adjudication"
    absent = c.read(root / "comparison.json")["absent_reader"]
    info = comparison(folder, d, absent)
    remaining = (
        replies(
            folder / "references", d["packets"][next(p for p in READERS if p != absent)]
        )
        if absent
        else {}
    )
    if c.encode(info) != c.encode(c.read(root / "comparison.json")):
        raise ValueError("Reference drift")
    labels = info["agreed"].copy()
    missing = []
    if info["disputes"]:
        c.check_sha(root / "P006.html", sha256(render(info["judge"])).hexdigest())
        judge = {} if judge_withdrawn else replies(folder / "references", info["judge"])
        for t in info["judge"]["tasks"]:
            k = t["task"]
            if (
                k not in judge
                or judge[k]["label"] == "TIMEOUT"
                or (absent and remaining[k]["label"] != judge[k]["label"])
            ):
                missing.append(k)
            else:
                choices = [sorted(judge[k]["rows"])]
                if absent and sorted(remaining[k]["rows"]) not in choices:
                    info["citation_disagreements"].append(k)
                    choices.append(sorted(remaining[k]["rows"]))
                labels[k] = {"label": judge[k]["label"], "alternatives": choices}
    return {
        "absent_reader": absent,
        "study": ID,
        "design": c.key(d),
        "references": info["input"],
        "disputes": info["disputes"],
        "citation_disagreements": info["citation_disagreements"],
        "judge_withdrawn": judge_withdrawn,
        "unresolved": missing,
        "labels": labels,
    }


def seal(folder, d, judge_withdrawn=False):
    if anchor(folder).exists():
        raise FileExistsError("Existing independent receipt")
    gold = resolved(folder, d, judge_withdrawn)
    with c.fresh(folder / "sealed") as dest:
        c.dump(dest / "gold.json", gold)
    info = {
        "gold": c.digest(folder / "sealed/gold.json"),
        "tasks": len(gold["labels"]),
        "unresolved": len(gold["unresolved"]),
    }
    c.dump(anchor(folder), info)
    return info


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
        "exact_citations": sum(
            sorted(a["rows"]) in g["alternatives"] for a, g in scored
        ),
        "correct_with_exact_citations": sum(
            a["label"] == g["label"] and sorted(a["rows"]) in g["alternatives"]
            for a, g in scored
        ),
    }


def machine_results(gold, predictions):
    out = {}
    refs = {
        k: g["label"]
        for k, g in gold["labels"].items()
        if g["label"] in ("SATISFIED", "VIOLATION")
    }
    for field in ("trace", "observed", "strict"):
        answers = {
            k: predictions[k][field]
            for k in refs
            if predictions[k][field] in ("SATISFIED", "VIOLATION")
        }
        correct = sum(refs[k] == val for k, val in answers.items())
        out[field] = {
            "decidable": len(refs),
            "decisions": len(answers),
            "correct": correct,
            "conditional_accuracy": correct / len(answers) if answers else None,
            "coverage": len(answers) / len(refs) if refs else None,
        }
    return out


def score(folder, d, digest, withdrawn=()):
    gold = c.read(c.check_sha(folder / "sealed/gold.json", digest))
    if c.read(anchor(folder))["gold"] != digest or c.encode(gold) != c.encode(
        resolved(folder, d, gold["judge_withdrawn"])
    ):
        raise ValueError("Reference drift")
    if not set(withdrawn) <= set(PEOPLE):
        raise ValueError("Unknown withdrawal")
    arms = {k: [] for k in PLAN["study"]["arms"]}
    pairs = {k: {} for k in d["predictions"]}
    submissions = {}
    for p in PEOPLE:
        if p in withdrawn:
            continue
        pack = d["packets"][p]
        answers = replies(folder / "participants", pack)
        submissions[p] = c.key(answers)
        for t in pack["tasks"]:
            k, arm = t["task"], t["arm"]
            a, g = answers[k], gold["labels"].get(k, {"label": None})
            arms[arm].append((a, g))
            pairs[k][arm] = {
                "ms": a["ms"],
                "opens": a["opened"],
                "correct": a["label"] == g["label"]
                if g["label"] in ("SATISFIED", "VIOLATION")
                else None,
            }
    result = {
        "pilot_only": True,
        "gold": digest,
        "submissions": submissions,
        "withdrawn": sorted(set(withdrawn)),
        "complete_triplets": sum(len(x) == 3 for x in pairs.values()),
        "disputes": gold["disputes"],
        "unresolved": len(gold["unresolved"]),
        "citation_disagreements": len(gold["citation_disagreements"]),
        "machine_vs_blind": machine_results(gold, d["predictions"]),
        "arms": {k: measure(v) for k, v in arms.items()},
        "paired_by_task": pairs,
    }
    with c.fresh(folder / "report") as dest:
        c.dump(dest / "scores.json", result)
    return {k: v for k, v in result.items() if k != "paired_by_task"}
