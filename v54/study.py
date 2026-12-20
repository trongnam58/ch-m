"""BPIC54. Offline, time-matched evidence lookup on the frozen development queue."""

from collections import defaultdict
from itertools import permutations
from pathlib import Path
from statistics import median

from pilot401 import study as previous
from src.loan_v3.common import key as case_key
from v5.evidence import parse_json
from v5.graph import DEV_SHA, Graph, encode, key, sha
from v52 import release
from v52.controls import visible
from v52.publication import publish

ID = "BPIC54"
PEOPLE, READERS, JUDGE = previous.PEOPLE, previous.READERS, previous.JUDGE
ARMS = ("unassisted", "trace", "context")
SOURCES = ("dispatch", "call_log", "application")
LIMIT = 90_000
N = 18


def _bytes(value):
    return (encode(value) + "\n").encode()


def _read(path):
    if path.is_symlink() or path.parent.is_symlink() or not path.is_file():
        raise ValueError(f"Expected a regular study file: {path.name}")
    return path.read_bytes()


def _check(path, expected):
    if _read(path) != expected:
        raise ValueError(f"Changed study file: {path.name}")


def _sample(rows, logs):
    # Recompute both prior designs from dev. Never inspect their submissions.
    pool = dict(logs)
    for _ in range(2):
        for _, cid in previous.assign(pool):
            del pool[cid]
    eligible = {case_key(cid): events for cid, events in pool.items()}
    by_rule = defaultdict(list)
    for item in rows:
        if item["tier"] == 0 and item["case_key"] in eligible:
            by_rule[item["rule"]].append(item)
    for code, items in by_rule.items():
        items.sort(key=lambda q: key(ID, code, q["case_key"]))
    # Round-robin across rules, sample without replacement across cases.
    selected = []
    while len(selected) < N:
        before = len(selected)
        for code in sorted(by_rule):
            while by_rule[code]:
                item = by_rule[code].pop()
                log = eligible.pop(item["case_key"], None)
                if log is not None:
                    selected.append(_task(item, log))
                    break
            if len(selected) == N:
                break
        if len(selected) == before:
            raise ValueError("Insufficient distinct dev cases with context")
    return sorted(selected, key=lambda t: key(ID, t["task"]))


def _task(item, rows):
    graph = Graph.build(visible(rows), key("blind-view"))
    events = sorted(graph.events, key=lambda e: e.pos)
    if len(events) != len(rows) or any(
        not e.eid or graph.one(e.eid) is not e or e.time is None for e in events
    ):
        raise ValueError("Ambiguous study rows")
    # Only local ordinals, relative time and allowed attributes leave this scope.
    names = {e.eid: e.pos + 1 for e in events}
    log = [
        {
            "seconds": (e.time - events[0].time) / 1e9,
            "activity": e.act,
            "life": e.life,
            "offer": names.get(e.owner),
            "details": {
                k.removeprefix("case:"): e.values[k]
                for k in previous.FIELDS
                if e.values.get(k) is not None
            },
        }
        for e in events
    ]
    anchors, cues = set(), set()
    for query in item["tasks"]:
        anchor = query["anchor"]
        if anchor is not None:
            if (
                type(anchor) is not int
                or not 1 <= anchor <= len(log)
                or events[anchor - 1].uid != query["event"]
            ):
                raise ValueError("Misaligned queue anchor")
            anchors.add(anchor)
        for cue, row in query["context"]:
            if type(row) is not int or not 1 <= row <= len(log):
                raise ValueError("Bad context row")
            cues.add((row, cue))
    if not anchors or not cues:
        raise ValueError("Study needs anchor and context")
    code = item["rule"]
    return {
        "task": key(ID, item["case_key"], code),
        "rule": code,
        "question": previous.QUESTIONS[code].split(" Nếu")[0],
        "log": log,
        "anchors": sorted(anchors),
        "cues": sorted(cues),
    }


def _packet(design, person, tasks):
    return {
        "study": ID,
        "person": person,
        "token": key(design, person, tasks),
        "limit": LIMIT,
        "tasks": tasks,
    }


def _assign(design, tasks):
    packs = {}
    orders = list(permutations(ARMS))
    for j, person in enumerate(PEOPLE + READERS):
        trials = []
        for i in range(N):
            block, slot = divmod(i, 3)
            arm = orders[block][(slot + j) % 3] if person in PEOPLE else "blind"
            t = tasks[3 * block + (slot - j) % 3]
            public = {k: t[k] for k in ("task", "rule", "question", "log")}
            if arm in ("trace", "context"):
                public["anchors"] = t["anchors"]
            if arm == "context":
                public["cues"] = t["cues"]
            trials.append(public | {"arm": arm})
        if person in READERS:
            trials.sort(key=lambda t: key(ID, person, t["task"]))
        packs[person] = _packet(design, person, trials)
    return packs


def _design(dev_dir, pin):
    if dev_dir.name != "dev" or dev_dir.is_symlink() or not pin:
        raise ValueError("Requires pinned dev output")
    raw = _read(dev_dir / "queue.jsonl")
    manifest = parse_json(_read(dev_dir / "manifest.json"))
    if manifest["split"] != "dev" or manifest["files"]["queue.jsonl"] != sha(raw):
        raise ValueError("Dev queue mismatch")
    logs, sample = release.load("dev", False)
    if sample["source"] != DEV_SHA:
        raise ValueError("Unexpected log source")
    tasks = _sample(map(parse_json, raw.splitlines()), logs)
    design = {
        "study": ID,
        "lock": pin,
        "dev": DEV_SHA,
        "queue_sha256": sha(raw),
        "tasks": [key(t) for t in tasks],
        "limit_ms": LIMIT,
        "arms": ARMS,
    }
    packs = _assign(design, tasks)
    design["packets"] = {p: pack["token"] for p, pack in packs.items()}
    return design, packs


def _page(pack):
    template = Path(__file__).with_name("trial.html").read_text(encoding="utf8")
    return template.replace("__PACKET__", encode(pack).replace("<", "\\u003c")).encode()


def _answers(folder, pack):
    file = folder / f"{ID}-{pack['person']}.json"
    data = parse_json(_read(file))
    if (
        not isinstance(data, dict)
        or set(data) != {"study", "person", "token", "answers"}
        or any(data[k] != pack[k] for k in ("study", "person", "token"))
        or not isinstance(data["answers"], list)
    ):
        raise ValueError("Wrong BPIC54 packet")
    out = {}
    for t, answer in zip(pack["tasks"], data["answers"], strict=True):
        if (
            not isinstance(answer, dict)
            or set(answer) != {"task", "source", "rows", "ms", "hidden"}
            or answer["task"] != t["task"]
            or t["task"] in out
            or type(answer["ms"]) is not int
            or type(answer["hidden"]) is not bool
        ):
            raise ValueError("Invalid response or task order")
        rows = answer["rows"]
        if answer["source"] == "TIMEOUT":
            if rows != [] or answer["ms"] != LIMIT:
                raise ValueError("Invalid timeout")
        elif (
            answer["source"] not in SOURCES
            or not 0 < answer["ms"] < LIMIT
            or not isinstance(rows, list)
            or not 1 <= len(rows) <= 3
            or any(type(r) is not int or not 1 <= r <= len(t["log"]) for r in rows)
            or rows != sorted(set(rows))
        ):
            raise ValueError("Invalid source, citations or time")
        out[t["task"]] = answer
    return out


def _decision(answer):
    return {k: answer[k] for k in ("source", "rows")}


def _compare(home, design, packs):
    a, b = [_answers(home / "references", packs[p]) for p in READERS]
    if a == b:
        raise ValueError("Identical reader responses including times")
    labels, disputes = {}, []
    for task in packs[READERS[0]]["tasks"]:
        k = task["task"]
        if a[k]["source"] == "TIMEOUT" or _decision(a[k]) != _decision(b[k]):
            disputes.append(task)
        else:
            labels[k] = _decision(a[k])
    receipt = {"design": key(design), "readers": key(a, b), "labels": labels}
    return receipt, _packet(receipt, JUDGE, disputes)


def _resolve(home, design, packs):
    receipt, judge = _compare(home, design, packs)
    root = home / "adjudication"
    _check(root / "comparison.json", _bytes(receipt))
    answers = {}
    if judge["tasks"]:
        _check(root / f"{JUDGE}.html", _page(judge))
        answers = _answers(home / "references", judge)
    labels = receipt["labels"].copy()
    labels.update(
        {k: _decision(a) for k, a in answers.items() if a["source"] != "TIMEOUT"}
    )
    return receipt | {
        "judge": key(answers),
        "disputes": len(answers),
        "labels": labels,
        "unresolved": N - len(labels),
    }


def _metrics(records):
    total = sum(r["ms"] for r in records)
    resolved = sum(r["exact"] is not None for r in records)
    hits = sum(r["exact"] is True for r in records)
    return {
        "tasks": len(records),
        "resolved": resolved,
        "timeouts": sum(r["timeout"] for r in records),
        "hidden": sum(r["hidden"] for r in records),
        "total_ms": total,
        "median_ms": median(r["ms"] for r in records),
        "source_matches": sum(r["source_match"] is True for r in records),
        "exact_matches": hits,
        "exact_rate": hits / resolved if resolved else None,
        "exact_per_hour": hits * 3_600_000 / total if resolved else None,
    }


def _score(home, packs, gold, digest):
    _check(home / "sealed/gold.json", _bytes(gold))
    if digest != sha(_bytes(gold)):
        raise ValueError("Missing or wrong gold SHA-256")
    pairs = defaultdict(dict)
    submissions = {}
    for person in PEOPLE:
        pack = packs[person]
        _check(home / f"sealed/{person}.html", _page(pack))
        answers = _answers(home / "participants", pack)
        submissions[person] = key(answers)
        for task in pack["tasks"]:
            k = task["task"]
            a, ref = answers[k], gold["labels"].get(k)
            pairs[k][task["arm"]] = {
                "ms": a["ms"],
                "timeout": a["source"] == "TIMEOUT",
                "hidden": a["hidden"],
                "source_match": a["source"] == ref["source"] if ref else None,
                "exact": _decision(a) == ref if ref else None,
            }
    if len(set(submissions.values())) != len(PEOPLE):
        raise ValueError("Identical participant submissions")
    arms = {arm: _metrics([row[arm] for row in pairs.values()]) for arm in ARMS}
    result = {
        "study": ID,
        "pilot_only": True,
        "gold_sha256": digest,
        "disputes": gold["disputes"],
        "unresolved": gold["unresolved"],
        "arms": arms,
    }
    with publish(home / "report") as dest:
        (dest / "scores.json").write_bytes(
            _bytes(result | {"by_task": pairs, "submissions": submissions})
        )
    return result


def run(mode: str, home: Path, dev_dir: Path, pin: str, gold_sha256: str | None = None):
    """The CLI checks the release lock and all dev artifacts before each mode."""
    if mode not in ("study", "adjudicate", "seal", "score") or home.is_symlink():
        raise ValueError("Invalid pilot mode or path")
    if (mode == "score") != (gold_sha256 is not None):
        raise ValueError("Provide the sealed gold SHA-256 for scoring only")
    design, packs = _design(dev_dir, pin)
    if mode == "study":
        with publish(home) as dest:
            (dest / "design.json").write_bytes(_bytes(design))
            (dest / "references").mkdir()
            (dest / "participants").mkdir()
            for p in READERS:
                (dest / f"{p}.html").write_bytes(_page(packs[p]))
        return {"study": ID, "tasks": N, "readers": READERS, "design": key(design)}
    _check(home / "design.json", _bytes(design))
    for p in READERS:
        _check(home / f"{p}.html", _page(packs[p]))
    if mode != "score" and any((home / "participants").iterdir()):
        raise ValueError("Participant responses before sealing")
    if mode == "adjudicate":
        receipt, judge = _compare(home, design, packs)
        with publish(home / "adjudication") as dest:
            (dest / "comparison.json").write_bytes(_bytes(receipt))
            if judge["tasks"]:
                (dest / f"{JUDGE}.html").write_bytes(_page(judge))
        return {"study": ID, "disputes": len(judge["tasks"])}
    gold = _resolve(home, design, packs)
    if mode == "seal":
        with publish(home / "sealed") as dest:
            (dest / "gold.json").write_bytes(_bytes(gold))
            for p in PEOPLE:
                (dest / f"{p}.html").write_bytes(_page(packs[p]))
        return {
            "study": ID,
            "gold_sha256": sha(_bytes(gold)),
            "unresolved": gold["unresolved"],
            "participants": PEOPLE,
        }
    return _score(home, packs, gold, gold_sha256)
