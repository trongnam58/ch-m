"""Independent reference checks for fixed-prefix, paired BPIC2017 reader studies."""

import re
from collections import Counter, defaultdict
from decimal import Decimal
from itertools import combinations

from src.loan_v3 import common, human
from src.loan_v3.reasoning import ACCEPT, CREATE, timestamp

from .evidence import identifier, normalize
from .human import REASONS, prepare
from .human import packet as write_packet
from .storage import fresh
from .workflow import VERSION

__all__ = ["adjudicate", "prepare", "problems", "score", "seal", "summary"]


def _study(args):
    if not args.design_sha256:
        raise ValueError("Supply the original design SHA-256")
    design = human._checked(args.study / "design.json", args.design_sha256)
    if design["version"] != VERSION or common.key(design["reason_codes"]) != common.key(
        REASONS
    ):
        raise ValueError("Wrong review protocol")
    return args.study, design


def _record(case, i):
    """Canonical duplicate class inside a single snapshot. Never merge anonymous rows."""
    e = case["events"][i]
    if not identifier(e.get("event_id")) or not case.get("snapshot"):
        return ("occurrence", i)
    return (
        "record",
        common.key(
            case["case_id"],
            case["snapshot"],
            {k: v for k, v in e.items() if k not in ("event_node", "event_row")},
        ),
    )


def _supports(case, answer):
    return {frozenset(_record(case, i) for i in group) for group in answer["supports"]}


def _facts(rows, index):
    """Check original fields directly. Never take a prediction or ranking as a reference."""
    a = rows[index]
    owner = a["offer_id"]
    cutoff = timestamp(a["time"])
    gaps = defaultdict(set)
    contradictions = defaultdict(list)
    valid = {}
    if a["activity"] != ACCEPT or not owner or not a["event_id"]:
        gaps["missing_identity"].add(index)
    if cutoff is None:
        gaps["missing_time"].add(index)
    if a["lifecycle"] != "complete":
        gaps["missing_lifecycle"].add(index)
    seen = {}
    for i, e in enumerate(rows):
        t = timestamp(e["time"])
        if e["lifecycle"] not in ("", "complete"):
            continue
        if i == index or (cutoff is not None and t is not None and t <= cutoff):
            seen[i] = e
    offers = defaultdict(set)
    for i, e in seen.items():
        if (
            e["activity"].startswith("O_")
            and e["offer_id"]
            and e["lifecycle"] == "complete"
        ):
            offers[e["offer_id"]].add(i)
        if i == index or not a["event_id"] or e["event_id"] != a["event_id"]:
            continue
        if e["activity"] == CREATE:
            gaps["ambiguous_identity"].add(i)
        if e["activity"] == ACCEPT and e["lifecycle"] == a["lifecycle"] == "complete":
            if owner and e["offer_id"] and e["offer_id"] != owner:
                contradictions["conflicting_owner"].append({index, i})
            if cutoff is not None and timestamp(e["time"]) != cutoff:
                contradictions["conflicting_time"].append({index, i})
    creates = {i: e for i, e in seen.items() if e["activity"] == CREATE}
    links = {
        e["event_id"]
        for e in creates.values()
        if e["offer_id"] == owner and e["event_id"]
    } | {owner}
    relevant = {
        i: e
        for i, e in creates.items()
        if owner and (e["offer_id"] == owner or e["event_id"] in links)
    }
    if owner and cutoff is not None and not relevant:
        gaps["missing_creation"].add(index)
    for i, e in relevant.items():
        eid = e["event_id"]
        if e["lifecycle"] != "complete":
            gaps["missing_lifecycle"].add(i)
            continue
        if not eid:
            gaps["missing_identity"].add(i)
        if e["offer_id"] not in (None, owner):
            if eid == owner:
                contradictions["conflicting_owner"].append({i, index})
            else:
                for j, b in relevant.items():
                    if (
                        b["event_id"] == eid
                        and b["offer_id"] == owner
                        and b["lifecycle"] == "complete"
                    ):
                        contradictions["conflicting_owner"].append({i, j})
        if eid != owner and eid in offers and e["offer_id"] == owner:
            for j in offers[eid]:
                contradictions["conflicting_owner"].append({i, j})
        if e["score"] is None:
            gaps["missing_score"].add(i)
        if timestamp(e["time"]) >= cutoff:
            gaps["ambiguous_order"].add(i)
        if e["offer_id"] is None and eid != owner:
            gaps["ambiguous_identity"].add(i)
        if (
            eid
            and e["score"] is not None
            and timestamp(e["time"]) < cutoff
            and (e["offer_id"] == owner or (not e["offer_id"] and eid == owner))
        ):
            valid[i] = "positive" if Decimal(e["score"]) > 0 else "zero"
    for i, j in combinations(relevant, 2):
        first, second = relevant[i], relevant[j]
        if first["lifecycle"] != "complete" or second["lifecycle"] != "complete":
            continue
        same_record = first["event_id"] and first["event_id"] == second["event_id"]
        same_scope = same_record and all(
            first.get(k) == second.get(k) for k in ("source", "version")
        )
        if same_record and timestamp(first["time"]) != timestamp(second["time"]):
            if same_scope:
                contradictions["conflicting_time"].append({i, j})
            else:
                gaps["ambiguous_identity"].update((i, j))
        if (
            first["score"] is not None
            and second["score"] is not None
            and Decimal(first["score"]) != Decimal(second["score"])
        ):
            if same_scope:
                contradictions["conflicting_score"].append({i, j})
            else:
                gaps["ambiguous_identity"].update((i, j))
    return seen, gaps, contradictions, valid


def problems(case, index, answer):
    rows = [
        normalize(dict(e, offer_id=e.get("raw_offer_id", e.get("offer_id"))))
        for e in case["events"]
    ]
    visible, gaps, conflicts, valid = _facts(rows, index)
    label, basis = answer["answer"], answer["basis"]
    issues = set()
    if basis not in REASONS.get(label, ()):
        issues.add("invalid_basis")
    if not answer["supports"]:
        issues.add("no_evidence")
    if conflicts and label != "conflict":
        issues.add("counterevidence_in_visible_rows")
    for group in answer["supports"]:
        cited = set(group)
        if index not in cited or not cited <= visible.keys():
            issues.add("outside_visible_prefix_or_missing_trigger")
            continue
        if label == "conflict":
            if not any(pair <= cited for pair in conflicts.get(basis, ())):
                issues.add("conflict_needs_counterevidence")
        elif label == "uncertain":
            if not gaps.get(basis, set()) & cited:
                issues.add("uncertainty_needs_observable_gap")
        elif label in ("positive", "zero"):
            if gaps:
                issues.add("unresolved_evidence_gap")
            creating = cited - {index}
            if not creating or any(valid.get(i) != label for i in creating):
                issues.add("wrong_offer_score_or_creation")
    return sorted(issues)


def questions(cases, left, right, reader):
    result = []
    for (case, i), a in left.items():
        b = right[case, i]
        flags = set(problems(cases[case], i, a) + problems(cases[case], i, b))
        if (
            a["answer"] != b["answer"]
            or a["basis"] != b["basis"]
            or _supports(cases[case], a) != _supports(cases[case], b)
        ):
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
    with fresh(root / "adjudication") as packet:
        raw = [cases[k] for k in sorted({i["case_id"] for i in items})]
        record = write_packet(packet, raw, design["adjudicator"], questions=items)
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
        "reference_sha256": common.key(
            [
                {"case": k[0], "trigger": k[1], "reference": v}
                for k, v in sorted(gold.items())
            ]
        ),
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


def _seconds(value):
    if not re.fullmatch(r"[0-9]+(?:\.[0-9]{1,3})?", value):
        raise ValueError("Enter seconds with up to three decimals")
    n = Decimal(value)
    if n <= 0:
        raise ValueError("Seconds must be positive")
    return n


def _evaluate_block(root, key, packet, cases, gold, budget):
    used = Decimal(0)
    grouped = defaultdict(list)
    for row in human._packet(root / key, packet):
        idx = human._key(row)
        case = cases[idx[0]]
        reference = gold[idx]
        attempted = any(row[k] for k in human.EDIT)
        if used == budget:
            if attempted or row["seconds"]:
                raise ValueError("Input after budget exhausted")
            seconds = Decimal(0)
        else:
            seconds = _seconds(row["seconds"])
            if seconds > budget - used:
                raise ValueError("Review time exceeds budget")
            used += seconds
            if not attempted and used != budget:
                raise ValueError("An unfinished response must exhaust remaining time")
        result = human._answer(row, case, reference=False) if attempted else None
        label = result["answer"] if result else "timeout"
        citation = "none"
        flags = []
        if result:
            if result["basis"] not in REASONS[label]:
                raise ValueError("Use the published reason code for the answer")
            flags = problems(case, idx[1], result)
            if flags:
                citation = "unsupported"
            elif result["supports"][0] in reference["supports"]:
                citation = "exact"
            elif _supports(case, result) <= _supports(case, reference):
                citation = "equivalent"
            else:
                citation = "unlisted"
        pending = citation == "unlisted" and label == reference["answer"]
        ok = citation in ("exact", "equivalent")
        grouped[idx[0]].append(
            {
                "trigger_row": idx[1],
                "reference": reference["answer"],
                "answer": label,
                "submitted": result,
                "seconds": float(seconds),
                "citation": citation,
                "support_ok": ok,
                "correct": label == reference["answer"] and ok,
                "pending": pending,
                "problems": flags,
            }
        )
    return grouped, float(used)


def summary(rows, budget):
    stats = human._summary(rows, budget)
    definite = {"positive", "zero"}
    solved = sum(
        all(x["correct"] and x["answer"] in definite for x in group)
        for group in rows.values()
    )
    claims = sum(any(x["answer"] in definite for x in group) for group in rows.values())
    n = len(rows)
    unsafe = sum(
        any(
            x["answer"] in definite and not x["correct"] and not x.get("pending", False)
            for x in g
        )
        for g in rows.values()
    )
    stats["applications_with_unsupported_definite_answer"] = unsafe
    # A valid-looking citation outside the locked alternatives needs a blind
    # secondary review. Do not accuse the reader or grant primary credit.
    stats["answer_matches_with_wrong_evidence"] = sum(
        x["answer"] == x["reference"]
        and not x["support_ok"]
        and not x.get("pending", False)
        for g in rows.values()
        for x in g
    )
    risk_upper = sum(
        any(x["answer"] in definite and not x["correct"] for x in g)
        for g in rows.values()
    )
    return stats | {
        "resolved_applications": solved,
        "resolved_per_allocated_hour": 3600 * solved / budget if budget else None,
        "claiming_applications": claims,
        "claiming_fraction": claims / n if n else None,
        "pending_evidence_reviews": sum(
            any(x.get("pending", False) for x in g) for g in rows.values()
        ),
        "equivalent_citations": sum(
            x.get("citation") == "equivalent" for g in rows.values() for x in g
        ),
        "unsafe_per_assigned": unsafe / n if n else None,
        "unsafe_per_assigned_if_all_pending_unsupported": risk_upper / n if n else None,
        "unsafe_per_claiming_application": unsafe / claims if claims else None,
        "missed_resolvable": sum(
            all(x["reference"] in definite for x in g) for g in rows.values()
        )
        - solved,
        "correct_referral_applications": sum(
            all(x["correct"] and x["answer"] not in definite for x in g)
            for g in rows.values()
        ),
        "correct_referral_triggers": sum(
            x["correct"] and x["answer"] not in definite
            for g in rows.values()
            for x in g
        ),
    }


def _pending_packet(out, cases, paired, design):
    """Deduplicate unexpected citations, without disclosing arm, period or reader."""
    items = {}
    for case, arms in paired.items():
        for record in arms.values():
            for row in record["results"]:
                if row["pending"]:
                    item = {
                        "reader": design["adjudicator"],
                        "case_id": case,
                        "trigger_row": str(row["trigger_row"]),
                        "candidate": common.encode(row["submitted"]),
                    }
                    items[common.key(item)] = item
    if not items:
        return None
    questions = [items[k] for k in sorted(items)]
    raw = [cases[k] for k in sorted({q["case_id"] for q in questions})]
    path = out.with_name(out.name + ".pending")
    with fresh(path) as packet:
        record = write_packet(packet, raw, design["adjudicator"], questions=questions)
        human._store(packet / "review.json", record)
    return {
        "directory": path.name,
        "questions": len(items),
        "review_sha256": common.digest(path / "review.json"),
    }


def score(args):
    root, design = _study(args)
    if not args.gold_sha256:
        raise ValueError("Supply the original reference SHA-256")
    locked = human._checked(root / "gold.json", args.gold_sha256)
    cases, gold, current = resolve(root, design)
    if locked != current:
        raise ValueError("Reference inputs changed after sealing")
    budget = design["seconds_per_reviewer_per_arm"]
    arms = {"baseline": {}, "assisted": {}}
    periods = []
    first = {"baseline": {}, "assisted": {}}
    paired = defaultdict(dict)
    for key, packet in design["packets"].items():
        rows, used = _evaluate_block(root, key, packet, cases, gold, budget)
        arm = packet["arm"]
        if arms[arm].keys() & rows.keys():
            raise ValueError("Repeated case")
        arms[arm].update(rows)
        if packet["period"] == 1:
            first[arm].update(rows)
        periods.append(
            {
                "packet": key,
                "period": packet["period"],
                "pair": packet["pair"],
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
    if args.out.exists():
        raise FileExistsError(args.out)
    pending = _pending_packet(args.out, cases, paired, design)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    common.dump(
        args.out,
        {
            "version": VERSION,
            "scope": design["scope"],
            "additional_anchors_excluded": design["additional_anchors_excluded"],
            "reviewer_pairs": len(design["reviewers"]) // 2,
            "pilot_only": True,
            "pending_blind_review": pending,
            "reference": locked,
            "baseline": design["baseline"],
            "verified_queue": design["verified_queue"],
            "gold_sha256": common.digest(root / "gold.json"),
            "excluded_no_acceptance": design["excluded_no_acceptance"],
            "arms": stats,
            "first_period": {
                arm: summary(rows, total // 2) for arm, rows in first.items()
            },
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
