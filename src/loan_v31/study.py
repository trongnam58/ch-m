"""Independent source checks for reference packets. Never consult model predictions."""

from collections import Counter, defaultdict
from decimal import Decimal

from src.loan_v3 import common, human
from src.loan_v3.reasoning import ACCEPT, CREATE, clean, timestamp

from . import VERSION
from .evidence import normalize
from .workflow import check_queue


def prepare(args):
    check_queue(args.queue)
    if any(not clean(p) for p in [*args.references, *args.reviewers, args.adjudicator]):
        raise ValueError("Missing participant identity")
    human.prepare(args)
    human._store(
        args.out / "review_version.json",
        {"version": VERSION, "design": common.digest(args.out / "design.json")},
    )


def _study(args):
    root, design = human._study(args)
    if human._checked(root / "review_version.json") != {
        "version": VERSION,
        "design": common.digest(root / "design.json"),
    }:
        raise ValueError("Wrong study version or design")
    return root, design


def problems(case, index, answer):
    """Flag unsupported positive/zero claims and overlooked contradictions, including consensus."""
    rows = [normalize(dict(e, offer_id=e["raw_offer_id"])) for e in case["events"]]
    a = rows[index]
    owner = a["offer_id"]
    cutoff = timestamp(a["time"])
    issues = set()
    if not clean(answer["basis"]):
        issues.add("missing_basis")
    definite = answer["answer"] in ("positive", "zero")
    if (
        a["activity"] != ACCEPT
        or not owner
        or cutoff is None
        or a["lifecycle"] != "complete"
        or not a["event_id"]
    ):
        if definite:
            issues.add("unverified_anchor")
        return sorted(issues)
    visible = {
        i: e
        for i, e in enumerate(rows)
        if e["lifecycle"] in ("complete", "")
        and (e["time"] is None or timestamp(e["time"]) <= cutoff)
    }
    seen = {
        e["offer_id"]
        for e in visible.values()
        if e["activity"].startswith("O_") and e["offer_id"]
    }
    creations = {i: e for i, e in visible.items() if e["activity"] == CREATE}
    ids = {
        e["event_id"]
        for e in creations.values()
        if e["offer_id"] == owner and e["event_id"]
    } | {owner}
    relevant = {
        i: e
        for i, e in creations.items()
        if e["offer_id"] == owner or e["event_id"] in ids
    }
    anchor_conflicts = {
        i
        for i, e in visible.items()
        if e["activity"] == ACCEPT
        and e["event_id"] == a["event_id"]
        and (e["offer_id"], timestamp(e["time"])) != (owner, cutoff)
    }
    owner_conflicts = set()
    valid = set()
    scores = set()
    for i, e in relevant.items():
        eid = e["event_id"]
        if e["offer_id"] not in (None, owner) or (eid in seen and eid != owner):
            owner_conflicts.add(i)
        if e["score"] is not None:
            scores.add(Decimal(e["score"]))
        if (
            not eid
            or not e["time"]
            or timestamp(e["time"]) >= cutoff
            or e["lifecycle"] != "complete"
            or e["score"] is None
        ):
            if definite:
                issues.add("incomplete_or_late_creation")
        elif e["offer_id"] == owner or (not e["offer_id"] and eid == owner):
            valid.add(i)
    if (anchor_conflicts or owner_conflicts or len(scores) > 1) and answer[
        "answer"
    ] != "conflict":
        issues.add("counterevidence_in_visible_rows")
    for support in answer["supports"]:
        if not set(support) <= visible.keys():
            issues.add("outside_visible_prefix")
        cited = {i for i in support if rows[i]["activity"] == CREATE}
        if definite and (not cited or not cited <= valid):
            issues.add("wrong_offer_or_creation")
        if definite and any(
            (Decimal(creations[i]["score"]) > 0) != (answer["answer"] == "positive")
            for i in cited & valid
        ):
            issues.add("wrong_sign")
        if answer["answer"] == "conflict":
            values = {
                Decimal(relevant[i]["score"])
                for i in cited & relevant.keys()
                if relevant[i]["score"] is not None
            }
            if (
                not (set(support) & (anchor_conflicts | owner_conflicts))
                and len(values) < 2
            ):
                issues.add("conflict_needs_counterevidence")
    return sorted(issues)


def questions(cases, left, right, reader):
    result = []
    for (case, i), a in left.items():
        b = right[case, i]
        flags = set(problems(cases[case], i, a) + problems(cases[case], i, b))
        if a["answer"] != b["answer"] or a["supports"] != b["supports"]:
            flags.add("disagreement")
        if flags:
            result.append(
                {
                    "reader": reader,
                    "case_id": case,
                    "trigger_row": str(i),
                    "checks": " ".join(sorted(flags)),
                    "first": common.encode(a),
                    "second": common.encode(b),
                }
            )
    return result


def adjudicate(args):
    root, design = _study(args)
    human._blank_reviewers(root, design)
    cases, answers, hashes = human._references(root, design)
    items = questions(cases, *answers, design["adjudicator"])
    with common.fresh(root / "adjudication") as packet:
        raw = [cases[k] for k in sorted({i["case_id"] for i in items})]
        record = human._write_packet(
            packet, raw, design["adjudicator"], questions=items
        )
        human._store(
            packet / "disputes.json",
            {
                "design": common.digest(root / "design.json"),
                "references": hashes,
                "packet": record,
            },
        )
    print("disputes", len(items), "of", len(answers[0]))


def resolve(root, design):
    cases, (left, right), hashes = human._references(root, design)
    path = root / "adjudication"
    disputes = human._checked(path / "disputes.json")
    items = questions(cases, left, right, design["adjudicator"])
    if (
        disputes["design"] != common.digest(root / "design.json")
        or disputes["references"] != hashes
        or disputes["packet"]["questions"] != items
    ):
        raise ValueError("Changed references or adjudication scope")
    gold = left.copy()
    for row in human._packet(path, disputes["packet"]):
        key = human._key(row)
        reference = human._answer(row, cases[key[0]], reference=True)
        if flags := problems(cases[key[0]], key[1], reference):
            raise ValueError("Invalid adjudicated evidence: " + ", ".join(flags))
        gold[key] = reference
    meta = {
        "design": disputes["design"],
        "references": hashes,
        "adjudication": common.digest(path / "answers.csv"),
        "disputes": common.digest(path / "disputes.json"),
        "triggers": len(gold),
        "adjudicated": len(items),
        "agreement_on_answer": sum(
            a["answer"] == right[k]["answer"] for k, a in left.items()
        ),
        "reference_counts": dict(Counter(r["answer"] for r in gold.values())),
    }
    return cases, gold, meta


def seal(args):
    root, design = _study(args)
    human._blank_reviewers(root, design)
    _, _, value = resolve(root, design)
    human._store(root / "gold.json", value)
    print("gold_sha256", common.digest(root / "gold.json"))


def summary(rows, budget):
    stats = human._summary(rows, budget)
    definite = {"positive", "zero"}
    solved = sum(
        all(x["correct"] and x["answer"] in definite for x in group)
        for group in rows.values()
    )
    claims = sum(any(x["answer"] in definite for x in group) for group in rows.values())
    unsafe = stats["applications_with_unsupported_definite_answer"]
    n = len(rows)
    return stats | {
        "resolved_applications": solved,
        "resolved_per_allocated_hour": 3600 * solved / budget if budget else None,
        "unsafe_per_assigned": unsafe / n if n else None,
        "unsafe_per_claiming_application": unsafe / claims if claims else None,
        "missed_resolvable": sum(
            all(x["reference"] in definite for x in g) for g in rows.values()
        )
        - solved,
        "correct_referrals": sum(
            x["correct"] and x["answer"] not in definite
            for g in rows.values()
            for x in g
        ),
    }


def score(args):
    root, design = _study(args)
    locked = human._checked(root / "gold.json", args.gold_sha256)
    cases, gold, current = resolve(root, design)
    if locked != current:
        raise ValueError("Reference inputs changed after sealing")
    budget = design["seconds_per_reviewer_per_arm"]
    arms = {"baseline": {}, "assisted": {}}
    periods = []
    paired = defaultdict(dict)
    for key, packet in design["packets"].items():
        rows, used = human._evaluate_block(root, key, packet, cases, gold, budget)
        arm = packet["arm"]
        if arms[arm].keys() & rows.keys():
            raise ValueError("Repeated case")
        arms[arm].update(rows)
        periods.append(
            {
                "packet": key,
                "arm": arm,
                "used_seconds": used,
                "reader": packet["reader"],
                "answers_sha256": common.digest(root / key / "answers.csv"),
                "summary": summary(rows, budget),
            }
        )
        for case, events in rows.items():
            paired[case][arm] = {"reader": packet["reader"], "results": events}
    if any(set(rows) != set(cases) for rows in arms.values()) or any(
        row["baseline"]["reader"] == row["assisted"]["reader"]
        for row in paired.values()
    ):
        raise ValueError("Unpaired study")
    total = budget * len(design["reviewers"])
    stats = {arm: summary(rows, total) for arm, rows in arms.items()}
    args.out.parent.mkdir(parents=True, exist_ok=True)
    common.dump(
        args.out,
        {
            "version": VERSION,
            "scope": "review pilot, no legal outcomes",
            "reference": locked,
            "baseline": design["baseline"],
            "verified_queue": design["verified_queue"],
            "gold_sha256": common.digest(root / "gold.json"),
            "excluded_no_acceptance": design["excluded_no_acceptance"],
            "arms": stats,
            "periods": periods,
            "cases": dict(paired),
            "delta_resolved_per_hour": stats["assisted"]["resolved_per_allocated_hour"]
            - stats["baseline"]["resolved_per_allocated_hour"],
            "multiple_offers": {
                arm: summary(
                    {k: v for k, v in rows.items() if k in design["multiple_offers"]},
                    None,
                )
                for arm, rows in arms.items()
            },
        },
    )
