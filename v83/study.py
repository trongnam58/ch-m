"""BPIC83 offline usability pilot. Only synthetic exercises and authorized dev views."""

from __future__ import annotations

import argparse
import hashlib
from collections import Counter, defaultdict
from decimal import Decimal
from itertools import product
from math import isfinite, isnan
from pathlib import Path
from statistics import mean

from v82 import study as base
from v82.finance import _time
from v82.study import (
    CREATE,
    DEFAULT_JUDGE,
    DEFAULT_READERS,
    DEFAULT_TESTERS,
    _decision,
    _digest,
    _json,
    _publish,
    _read,
    _write,
)

from .semantics import _stamp

STUDY = "BPIC83"
ARMS = ("log", "assisted")
UI = Path(__file__).with_name("study_ui.html")
STRATA = ("dev", "synthetic")


def _challenges():
    """Four independent fictional records. Readers establish the labels blind."""
    from v82.samples import row

    for i, score in enumerate((71, 42)):
        rows = [
            row("a", CREATE, 0, CreditScore=score),
            row("b", "O_Accepted", 5 + i, "a"),
            row("p", "A_Pending", 12 + 2 * i),
        ]
        if i:
            rows.append(row("c", "O_Refused", 9, "a"))
        else:
            rows.append(row("c", "O_Cancelled", 0, "a") | {"time:timestamp": None})
        yield f"score{i}", "R17", rows
    for i, (cost, amount) in enumerate(((None, 1000), (-10, 0))):
        yield (
            f"cost{i}",
            "R21",
            [row("o", CREATE, 0, MonthlyCost=cost, OfferedAmount=amount)],
        )


def _links(rows, task, index):
    """Make missing, dangling and conflicting references distinguishable."""
    events = task["events"]
    owners = {
        eid: events[n - 1]["offer"]
        for eid, n in index.items()
        if events[n - 1]["activity"] == CREATE
    }
    orphans = {}
    for r in rows:
        eid = r["EventID"]
        if eid not in index:
            continue
        e = events[index[eid] - 1]
        owner = r.get("OfferID")
        if type(owner) is float and isnan(owner):
            owner = None
        if owner is not None and not isinstance(owner, str):
            raise ValueError("OfferID must be a string or null")
        owner = (owner or "").strip()
        if not owner:
            ref = None
        elif owner in owners:
            ref = owners[owner]
        else:
            ref = orphans.setdefault(owner, "X" + str(len(orphans) + 1))
        e["reference"] = ref
        if e["activity"] == CREATE:
            e["link"] = "creation" if ref in (None, e["offer"]) else "conflicting"
        else:
            e["offer"] = owners.get(owner)
            e["link"] = (
                "empty" if not ref else "linked" if ref in owners.values() else "orphan"
            )
    return task


def _project(rows, code):
    trigger, others, question = base.RULES[code]
    acts = {trigger, *others}
    if code == "R17":
        acts.update(("O_Cancelled", "O_Refused"))
    items = []
    seen = set()
    for r in rows:
        act = r["concept:name"]
        if act not in acts:
            continue
        eid = r.get("EventID")
        if not isinstance(eid, str) or not eid.strip() or eid in seen:
            raise ValueError("Missing or duplicate event identifier")
        seen.add(eid)
        stamp = _stamp(r.get("time:timestamp"))
        items.append((stamp, eid, r))
    if not items:
        raise ValueError("Empty pilot projection")
    items.sort(key=lambda x: (x[0] is None, x[0], x[1]))
    index = {}
    owners = {}
    events = []
    for stamp, eid, r in items:
        life = r["lifecycle:transition"]
        if life not in {
            "complete",
            "start",
            "suspend",
            "resume",
            "schedule",
            "ate_abort",
            "withdraw",
        }:
            raise ValueError("Unexpected lifecycle")
        act = r["concept:name"]
        if act == CREATE:
            owners[eid] = f"O{len(owners) + 1}"
        fields = {}
        if act == CREATE:
            for key in base.ATTRS.get(code, ()):
                n = r.get(key)
                if type(n) is float and isnan(n):
                    n = None
                if n is not None and (type(n) not in (int, float) or not isfinite(n)):
                    raise ValueError("Invalid numeric value")
                fields[key] = n
        seconds = (
            None if stamp is None else format(Decimal(stamp - items[0][0]) / 10**9, "f")
        )
        events.append(
            {
                "seconds": seconds,
                "activity": act,
                "life": life,
                "offer": owners.get(eid),
                "values": fields,
            }
        )
        index[eid] = len(events)
    return _links(rows, {"rule": code, "question": question, "events": events}, index)


def _sample(logs):
    RULES = base.RULES
    # Preserve BPIC82 selection for a comparable pilot task distribution.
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
            cid = min(pool, key=lambda c: _digest(base.STUDY, code, c))
            used.add(cid)
            yield "dev", cid, _project(logs[cid], code)
    for cid, code, rows in _challenges():
        yield "synthetic", cid, _project(rows, code)


def _aids(view, compare):
    """Rebuild exclusively from the shown fields, never from hidden raw rows."""
    rows = []
    for i, e in enumerate(view["events"], 1):
        stamp = (
            None if e["seconds"] is None else _time(int(Decimal(e["seconds"]) * 10**9))
        )
        rows.append(
            {
                "case:concept:name": "pilot",
                "EventID": e["offer"] if e["activity"] == CREATE else f"E{i}",
                "concept:name": e["activity"],
                "lifecycle:transition": e["life"],
                "time:timestamp": stamp,
                "OfferID": e["reference"],
                **e["values"],
            }
        )
    path = compare(rows)["kg"][view["rule"]]["evidence"]
    index = {r["EventID"]: i for i, r in enumerate(rows, 1)}
    if any(e not in index for e in path):
        raise ValueError("Evidence outside approved view")
    return sorted({index[e] for e in path})


def proposal(
    logs,
    source,
    testers=DEFAULT_TESTERS,
    readers=DEFAULT_READERS,
    judge=DEFAULT_JUDGE,
    *,
    pin,
):
    base._designators(testers, readers, judge)
    return {
        "study": STUDY,
        "approved": False,
        "pin": pin,
        "ui_digest": _digest(UI.read_text(encoding="utf-8")),
        "source": source,
        "purpose": "pilot_only",
        "limit_ms": 120000,
        "testers": list(testers),
        "readers": list(readers),
        "judge": judge,
        "fields": [
            "activity",
            "lifecycle",
            "relative_seconds",
            "offer_alias",
            "reference_alias",
            "link",
        ],
        "tasks": [
            {
                "stratum": s,
                "application_digest": _digest(STUDY, s, cid),
                "rule": v["rule"],
                "row_count": len(v["events"]),
                "numeric_fields": list(base.ATTRS.get(v["rule"], ())),
                "view_digest": _digest(v),
            }
            for s, cid, v in _sample(logs)
        ],
        "arms": list(ARMS),
        "primary": "assisted minus log, task-standardized joint exact rate on dev",
    }


def _balance(pairs, tasks, n):
    """Choose among <=256 pair orientations from visible row counts alone."""
    differences = []
    for a, b in pairs:
        differences.append(
            len(tasks[a]["view"]["events"]) - len(tasks[b]["view"]["events"])
        )

    def cost(flips):
        gaps = [
            sum(
                delta if (j - i) % n % 2 == flip else -delta
                for i, (delta, flip) in enumerate(zip(differences, flips, strict=True))
            )
            for j in range(n)
        ]
        return abs(sum(gaps)), max(map(abs, gaps)), sum(map(abs, gaps))

    return min(product((0, 1), repeat=len(pairs)), key=cost)


def _allocate(tasks, testers):
    """One member of each pair in each arm per person. Rotate excess assignments."""
    pairs = defaultdict(list)
    for key, t in tasks.items():
        pairs[t["stratum"], t["view"]["rule"]].append(key)
    expected = {("dev", rule) for rule in base.RULES} | {
        ("synthetic", rule) for rule in ("R17", "R21")
    }
    if pairs.keys() != expected or any(len(group) != 2 for group in pairs.values()):
        raise ValueError("Each stratum requires two distinct tasks per rule")
    groups = {s: [sorted(pairs[k]) for k in sorted(pairs) if k[0] == s] for s in STRATA}
    flips = {s: _balance(group, tasks, len(testers)) for s, group in groups.items()}
    schedule = {}
    for j, person in enumerate(testers):
        order = []
        for s in STRATA:
            picked = {arm: [] for arm in ARMS}
            for i, (a, b) in enumerate(groups[s]):
                swap = ((j - i) % len(testers) + flips[s][i]) % 2
                picked[ARMS[swap]].append(a)
                picked[ARMS[1 - swap]].append(b)
            for block in picked.values():
                block.sort(key=lambda key: _digest(STUDY, person, key))
            for i in range(len(groups[s])):
                for arm in ARMS if (i + j) % 2 == 0 else ARMS[::-1]:
                    order.append([picked[arm][i], arm])
        schedule[person] = order
    return schedule


def _packet(design, person, disputes=None):
    grant = design["grant"]
    timed = person in grant["testers"]
    if timed:
        sequence = design["schedule"][person]
    else:
        if person not in [*grant["readers"], grant["judge"]] or (
            (disputes is not None) != (person == grant["judge"])
        ):
            raise ValueError("Invalid reader role")
        keys = design["tasks"] if disputes is None else disputes
        sequence = [(k, None) for k in sorted(keys, key=lambda x: _digest(person, x))]
    tasks = []
    for key, arm in sequence:
        item = design["tasks"][key]
        view = {"task": key, **item["view"]}
        if arm == "assisted":
            view["highlights"] = item["highlights"]
        tasks.append(view)
    data = {
        "study": STUDY,
        "person": person,
        "tasks": tasks,
        "limit": grant["limit_ms"] if timed else None,
    }
    return {**data, "token": _digest(data, design)}


def _html(packet):
    return (
        UI.read_text(encoding="utf-8")
        .replace("__PACKET__", _json(packet).replace("<", "\\u003c"))
        .encode()
    )


def _emit(folder, packet):
    folder.mkdir(exist_ok=True, parents=True)
    with (folder / (packet["person"] + ".html")).open("xb") as f:
        f.write(_html(packet))


def prepare(home, grant, logs, source, compare, *, pin):
    expected = proposal(
        logs, source, grant["testers"], grant["readers"], grant["judge"], pin=pin
    )
    if _json(grant) != _json(expected | {"approved": True}):
        raise ValueError(
            "Explicit approval of this design and these exact views required"
        )
    tasks = {}
    for s, cid, view in _sample(logs):
        key = _digest(STUDY, s, cid, view)[:24]
        if key in tasks:
            raise ValueError("Repeated application")
        tasks[key] = {"stratum": s, "view": view, "highlights": _aids(view, compare)}
    design = {
        "grant": grant,
        "tasks": tasks,
        "schedule": _allocate(tasks, grant["testers"]),
    }
    with _publish(home) as dest:
        _write(dest / "private/design.json", design)
        (dest / "inbox").mkdir()
        for person in grant["readers"]:
            _emit(dest / "readers", _packet(design, person))
    return {"study": STUDY, "tasks": len(tasks), "design_sha256": _digest(design)}


def _design(home):
    design = _read(home / "private/design.json")
    grant = design["grant"]
    base._designators(grant["testers"], grant["readers"], grant["judge"])
    expected = Counter((t["stratum"], t["view_digest"]) for t in grant["tasks"])
    current = Counter(
        (t["stratum"], _digest(t["view"])) for t in design["tasks"].values()
    )
    if (
        grant.get("approved") is not True
        or grant.get("study") != STUDY
        or grant.get("purpose") != "pilot_only"
        or expected != current
        or grant.get("arms") != list(ARMS)
        or grant.get("limit_ms") != 120000
        or grant["ui_digest"] != _digest(UI.read_text(encoding="utf-8"))
        or design["schedule"] != _allocate(design["tasks"], grant["testers"])
    ):
        raise ValueError("Changed or invalid study design")
    return design


def _answers(home, folder, packet):
    person = packet["person"]
    page = home / folder / f"{person}.html"
    if page.is_symlink() or page.read_bytes() != _html(packet):
        raise ValueError("Participant page changed")
    submission = _read(home / "inbox" / f"{person}.json")
    if not isinstance(submission, dict):
        raise TypeError("Malformed submission")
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
            not isinstance(answer, dict)
            or set(answer) != {"task", "state", "solutions", "ms", "hidden"}
            or answer["task"] != task["task"]
            or type(answer["hidden"]) is not bool
            or type(answer["ms"]) is not int
            or answer["ms"] < 1
            or not isinstance(answer["solutions"], list)
            or any(not isinstance(x, dict) for x in answer["solutions"])
        ):
            raise ValueError("Malformed response or timing")
        if answer["state"] == "TIMEOUT":
            if not limit or answer["ms"] != limit or answer["solutions"]:
                raise ValueError("Invalid timeout")
        else:
            if (
                answer["state"] not in base.STATES
                or not answer["solutions"]
                or (limit and (len(answer["solutions"]) != 1 or answer["ms"] >= limit))
            ):
                raise ValueError("Invalid answer or exceeded time")
        solutions = [base._solution(s, task) for s in answer["solutions"]]
        if len(set(map(_json, solutions))) != len(solutions):
            raise ValueError("Duplicate evidence alternative")
        out[task["task"]] = answer | {"solutions": sorted(solutions, key=_json)}
    return out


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
    expected = sum(marginals[0][s] * marginals[1][s] for s in base.STATES) / len(a) ** 2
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


def _normalized(groups):
    """Each task or person has one vote, irrespective of the arm count."""
    sample = next(iter(groups.values()))[0]
    result = {
        k: mean(mean(row[k] for row in group) for group in groups.values())
        for k in sample
    }
    result["units"] = len(groups)
    result["exact_per_hour"] = 3600000 * result["exact"] / result["ms"]
    return result


def _summarize(rows):
    summary = {}
    for arm in ARMS:
        by_person = defaultdict(list)
        by_task = defaultdict(list)
        values = []
        for person, key, method, record in rows:
            if method == arm:
                values.append(record)
                by_person[person].append(record)
                by_task[key].append(record)
        if not values:
            raise ValueError("Empty study arm")
        raw = base._stats(values)
        for error, eligible in (
            ("false_satisfaction", "not_satisfied"),
            ("false_closure", "closure_disallowed"),
        ):
            raw[error + "_rate"] = raw[error] / raw[eligible] if raw[eligible] else None
        summary[arm] = {
            "raw": raw,
            "equal_task": _normalized(by_task),
            "equal_person": _normalized(by_person),
        }
    for scale in ("equal_task", "equal_person"):
        a, b = (summary[k][scale] for k in ARMS)
        summary["delta_" + scale] = {k: b[k] - a[k] for k in a if k != "units"}
    return summary


def score(home, digest):
    design = _design(home)
    gold = _resolve(home, design)
    path = home / "sealed/private/gold.json"
    if hashlib.sha256(path.read_bytes()).hexdigest() != digest or _read(path) != gold:
        raise ValueError("Missing or changed gold digest")
    data = defaultdict(list)
    records = {}
    patterns = Counter()
    all_timeout = 0
    for person in design["grant"]["testers"]:
        answers = _answers(home, "sealed/forms", _packet(design, person))
        # Each form has a separate identity-bound token. Identical response content
        # can occur naturally when the clock stops every task at the same limit.
        if all(a["state"] == "TIMEOUT" for a in answers.values()):
            all_timeout += 1
        else:
            patterns[_digest(answers)] += 1
        records[person] = {}
        for key, arm in design["schedule"][person]:
            task = design["tasks"][key]
            reference = gold["labels"][key]
            result = base._compare(answers[key], reference)
            result["not_satisfied"] = reference["state"] != "SATISFIED"
            result["closure_disallowed"] = all(
                option["action"] != "close" for option in reference["solutions"]
            )
            result["false_closure"] = result["closure_disallowed"] and any(
                option["action"] == "close" for option in answers[key]["solutions"]
            )
            result["lines"] = len(task["view"]["events"])
            group = task["stratum"]
            data[group].append((person, key, arm, result))
            records[person][key] = {
                **result,
                "stratum": group,
                "arm": arm,
                "rule": task["view"]["rule"],
            }
    summary = {
        "study": STUDY,
        "pilot_only": True,
        "gold_sha256": digest,
        "estimand": "Evidence guidance vs log and instructions on identical views",
        "primary": design["grant"]["primary"],
        "kappa": gold["kappa"],
        "disputes": gold["disputes"],
        "all_timeout_testers": all_timeout,
        "duplicate_non_timeout_patterns": sum(n > 1 for n in patterns.values()),
        "strata": {s: _summarize(data[s]) for s in STRATA},
    }
    with _publish(home / "report") as dest:
        _write(dest / "summary.json", summary)
        _write(dest / "private/by_task.json", records)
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
    from . import release

    pin = release.PIN.read_text().strip()
    release.verify(pin)
    if (
        args.mode not in ("plan", "prepare")
        and _design(args.root)["grant"]["pin"] != pin
    ):
        raise ValueError("Study is locked to another source version")
    if args.mode in ("plan", "prepare"):
        from v52.release import load

        logs, sample = load("dev", False)
        if args.mode == "plan":
            result = proposal(
                logs, sample["source"], args.testers, args.readers, args.judge, pin=pin
            )
            _write(args.out, result)
            print(_json({"approved": False, "tasks": len(result["tasks"])}))
            return
        from .matched import compare

        out = prepare(
            args.root, _read(args.grant), logs, sample["source"], compare, pin=pin
        )
    elif args.mode == "adjudicate":
        out = adjudicate(args.root)
    elif args.mode == "seal":
        out = seal(args.root)
    else:
        out = score(args.root, args.gold_sha256)
    print(_json(out))


if __name__ == "__main__":
    main()
