"""Independent reference checks for fixed-prefix, paired BPIC2017 reader studies."""

import re
from collections import Counter, defaultdict
from decimal import Decimal
from itertools import combinations

from src.loan_v3 import common, human
from src.loan_v3.reasoning import ACCEPT, CREATE, timestamp
from src.loan_v32.storage import fresh

from .evidence import identifier, normalize
from .human import REASONS, assisted, prepare
from .human import packet as write_packet
from .workflow import VERSION

__all__ = ["adjudicate", "prepare", "problems", "reveal", "score", "seal", "summary"]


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

    def record(e):
        return e.get("source"), e.get("version"), e["event_id"]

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
        if i == index or not a["event_id"] or record(e) != record(a):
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
        record(e) for e in creates.values() if e["offer_id"] == owner and e["event_id"]
    }
    relevant = {
        i: e
        for i, e in creates.items()
        if owner
        and (e["offer_id"] == owner or e["event_id"] == owner or record(e) in links)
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
                        record(b) == record(e)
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
        if (
            e["offer_id"] is None
            and eid != owner
            and not any(
                record(b) == record(e)
                and b["offer_id"] == owner
                and b["lifecycle"] == "complete"
                and timestamp(b["time"]) == timestamp(e["time"])
                for b in relevant.values()
            )
        ):
            gaps["ambiguous_identity"].add(i)
        if (
            eid
            and e["score"] is not None
            and timestamp(e["time"]) < cutoff
            and (e["offer_id"] == owner or (not e["offer_id"] and eid == owner))
        ):
            valid[i] = "positive" if Decimal(e["score"]) > 0 else "zero"
    ambiguities = []
    for i, j in combinations(relevant, 2):
        first, second = relevant[i], relevant[j]
        if first["lifecycle"] != "complete" or second["lifecycle"] != "complete":
            continue
        same_scope = record(first)[:2] == record(second)[:2]
        same_record = first["event_id"] and record(first) == record(second)
        same_time = timestamp(first["time"]) == timestamp(second["time"])
        if same_record and not same_time:
            contradictions["conflicting_time"].append({i, j})
        if (
            first["score"] is not None
            and second["score"] is not None
            and Decimal(first["score"]) != Decimal(second["score"])
        ):
            if same_record or (same_scope and same_time):
                contradictions["conflicting_score"].append({i, j})
            else:
                ambiguities.append({i, j})
                gaps["ambiguous_identity"].update((i, j))
    return seen, gaps, contradictions, valid, ambiguities, relevant


def problems(case, index, answer):
    rows = [
        normalize(dict(e, offer_id=e.get("raw_offer_id", e.get("offer_id"))))
        for e in case["events"]
    ]
    visible, gaps, conflicts, valid, ambiguities, related = _facts(rows, index)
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
        if len(cited) != len(group):
            issues.add("duplicate_citation")
        if label == "conflict":
            permitted = set().union(*conflicts.get(basis, []), {index}, set(related))
            if not cited <= permitted:
                issues.add("irrelevant_evidence")
            if not any(pair <= cited for pair in conflicts.get(basis, ())):
                issues.add("conflict_needs_counterevidence")
        elif label == "uncertain":
            if (
                basis == "ambiguous_identity"
                and ambiguities
                and not any(pair <= cited for pair in ambiguities)
            ):
                issues.add("ambiguity_requires_both_sides")
            if not cited <= ({index} | set(related) | gaps.get(basis, set())):
                issues.add("irrelevant_evidence")
            if not gaps.get(basis, set()) & cited:
                issues.add("uncertainty_needs_observable_gap")
        elif label in ("positive", "zero"):
            if gaps:
                issues.add("unresolved_evidence_gap")
            creating = cited - {index}
            direct = {i for i in creating if valid.get(i) == label}
            # A partial copy can accompany a complete record but cannot prove its own owner.
            if not direct or any(
                i not in direct
                and not any(
                    not rows[i]["offer_id"]
                    and rows[i]["activity"] == CREATE
                    and all(
                        rows[i].get(k) == rows[j].get(k)
                        for k in (
                            "source",
                            "version",
                            "event_id",
                            "score",
                            "time",
                            "lifecycle",
                        )
                    )
                    for j in direct
                )
                for i in creating
            ):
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
            elif result["basis"] != reference["basis"]:
                citation = "unlisted"
            elif result["supports"][0] in reference["supports"]:
                citation = "exact"
            elif any(
                ref <= given or given <= ref
                for ref in _supports(case, reference)
                for given in _supports(case, result)
            ):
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
                "extra_rows_over_reference": min(
                    (
                        len(result["supports"][0]) - len(group)
                        for group in reference["supports"]
                        if set(group) <= set(result["supports"][0])
                    ),
                    default=None,
                )
                if ok
                else None,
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


def _locked(args):
    root, design = _study(args)
    if not args.gold_sha256:
        raise ValueError("Supply the original reference SHA-256")
    locked = human._checked(root / "gold.json", args.gold_sha256)
    cases, gold, current = resolve(root, design)
    if locked != current:
        raise ValueError("Reference inputs changed after sealing")
    return root, design, locked, cases, gold


def reveal(args):
    """Validate the entire first pass and freeze its bytes before disclosing advice."""
    root, design, _, cases, gold = _locked(args)
    manifest = {"design": args.design_sha256, "gold": args.gold_sha256, "packets": {}}
    with fresh(root / "second") as dest:
        for key, p in design["packets"].items():
            file = root / key / "answers.csv"
            digest = common.digest(file)
            _evaluate_block(root, key, p, cases, gold, design["initial_seconds"])
            selected = [cases[q["case_id"]] for q in p["questions"]]
            if p["arm"] == "assisted":
                selected = [assisted(c) for c in selected]
            new = write_packet(dest / key, selected, p["reader"], timed=True)
            if new["questions"] != p["questions"] or common.digest(file) != digest:
                raise ValueError("Changed first-pass scope")
            manifest["packets"][key] = {"initial_sha256": digest, "packet": new}
        human._store(dest / "allocation.json", manifest)
    print("allocation_sha256", common.digest(root / "second/allocation.json"))


def _reliance(paired, cases):
    counts = Counter()
    for case, pair in paired.items():
        (result,) = pair["assisted"]["results"]
        before = result["initial"]
        suggestion = assisted(cases[case])["assistance"][0]["status"]
        advice = "uncertain" if suggestion == "INSUFFICIENT" else suggestion.lower()
        if before["answer"] == "timeout" or before["answer"] == advice:
            continue
        # Measure label reliance separately from the stricter evidence outcome.
        expected = result["reference"]
        if before["answer"] == expected and advice != expected:
            counts["wrong_advice_opportunities"] += 1
            counts["kept_correct"] += int(result["answer"] == expected)
        if before["answer"] != expected and advice == expected:
            counts["correct_advice_opportunities"] += 1
            counts["changed_to_correct"] += int(result["answer"] == expected)
    bad = counts["wrong_advice_opportunities"]
    good = counts["correct_advice_opportunities"]
    return {
        "wrong_advice_opportunities": bad,
        "correct_advice_opportunities": good,
        "initially_correct_retained": counts["kept_correct"] / bad if bad else None,
        "initially_wrong_corrected": counts["changed_to_correct"] / good
        if good
        else None,
    }


def score(args):
    root, design, locked, cases, gold = _locked(args)
    if not args.allocation_sha256:
        raise ValueError("Supply the sealed allocation SHA-256")
    second = human._checked(root / "second/allocation.json", args.allocation_sha256)
    if (
        second["design"] != args.design_sha256
        or second["gold"] != args.gold_sha256
        or set(second["packets"]) != set(design["packets"])
    ):
        raise ValueError("Changed second-pass allocation")
    budget = design["seconds_per_reviewer_per_arm"]
    arms = {"baseline": {}, "assisted": {}}
    periods = []
    first = {"baseline": {}, "assisted": {}}
    paired = defaultdict(dict)
    for key, packet in design["packets"].items():
        allocation = second["packets"][key]
        if common.digest(root / key / "answers.csv") != allocation["initial_sha256"]:
            raise ValueError("Changed initial answers after reveal")
        before, prior_used = _evaluate_block(
            root, key, packet, cases, gold, design["initial_seconds"]
        )
        rows, used = _evaluate_block(
            root / "second",
            key,
            allocation["packet"],
            cases,
            gold,
            design["second_seconds"],
        )
        used += prior_used
        for case, events in rows.items():
            for result, initial in zip(events, before[case], strict=True):
                result["initial"] = initial
                result["seconds"] += initial["seconds"]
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
                "initial_sha256": allocation["initial_sha256"],
                "answers_sha256": common.digest(root / "second" / key / "answers.csv"),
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
            "cohort": design["cohort"],
            "label_reliance": _reliance(paired, cases),
            "allocation_sha256": args.allocation_sha256,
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
