"""Separate dev-only pilot. No heldout data, simulated replies or auto-generated human labels."""

import json
from collections import defaultdict

from pilot401 import study as old
from src.loan_v3 import common as c
from v5.evidence import parse_json
from v5.graph import DEV_SHA, ROOT, Graph, sha
from v5.pipeline import run
from v39.release import dataset

from .controls import visible
from .publication import publish

ID = "BPIC52"
PEOPLE, READERS, JUDGE = old.PEOPLE, old.READERS, old.JUDGE
ARMS = ("A", "B", "C")
HOME = ROOT / "results/loan" / ID


def packet(person, tasks):
    return {
        "study": ID,
        "person": person,
        "token": c.key(ID, person, tasks),
        "seconds": old.LIMIT // 1000,
        "tasks": tasks,
    }


def task(code, cid, rows):
    g = Graph.build(visible(rows), DEV_SHA)
    events = g.events
    if not all(e.eid and e.time is not None and g.one(e.eid) is e for e in events):
        raise ValueError("Unusable pilot log")
    ordinals = {e.uid: i for i, e in enumerate(events, 1)}
    names = {e.eid: "E" + str(ordinals[e.uid]) for e in events}
    log = [
        {
            "seconds": (e.time - events[0].time) / 1e9,
            "activity": e.act,
            "life": e.life,
            "offer": names.get(e.owner),
            "details": {
                k.removeprefix("case:"): e.values[k]
                for k in old.FIELDS
                if e.values.get(k) is not None
            },
        }
        for e in events
    ]
    row = run(g)["rules"][code]
    info = {
        "trace": row["status"],
        "observed": row["observed"],
        "strict": row["supported"],
    }
    proof = [[ordinals[u] for u in d["citations"]] for d in row["anchors"]]
    return (
        {
            "task": c.key(ID, cid, code),
            "rule": code,
            "question": old.QUESTIONS[code],
            "log": log,
        },
        info,
        proof,
    )


def design(pin):
    logs = dataset(None, False)[0]
    excluded = {cid for _, cid in old.assign(logs)}
    selected = old.assign({k: v for k, v in logs.items() if k not in excluded})
    if len({cid for _, cid in selected}) != 22:
        raise ValueError("Expected 22 distinct pilot cases")
    tasks = [task(code, cid, logs[cid]) for code, cid in selected]
    tasks.sort(key=lambda x: c.key(ID, x[0]["task"]))
    packets = {}
    for j, p in enumerate(PEOPLE + READERS):
        trials = []
        for i, (base, status, proof) in enumerate(tasks):
            arm = ARMS[(i + j) % 3] if p in PEOPLE else "blind"
            item = base | {"arm": arm}
            if arm in ("B", "C"):
                item["suggestion"] = status["strict"]
            if arm == "C":
                item["proof"] = proof
                item["needs_coverage"] = (
                    status["observed"] == "SATISFIED" and status["strict"] == "UNKNOWN"
                )
            trials.append(item)
        trials.sort(key=lambda t: c.key(ID, p, t["task"]))
        if p in PEOPLE:
            first = next(t for t in trials if t["arm"] == ARMS[j])
            trials.remove(first)
            trials.insert(0, first)
        packets[p] = packet(p, trials)
    return {
        "study": ID,
        "source": pin,
        "dev": DEV_SHA,
        "packets": packets,
        "predictions": {base["task"]: state for base, state, _ in tasks},
    }


def render(pack):
    return old.render(pack).replace(b"BPIC401", ID.encode())


def pages(d):
    files = {p + ".html": render(pack) for p, pack in d["packets"].items()}
    files["P006.html"] = (
        "<!doctype html><html lang='vi'><meta charset='utf-8'><title>BPIC52</title>"
        "<main><h1>BPIC52 · P006</h1><p>Chờ điều phối viên gửi phiếu phân xử riêng khi có bất đồng. "
        "Đánh giá độc lập và không trao đổi đáp án với người đọc.</p></main></html>"
    ).encode()
    return files


def prepare(folder, pin):
    d = design(pin)
    with publish(folder) as dest:
        c.dump(dest / "design.json", d)
        for name, data in pages(d).items():
            (dest / name).write_bytes(data)
        for sub in ("references", "participants"):
            (dest / sub).mkdir()
    return verify(folder, pin)


def verify(folder, pin):
    d = design(pin)
    if c.encode(d) != c.encode(c.read(folder / "design.json")):
        raise ValueError("Study design mismatch")
    for name, data in pages(d).items():
        if sha((folder / name).read_bytes()) != sha(data):
            raise ValueError("Changed participant form")
    return d


def replies(folder, pack):
    data = parse_json((folder / (ID + "-" + pack["person"] + ".json")).read_bytes())
    if (
        not isinstance(data, dict)
        or set(data) != {"study", "person", "token", "answers"}
        or any(data[k] != pack[k] for k in ("study", "person", "token"))
        or not isinstance(data["answers"], list)
    ):
        raise ValueError("Wrong packet")
    out = {}
    for t, a in zip(pack["tasks"], data["answers"], strict=True):
        if (
            not isinstance(a, dict)
            or set(a) != {"task", "label", "ms", "opened", "rows", "confidence"}
            or a["task"] != t["task"]
            or a["task"] in out
            or a["label"] not in old.STATUSES
            or any(type(a[k]) is not int for k in ("ms", "opened", "confidence"))
            or a["opened"] < 0
            or not isinstance(a["rows"], list)
            or any(type(v) is not int or not 1 <= v <= len(t["log"]) for v in a["rows"])
            or len(set(a["rows"])) != len(a["rows"])
        ):
            raise ValueError("Bad answer")
        if a["label"] == "TIMEOUT":
            if a["ms"] != old.LIMIT or a["confidence"] != 0 or a["rows"]:
                raise ValueError("Bad timeout")
        elif (
            not 0 < a["ms"] < old.LIMIT
            or not 1 <= a["confidence"] <= 5
            or (not a["rows"] and a["label"] not in ("INACTIVE", "UNKNOWN"))
        ):
            raise ValueError("Invalid measurements or evidence")
        out[t["task"]] = a
    return out


def compare(folder, d):
    a, b = [replies(folder / "references", d["packets"][p]) for p in READERS]
    if a == b:
        raise ValueError("Identical reader submissions, including timings")
    labels = {}
    disputes = []
    disagreements = 0
    for t in d["packets"][READERS[0]]["tasks"]:
        k = t["task"]
        if a[k]["label"] != b[k]["label"] or a[k]["label"] == "TIMEOUT":
            disputes.append(t)
        else:
            choices = sorted({tuple(sorted(x[k]["rows"])) for x in (a, b)})
            disagreements += len(choices) > 1
            labels[k] = {
                "label": a[k]["label"],
                "alternatives": [list(x) for x in choices],
            }
    return {
        "design": c.key(d),
        "readers": c.key(a, b),
        "labels": labels,
        "citation_disagreements": disagreements,
        "judge": packet(JUDGE, disputes),
    }


def adjudicate(folder, d):
    info = compare(folder, d)
    with publish(folder / "adjudication") as dest:
        c.dump(dest / "comparison.json", info)
        c.dump(dest / "judge.json", info["judge"])
        if info["judge"]["tasks"]:
            (dest / "P006.html").write_bytes(render(info["judge"]))
    return {
        "disputes": len(info["judge"]["tasks"]),
        "citation_disagreements": info["citation_disagreements"],
    }


def resolved(folder, d):
    info = compare(folder, d)
    root = folder / "adjudication"
    if info != c.read(root / "comparison.json") or info["judge"] != c.read(
        root / "judge.json"
    ):
        raise ValueError("Reader results changed")
    decisions = {}
    unresolved = []
    if info["judge"]["tasks"]:
        if (root / "P006.html").read_bytes() != render(info["judge"]):
            raise ValueError("Changed adjudication form")
        decisions = replies(folder / "references", info["judge"])
        for k, a in decisions.items():
            if a["label"] == "TIMEOUT":
                unresolved.append(k)
            else:
                info["labels"][k] = {
                    "label": a["label"],
                    "alternatives": [sorted(a["rows"])],
                }
    return {
        **info,
        "judge": c.key(decisions),
        "disputes": len(decisions),
        "unresolved": unresolved,
    }


def seal(folder, d):
    gold = resolved(folder, d)
    with publish(folder / "sealed") as dest:
        c.dump(dest / "gold.json", gold)
    return {
        "gold": c.digest(folder / "sealed/gold.json"),
        "labels": len(gold["labels"]),
        "unresolved": len(gold["unresolved"]),
    }


def score(folder, d, digest):
    raw = (folder / "sealed/gold.json").read_bytes()
    if sha(raw) != digest or json.loads(raw) != resolved(folder, d):
        raise ValueError("Reference changed")
    gold = json.loads(raw)
    by_arm = defaultdict(list)
    by_task = defaultdict(dict)
    for p in PEOPLE:
        pack = d["packets"][p]
        answers = replies(folder / "participants", pack)
        for t in pack["tasks"]:
            k = t["task"]
            entry = (answers[k], gold["labels"].get(k, {"label": None}))
            by_arm[t["arm"]].append(entry)
            by_task[k][t["arm"]] = entry[0]
    result = {
        "study": ID,
        "design": c.key(d),
        "gold": digest,
        "arms": {k: old.measure(v) for k, v in by_arm.items()},
        "machine": old.machine_results(gold, d["predictions"]),
        "paired": dict(by_task),
        "unresolved": len(gold["unresolved"]),
    }
    with publish(folder / "report") as dest:
        c.dump(dest / "scores.json", result)
    return result
