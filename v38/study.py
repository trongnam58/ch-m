"""Offline counterbalanced pilot. Only raw independent readers determine reference answers."""

import re
from collections import Counter, defaultdict

from src.loan_v3 import common as c
from src.loan_v32.storage import fresh

from . import CODES, HOME, PLAN, engine, metrics
from . import model as m

QUESTIONS = {
    "R04": "Ngay trước mỗi O_Created có O_Create Offer của cùng offer, không có sự kiện nào xen giữa?",
    "R05": "Sau mỗi O_Created có lần gửi O_Sent (mail and online) của chính offer đó?",
    "R07": "Trước mỗi O_Accepted có lần gửi O_Sent (mail and online) của chính offer đó?",
    "R09": "Sau mỗi O_Create Offer có lần gửi O_Sent (mail and online) của chính offer đó?",
    "R16": "Trong 30 ngày (tối đa 2.592.000 giây) trước mỗi O_Cancelled có O_Sent (mail and online) của chính offer đó?",
    "R18": "Trước mỗi O_Sent (mail and online) có O_Create Offer của chính offer đó với NumberOfTerms lớn hơn 0?",
}
ARMS = PLAN["study"]["arms"]
LIMIT = PLAN["study"]["budget_seconds"]


def render(packet):
    text = c.encode(packet).replace("<", "\\u003c")
    return (
        (HOME / "reviewer.html")
        .read_text(encoding="utf8")
        .replace("__PACKET__", text)
        .encode()
    )


def assign(logs, size, seed):
    if size < 6 or size % 6:
        raise ValueError("Use a multiple of six cases")
    pool = sorted(logs, key=lambda cid: c.key(seed, cid))
    tasks = []
    for i in range(size):
        code = CODES[i % 6]
        acts = m.definition(code)[0]
        cid = next((cid for cid in pool if any(r.act in acts for r in logs[cid])), None)
        if not cid:
            raise ValueError("Insufficient distinct cases for study")
        pool.remove(cid)
        rows = sorted(logs[cid], key=m.chronological)
        ids = {e.eid: f"E{j}" for j, e in enumerate(rows, 1)}
        if len(ids) != len(rows) or None in ids or any(e.time is None for e in rows):
            raise ValueError("Pilot requires dated, identified traces")
        log = [
            {
                "row": j,
                "event": ids[e.eid],
                "act": e.act,
                "life": e.life,
                "terms": e.terms,
                "seconds": (e.time - rows[0].time) / 1e9,
                "owner": ids.get(e.owner),
            }
            for j, e in enumerate(rows, 1)
        ]
        tasks.append(
            (
                {
                    "task": c.key(seed, "pilot", cid, code),
                    "question": QUESTIONS[code],
                    "log": log,
                },
                code,
                rows,
            )
        )
    return sorted(tasks, key=lambda x: c.key(seed, x[0]["task"]))


def assistance(code, rows, github):
    ref = {e.pos: i for i, e in enumerate(rows, 1)}
    b = github(rows)[code]
    obj = engine.object_panel(rows)[code]
    parts = []
    for a in obj["anchors"]:
        reason = (
            "dòng " + str(ref[a["witness"]])
            if a["witness"] is not None
            else a["reason"]
        )
        parts.append(f"{ref[a['anchor']]} → {reason} " + ", ".join(a["requests"]))
    return {
        "A": None,
        "B": b["status"] + " · " + str(b["reason"]),
        "C": obj["status"] + " · " + " | ".join(parts),
    }


def publish(folder, person, tasks, token):
    packet = {"id": person, "token": token, "seconds": LIMIT, "tasks": tasks}
    page = folder / (person + ".html")
    page.write_bytes(render(packet))
    return c.digest(page)


def prepare(folder, pin, logs, github, reviewers, references, size, protocol):
    people = reviewers + references
    if (
        not reviewers
        or len(reviewers) % 3
        or len(references) != 3
        or len(set(people)) != len(people)
        or not all(re.fullmatch("P[0-9]{3,6}", s) for s in people)
        or not protocol.strip()
    ):
        raise ValueError(
            "Use distinct Pnnn pseudonyms, complete triplets and a study protocol ID"
        )
    seed = c.key(pin, protocol)
    questions = assign(logs, size, seed)
    aids = {q["task"]: assistance(code, rows, github) for q, code, rows in questions}
    design = {
        "source": pin,
        "protocol": protocol,
        "references": references,
        "forms": {},
        "tasks": [q for q, _, _ in questions],
    }
    shuffled = sorted(reviewers, key=lambda p: c.key(seed, p))
    with fresh(folder) as dest:
        for i, person in enumerate(shuffled + references[:2]):
            # Within each triple of reviewers each task appears once per arm.
            order = sorted(range(size), key=lambda j: c.key(seed, person, j))
            arms = {
                q["task"]: ARMS[(i + j) % 3] if person in reviewers else "A"
                for j, (q, _, _) in enumerate(questions)
            }
            form = []
            for j in order:
                q = questions[j][0]
                form.append(dict(q, aid=aids[q["task"]][arms[q["task"]]]))
            token = c.key(seed, person, form)
            design["forms"][person] = {
                "arms": arms,
                "order": [x["task"] for x in form],
                "token": token,
                "sha": publish(dest, person, form, token),
            }
        c.dump(dest / "design.json", design)
    return c.digest(folder / "design.json")


def load(folder, pin, digest):
    design = c.read(c.check_sha(folder / "design.json", digest))
    if design["source"] != pin:
        raise ValueError("Study version mismatch")
    for person, form in design["forms"].items():
        c.check_sha(folder / (person + ".html"), form["sha"])
    return design


def answers(path, form, tasks):
    data = c.read(path)
    if set(data) != {"token", "answers"} or data["token"] != form["token"]:
        raise ValueError("Answer form mismatch")
    limits = {q["task"]: len(q["log"]) for q in tasks}
    if [a["task"] for a in data["answers"]] != form["order"]:
        raise ValueError("Incomplete or reordered tasks")
    output = {}
    for a in data["answers"]:
        status = a["status"]
        rows = a["rows"]
        if (
            set(a) != {"task", "rows", "ms", "opened", "confidence", "status"}
            or status not in ("SATISFIED", "VIOLATION", "UNKNOWN", "TIMEOUT")
            or any(type(a[k]) is not int for k in ("ms", "opened", "confidence"))
            or not 0 < a["ms"] <= LIMIT * 1000
            or a["opened"] < 0
            or not isinstance(rows, list)
            or any(type(i) is not int or not 1 <= i <= limits[a["task"]] for i in rows)
            or len(set(rows)) != len(rows)
            or (status in ("SATISFIED", "VIOLATION") and not rows)
            or (
                status == "TIMEOUT"
                and (a["ms"] != LIMIT * 1000 or a["confidence"] or rows)
            )
            or (status != "TIMEOUT" and not 1 <= a["confidence"] <= 5)
        ):
            raise ValueError("Invalid pilot response")
        output[a["task"]] = a
    return output


def reference(design, folder, adjudication, create=False):
    a, b, third = design["references"]
    tasks = design["tasks"]

    def read(person):
        return answers(folder / (person + ".json"), design["forms"][person], tasks)

    first, second = read(a), read(b)
    gold = {}
    disputes = []
    for q in tasks:
        k = q["task"]
        state = first[k]["status"]
        if state == second[k]["status"] and state != "TIMEOUT":
            gold[k] = state
        else:
            disputes.append(q)
    token = c.key(design, first, second)
    if create:
        with fresh(adjudication) as dest:
            if disputes:
                publish(dest, third, disputes, token)
            c.dump(dest / "manifest.json", {"token": token, "n": len(disputes)})
        return len(disputes)
    if c.read(adjudication / "manifest.json") != {"token": token, "n": len(disputes)}:
        raise ValueError("References changed after adjudication")
    if disputes:
        page = adjudication / (third + ".html")
        if page.read_bytes() != render(
            {"id": third, "token": token, "seconds": LIMIT, "tasks": disputes}
        ):
            raise ValueError("Adjudication page changed")
        resolved = answers(
            folder / (third + ".json"),
            {"token": token, "order": [q["task"] for q in disputes]},
            tasks,
        )
        for k, item in resolved.items():
            gold[k] = item["status"] if item["status"] != "TIMEOUT" else "UNRESOLVED"
    return {
        "design": c.key(design),
        "token": token,
        "disputes": len(disputes),
        "labels": gold,
    }


def score(design, folder, gold):
    if gold["design"] != c.key(design):
        raise ValueError("Different study")
    stats = defaultdict(Counter)
    for person, f in design["forms"].items():
        if person in design["references"]:
            continue
        observed = answers(folder / (person + ".json"), f, design["tasks"])
        for k, a in observed.items():
            arm = f["arms"][k]
            state = a["status"]
            truth = gold["labels"][k]
            resolved = truth in ("SATISFIED", "VIOLATION")
            stats[arm].update(
                assigned=1,
                ms=a["ms"],
                opened=a["opened"],
                timeouts=int(state == "TIMEOUT"),
                scorable=int(resolved),
                correct=int(resolved and state == truth),
                decisions=int(resolved and state in ("SATISFIED", "VIOLATION")),
                unsafe=int(truth == "VIOLATION" and state == "SATISFIED"),
                negative=int(truth == "VIOLATION"),
            )
    for s in stats.values():
        s["correct_per_reported_hour"] = metrics.ratio(s["correct"] * 3600000, s["ms"])
        s["coverage"] = metrics.ratio(s["decisions"], s["scorable"])
        s["unsafe_rate"] = metrics.ratio(s["unsafe"], s["negative"])
        s["accuracy"] = metrics.ratio(s["correct"], s["scorable"])
        s["opens_per_task"] = metrics.ratio(s["opened"], s["assigned"])
    return {"pilot_only": True, "disputes": gold["disputes"], "arms": dict(stats)}
