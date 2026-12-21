"""Offline, dev-only usability pilot. No generated labels, no participant contact."""

import argparse
import hashlib
import json
import math
import re
from collections import Counter, defaultdict
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory

STUDY = "BPIC82"
CREATE = "O_Create Offer"
SENT = "O_Sent (mail and online)"
ONLINE = "O_Sent (online only)"
CALL = "W_Call after offers"
RULES = {
    "R05": (
        "O_Created",
        (CREATE, SENT),
        "Mỗi O_Created phải có lần gửi mail and online sau đó cho đúng offer.",
    ),
    "R07": (
        "O_Accepted",
        (CREATE, SENT),
        "Mỗi O_Accepted phải có lần gửi mail and online trước đó cho đúng offer.",
    ),
    "R09": (
        CREATE,
        (SENT,),
        "Mỗi O_Create Offer phải có lần gửi mail and online sau đó cho đúng offer.",
    ),
    "R12": (
        "A_Validating",
        ("A_Create Application", CREATE, SENT, ONLINE, CALL),
        (
            "Trước mỗi A_Validating, cần lần tạo hồ sơ và đúng một offer liên quan, "
            "sau đó cuộc gọi hoàn tất. Nếu đã gửi offer trước mốc kiểm tra, cuộc gọi "
            "cần sau lần gửi hợp lệ đầu tiên. Chấp nhận cả hai kênh. "
            "Nhật ký không xác nhận nội dung trao đổi thực."
        ),
    ),
    "R15": (
        "A_Cancelled",
        (CREATE, SENT, ONLINE),
        (
            "Trong 14 × 24 giờ trước mỗi A_Cancelled phải có lần gửi mail and online "
            "của một offer tạo trước lúc gửi."
        ),
    ),
    "R16": (
        "O_Cancelled",
        (CREATE, SENT),
        "Trong 30 × 24 giờ trước mỗi O_Cancelled cần lần gửi mail and online cho đúng offer.",
    ),
    "R17": (
        "A_Pending",
        (CREATE, "O_Accepted"),
        (
            "Mỗi A_Pending cần một offer được chấp nhận duy nhất trước đó, liên kết đúng "
            "lần tạo có CreditScore dương. Điểm 0 chưa rõ, điểm âm hoặc cùng offer "
            "đã bị hủy hay từ chối đến mốc kiểm tra là mâu thuẫn."
        ),
    ),
    "R21": (
        CREATE,
        (),
        (
            "Kiểm tra MonthlyCost dương trên mọi lần tạo offer. Cả MonthlyCost và "
            "OfferedAmount cùng không dương là mâu thuẫn. Cần đối soát dữ liệu tài chính."
        ),
    ),
}
ATTRS = {"R17": ("CreditScore",), "R21": ("MonthlyCost", "OfferedAmount")}
SOURCES = {
    "R12": "Nhật ký điện thoại, sổ gửi và sổ offer",
    "R17": "Hồ sơ tín dụng và sổ offer",
    "R21": "Bảng phí và sổ offer",
}
STATES = ("SATISFIED", "VIOLATION", "UNKNOWN", "CONFLICT", "INACTIVE")
ACTIONS = (
    "close",
    "offers",
    "dispatch",
    "contacts",
    "credit",
    "costs",
    "reconcile",
    "unverifiable",
)
ARMS = ("sql", "kg")
DEFAULT_TESTERS = ("P001", "P002", "P003")
DEFAULT_READERS = ("P004", "P005")
DEFAULT_JUDGE = "P006"
UI = Path(__file__).with_name("study_ui.html")


def _json(data):
    return json.dumps(
        data, ensure_ascii=False, sort_keys=True, allow_nan=False, separators=(",", ":")
    )


def _digest(*parts):
    return hashlib.sha256(_json(parts).encode()).hexdigest()


def _read(path):
    if path.is_symlink() or not path.is_file():
        raise ValueError("Missing or unsafe input " + path.name)
    return json.loads(path.read_text(encoding="utf-8-sig"))


def _write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as stream:
        stream.write((_json(data) + "\n").encode())


@contextmanager
def _publish(dest):
    if dest.exists() or dest.is_symlink():
        raise FileExistsError(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=dest.parent) as tmp:
        stage = Path(tmp) / "stage"
        stage.mkdir()
        yield stage
        if dest.exists() or dest.is_symlink():
            raise FileExistsError(dest)
        stage.rename(dest)


def _designators(testers, readers, judge):
    people = [*testers, *readers, judge]
    if (
        len(testers) < 3
        or len(readers) != 2
        or not all(
            isinstance(p, str) and re.fullmatch(r"P[0-9]{3,6}", p) for p in people
        )
        or len(set(people)) != len(people)
    ):
        raise ValueError(
            "Need distinct aliases for 3+ testers, 2 readers and 1 adjudicator"
        )


def _timestamp(row):
    t = row["time:timestamp"]
    if isinstance(t, str):
        t = datetime.fromisoformat(t)
    if not isinstance(t, datetime) or t.utcoffset() is None:
        raise ValueError("Missing unambiguous pilot timestamp")
    return t.astimezone(UTC)


def _project(rows, code):
    """Only relevant activities, local row/offer aliases, relative time and necessary fields."""
    trigger, others, question = RULES[code]
    events = [row for row in rows if row["concept:name"] in (trigger, *others)]
    if code == "R17":
        accepted = {r.get("OfferID") for r in rows if r["concept:name"] == "O_Accepted"}
        events.extend(
            r
            for r in rows
            if r["concept:name"] in ("O_Cancelled", "O_Refused")
            and r.get("OfferID") in accepted
        )
    events.sort(key=lambda r: (_timestamp(r), r["EventID"]))
    index, owners, entries = {}, {}, []
    for i, row in enumerate(events, 1):
        eid = row["EventID"]
        if type(eid) is not str or not eid or eid in index:
            raise ValueError("Ambiguous EventID in pilot")
        index[eid] = i
        if row["concept:name"] == CREATE:
            owners[eid] = f"O{len(owners) + 1}"
    for row in events:
        act = row["concept:name"]
        owner = row["EventID"] if act == CREATE else row.get("OfferID")
        lifecycle = row["lifecycle:transition"]
        if lifecycle not in {
            "complete",
            "start",
            "suspend",
            "resume",
            "schedule",
            "ate_abort",
            "withdraw",
        }:
            raise ValueError("Unexpected lifecycle")
        values = {}
        if act == CREATE:
            for name in ATTRS.get(code, ()):
                val = row.get(name)
                if val is None or (type(val) is float and math.isnan(val)):
                    val = None
                elif type(val) not in (float, int) or not math.isfinite(val):
                    raise ValueError("Unsupported numeric field")
                values[name] = val
        entries.append(
            {
                "seconds": (_timestamp(row) - _timestamp(events[0])).total_seconds(),
                "activity": act,
                "life": lifecycle,
                "offer": owners.get(owner),
                "values": values,
            }
        )
    if not entries:
        raise ValueError("Empty pilot projection")
    return {"rule": code, "question": question, "events": entries}, index


def _sample(logs):
    """One multi-offer and one single-offer case per rule. No model output used."""
    used = set()
    # Assign the less frequent activation types first.
    order = sorted(
        RULES,
        key=lambda k: sum(
            any(r["concept:name"] == RULES[k][0] for r in rows)
            for rows in logs.values()
        ),
    )
    for code in order:
        for many in (True, False):
            pool = [
                cid
                for cid, rows in logs.items()
                if cid not in used
                and any(r["concept:name"] == RULES[code][0] for r in rows)
                and (sum(r["concept:name"] == CREATE for r in rows) > 1) == many
            ]
            if not pool:
                raise ValueError("Insufficient distinct applications for " + code)
            cid = min(pool, key=lambda c: _digest(STUDY, code, c))
            used.add(cid)
            task, index = _project(logs[cid], code)
            yield cid, code, task, index


def proposal(
    logs, source, testers=DEFAULT_TESTERS, readers=DEFAULT_READERS, judge=DEFAULT_JUDGE
):
    _designators(testers, readers, judge)
    return {
        "study": STUDY,
        "ui_digest": _digest(UI.read_text(encoding="utf-8")),
        "split": "dev",
        "source": source,
        "approved": False,
        "testers": list(testers),
        "readers": list(readers),
        "judge": judge,
        "fields": ["alias", "activity", "lifecycle", "relative_seconds", "offer_alias"],
        "tasks": [
            {
                "application_digest": _digest(STUDY, cid),
                "rule": code,
                "row_count": len(index),
                "numeric_fields": list(ATTRS.get(code, ())),
                "view_digest": _digest(task),
            }
            for cid, code, task, index in _sample(logs)
        ],
        "purpose": "pilot_only",
        "limit_ms": 120000,
    }


def _allocate(tasks, testers):
    # A pair has two distinct cases of the same rule. Swap the SQL recipient across
    # rules and rotate the larger group for odd numbers of participants.
    pairs = sorted(RULES, key=lambda c: _digest(STUDY, "order", c))
    schedules = {}
    for j, person in enumerate(testers):
        arm = {}
        for i, code in enumerate(pairs):
            group = ((j - i) % len(testers)) % 2
            pair = sorted(
                (k for k, t in tasks.items() if t["view"]["rule"] == code),
                key=lambda k: _digest(STUDY, "case", k),
            )
            if len(pair) != 2:
                raise ValueError("Expected one pair per rule")
            for b, k in enumerate(pair):
                arm[k] = ARMS[(group + b + i // len(testers)) % 2]
        # Ensure each tester sees both arms evenly across the first and last halves.
        queues = {
            a: sorted(
                (k for k, chosen in arm.items() if chosen == a),
                key=lambda k: _digest(person, k),
            )
            for a in ARMS
        }
        schedule = []
        for i in range(len(pairs)):
            order = ARMS if (i + j) % 2 == 0 else ARMS[::-1]
            for a in order:
                schedule.append([queues[a][i], a])
        schedules[person] = schedule
    return schedules


def _packet(design, person, disputes=None):
    grant = design["grant"]
    if person in grant["testers"]:
        sequence = design["schedule"][person]
        limit = grant["limit_ms"]
    else:
        if person not in grant["readers"] and person != grant["judge"]:
            raise ValueError("Alias not enrolled")
        if (disputes is not None) != (person == grant["judge"]):
            raise ValueError("Wrong adjudication scope")
        tasks = list(design["tasks"]) if disputes is None else disputes
        sequence = [(k, None) for k in sorted(tasks, key=lambda t: _digest(person, t))]
        limit = None
    views = []
    for k, arm in sequence:
        entry = design["tasks"][k]
        view = {"task": k, **entry["view"]}
        if arm:
            view["highlights"] = entry[arm]
            if arm == "kg":
                view["source_hint"] = SOURCES.get(view["rule"], "Sổ gửi và sổ offer")
        views.append(view)
    data = {"study": STUDY, "person": person, "tasks": views, "limit": limit}
    return {**data, "token": _digest(data, design)}


def _html(packet):
    return (
        UI.read_text(encoding="utf-8")
        .replace("__PACKET__", _json(packet).replace("<", "\\u003c"))
        .encode()
    )


def _emit(folder, packet):
    folder.mkdir(exist_ok=True, parents=True)
    with (folder / (packet["person"] + ".html")).open("xb") as out:
        out.write(_html(packet))


def prepare(home, grant, logs, source, compare):
    expected = proposal(
        logs, source, grant["testers"], grant["readers"], grant["judge"]
    )
    if grant.get("approved") is not True or _json(grant) != _json(
        expected | {"approved": True}
    ):
        raise ValueError(
            "Explicit coordinator approval for these exact dev views required"
        )
    tasks = {}
    for cid, code, task, index in _sample(logs):
        # Both engines see the same authorized view. Never compute aids from
        # non-disclosed events or attributes, even if the output only cites a row.
        allowed = {
            "EventID",
            "OfferID",
            "concept:name",
            "time:timestamp",
            "lifecycle:transition",
        }
        subset = []
        for row in logs[cid]:
            if row["EventID"] not in index:
                continue
            fields = allowed
            if row["concept:name"] == CREATE:
                fields = allowed.union(ATTRS.get(code, ()))
            subset.append(
                {k: row.get(k) for k in fields} | {"case:concept:name": "pilot"}
            )
        if len(subset) != len(index):
            raise ValueError("Non-unique pilot row identifier")
        matched = compare(subset)
        k = _digest(STUDY, "task", task, _digest(cid))[:24]
        entry = {"view": task}
        for arm in ARMS:
            path = matched[arm][code]["evidence"]
            # Never reveal references outside the authorized view, even partially.
            entry[arm] = (
                sorted({index[e] for e in path})
                if all(e in index for e in path)
                else []
            )
        tasks[k] = entry
    design = {
        "grant": grant,
        "tasks": tasks,
        "schedule": _allocate(tasks, grant["testers"]),
        "ui": _digest(UI.read_text(encoding="utf-8")),
    }
    with _publish(home) as temp:
        _write(temp / "private/design.json", design)
        (temp / "inbox").mkdir()
        for p in grant["readers"]:
            _emit(temp / "readers", _packet(design, p))
    return {"study": STUDY, "tasks": len(tasks), "design_sha256": _digest(design)}


def _design(home):
    data = _read(home / "private/design.json")
    if data["ui"] != _digest(UI.read_text(encoding="utf-8")):
        raise ValueError("UI changed after pilot preparation")
    if data["grant"].get("approved") is not True or data["grant"].get("split") != "dev":
        raise ValueError("Invalid approval")
    return data


def _solution(solution, task):
    if (
        set(solution) != {"offers", "rows", "action"}
        or solution["action"] not in ACTIONS
    ):
        raise ValueError("Invalid follow-up action")
    rows, offers = solution["rows"], solution["offers"]
    events = task["events"]
    if (
        type(rows) is not list
        or not rows
        or not all(type(r) is int and 1 <= r <= len(events) for r in rows)
        or len(set(rows)) != len(rows)
    ):
        raise ValueError("Invalid evidence path")
    valid = {e["offer"] for e in events if e["offer"]}
    if (
        type(offers) is not list
        or not all(type(o) is str and o in valid for o in offers)
        or len(set(offers)) != len(offers)
    ):
        raise ValueError("Invalid offer aliases")
    return {
        "rows": sorted(rows),
        "offers": sorted(offers),
        "action": solution["action"],
    }


def _answers(home, folder, packet):
    person = packet["person"]
    page = home / folder / f"{person}.html"
    if page.is_symlink() or page.read_bytes() != _html(packet):
        raise ValueError("Participant page changed")
    submission = _read(home / "inbox" / f"{person}.json")
    answers = submission.get("answers")
    if (
        set(submission) != {"study", "person", "token", "consent", "answers"}
        or submission["consent"] is not True
        or type(answers) is not list
        or any(submission[k] != packet[k] for k in ("study", "person", "token"))
        or len(answers) != len(packet["tasks"])
    ):
        raise ValueError("Incomplete or mismatched submission")
    out = {}
    limit = packet["limit"]
    for answer, task in zip(answers, packet["tasks"], strict=True):
        if (
            set(answer) != {"task", "state", "solutions", "ms", "hidden"}
            or answer["task"] != task["task"]
            or type(answer["hidden"]) is not bool
            or type(answer["ms"]) is not int
            or answer["ms"] < 1
            or type(answer["solutions"]) is not list
        ):
            raise ValueError("Malformed answer or participant timing")
        if answer["state"] == "TIMEOUT":
            if not limit or answer["ms"] != limit or answer["solutions"]:
                raise ValueError("Invalid timeout")
        else:
            if (
                answer["state"] not in STATES
                or not answer["solutions"]
                or (limit and (len(answer["solutions"]) != 1 or answer["ms"] >= limit))
            ):
                raise ValueError("Invalid answer or exceeded time")
        solutions = [_solution(s, task) for s in answer["solutions"]]
        if len(set(map(_json, solutions))) != len(solutions):
            raise ValueError("Duplicate evidence alternative")
        out[task["task"]] = answer | {"solutions": sorted(solutions, key=_json)}
    return out


def _decision(answer):
    return {k: answer[k] for k in ("state", "solutions")}


def _independent(home, design):
    readers = [
        _answers(home, "readers", _packet(design, p))
        for p in design["grant"]["readers"]
    ]
    a, b = readers
    if a == b:
        raise ValueError("Identical submissions including timing")
    agreed = {k: _decision(a[k]) for k in a if _decision(a[k]) == _decision(b[k])}
    disputes = sorted(set(a) - set(agreed))
    state_matches = sum(a[k]["state"] == b[k]["state"] for k in a)
    marginals = [Counter(t["state"] for t in d.values()) for d in readers]
    expected = sum(marginals[0][s] * marginals[1][s] for s in STATES) / len(a) ** 2
    return {
        "design": _digest(design),
        "readers": list(map(_digest, readers)),
        "agreed": agreed,
        "disputes": disputes,
        "state_matches": state_matches,
        "kappa": (state_matches / len(a) - expected) / (1 - expected)
        if expected < 1
        else None,
    }


def adjudicate(home):
    design = _design(home)
    result = _independent(home, design)
    judge = design["grant"]["judge"]
    with _publish(home / "adjudication") as dest:
        _write(dest / "private/comparison.json", result)
        if result["disputes"]:
            _emit(dest, _packet(design, judge, result["disputes"]))
    return {
        "disputes": len(result["disputes"]),
        "state_matches": result["state_matches"],
    }


def _resolve(home, design):
    result = _independent(home, design)
    if _json(result) != _json(_read(home / "adjudication/private/comparison.json")):
        raise ValueError("Independent readings changed")
    judge = design["grant"]["judge"]
    answers = {}
    if result["disputes"]:
        packet = _packet(design, judge, result["disputes"])
        answers = _answers(home, "adjudication", packet)
    elif (home / "inbox" / (judge + ".json")).exists():
        raise ValueError("Unrequested adjudication")
    return {
        "readings": _digest(result),
        "reader_digests": result["readers"],
        "adjudication": _digest(answers),
        "kappa": result["kappa"],
        "disputes": len(result["disputes"]),
        "labels": result["agreed"] | {k: _decision(x) for k, x in answers.items()},
    }


def seal(home):
    design = _design(home)
    gold = _resolve(home, design)
    with _publish(home / "sealed") as dest:
        gold_path = dest / "private/gold.json"
        _write(gold_path, gold)
        digest = hashlib.sha256(gold_path.read_bytes()).hexdigest()
        for p in design["grant"]["testers"]:
            _emit(dest / "forms", _packet(design, p))
    return {"gold_sha256": digest, "tasks": len(gold["labels"]), "pilot_only": True}


def _compare(answer, reference):
    timeout = answer["state"] == "TIMEOUT"
    state = answer["state"] == reference["state"]
    candidate = None if timeout else answer["solutions"][0]
    paths = reference["solutions"]
    result = {
        "ms": answer["ms"],
        "timeout": timeout,
        "hidden": answer["hidden"],
        "state_match": state,
        "exact": state and candidate in paths,
        "false_satisfaction": answer["state"] == "SATISFIED" and not state,
        "missed_violation": reference["state"] == "VIOLATION" and not state,
        "groundless_violation": answer["state"] == "VIOLATION" and not state,
        "unnecessary_referral": (
            answer["state"] in ("UNKNOWN", "CONFLICT")
            and reference["state"] in ("SATISFIED", "VIOLATION")
        ),
    }
    for field in ("offers", "rows", "action"):
        result[field + "_match"] = not timeout and any(
            candidate[field] == s[field] for s in paths
        )
    return result


def _stats(rows):
    counts = {k: sum(row[k] for row in rows) for k in rows[0]}
    return {
        "responses": len(rows),
        **counts,
        "exact_rate": counts["exact"] / len(rows),
        "exact_per_hour": 3600000 * counts["exact"] / counts["ms"],
        "median_ms": median(r["ms"] for r in rows),
    }


def score(home, digest):
    design = _design(home)
    gold = _resolve(home, design)
    path = home / "sealed/private/gold.json"
    if hashlib.sha256(path.read_bytes()).hexdigest() != digest or _read(path) != gold:
        raise ValueError("Missing or changed gold digest")
    results = defaultdict(list)
    pairs = {}
    seen = set(gold["reader_digests"])
    for p in design["grant"]["testers"]:
        answers = _answers(home, "sealed/forms", _packet(design, p))
        token = _digest(answers)
        if token in seen:
            raise ValueError("Duplicated responses including timing")
        seen.add(token)
        pairs[p] = {}
        for k, arm in design["schedule"][p]:
            row = _compare(answers[k], gold["labels"][k])
            results[arm].append(row)
            pairs[p][k] = {
                **row,
                "arm": arm,
                "rule": design["tasks"][k]["view"]["rule"],
            }
    summary = {
        "study": STUDY,
        "pilot_only": True,
        "split": "dev",
        "gold_sha256": digest,
        "estimand": "review support package with identical source data, not backend superiority",
        "different_highlights": sum(
            t["kg"] != t["sql"] for t in design["tasks"].values()
        ),
        "kappa": gold["kappa"],
        "disputes": gold["disputes"],
        "arms": {arm: _stats(results[arm]) for arm in ARMS},
    }
    with _publish(home / "report") as dest:
        _write(dest / "summary.json", summary)
        _write(dest / "private/by_task.json", pairs)
    return summary


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="mode", required=True)
    plan = commands.add_parser("plan")
    plan.add_argument("--out", type=Path, required=True)
    plan.add_argument("--testers", nargs="+", default=DEFAULT_TESTERS)
    plan.add_argument("--readers", nargs=2, default=DEFAULT_READERS)
    plan.add_argument("--judge", default=DEFAULT_JUDGE)
    for name in ("prepare", "adjudicate", "seal", "score"):
        command = commands.add_parser(name)
        command.add_argument("--root", type=Path, required=True)
        if name == "prepare":
            command.add_argument("--grant", type=Path, required=True)
        if name == "score":
            command.add_argument("--gold-sha256", required=True)
    args = parser.parse_args(argv)
    if args.mode in ("plan", "prepare"):
        from v52.release import load

        logs, sample = load("dev", False)
        if args.mode == "plan":
            result = proposal(
                logs, sample["source"], args.testers, args.readers, args.judge
            )
            _write(args.out, result)
            print(_json({"approved": False, "tasks": len(result["tasks"])}))
            return
        from .matched import compare

        out = prepare(args.root, _read(args.grant), logs, sample["source"], compare)
    elif args.mode == "adjudicate":
        out = adjudicate(args.root)
    elif args.mode == "seal":
        out = seal(args.root)
    else:
        out = score(args.root, args.gold_sha256)
    print(_json(out))


if __name__ == "__main__":
    main()
