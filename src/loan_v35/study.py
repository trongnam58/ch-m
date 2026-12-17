"""Blind two-pass scoring. Check full-prefix safety and cited proof sufficiency separately."""

from collections import Counter, defaultdict
from decimal import Decimal

from src.loan_v3 import common, human
from src.loan_v32.storage import fresh
from src.loan_v33.study import _seconds, _supports, summary

from .human import REASONS, assisted, bind_questions, prepare
from .human import packet as write_packet
from .reference import _facts, problems
from .workflow import VERSION

__all__ = [
    "_facts",
    "adjudicate",
    "finalize",
    "prepare",
    "problems",
    "reveal",
    "score",
    "seal",
    "summary",
]


def _study(args):
    if not args.design_sha256:
        raise ValueError("Supply the original design SHA-256")
    design = human._checked(args.study / "design.json", args.design_sha256)
    if design["version"] != VERSION or common.key(design["reason_codes"]) != common.key(
        REASONS
    ):
        raise ValueError("Wrong review protocol")
    return args.study, design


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
        record = write_packet(
            packet,
            raw,
            design["adjudicator"],
            questions=items,
            study_id=design["study_id"],
            phase="adjudication",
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
    items = bind_questions(
        items,
        cases.values(),
        design["study_id"],
        "adjudication",
        disputes["packet"]["packet_id"],
    )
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


def _pending_rows(paired):
    """Yield both passes under the same evidence identity, without exposing the arm."""
    for case, arms in paired.items():
        for arm in arms.values():
            for result in arm["results"]:
                for row in (result["initial"], result):
                    if row["pending"]:
                        yield case, row["trigger_row"], common.encode(row["submitted"])


def _pending_packet(out, cases, paired, design):
    """Deduplicate unexpected citations, without disclosing arm, period or reader."""
    items = {}
    for case, index, candidate in _pending_rows(paired):
        item = {
            "reader": design["adjudicator"],
            "case_id": case,
            "trigger_row": str(index),
            "candidate": candidate,
        }
        items[common.key(item)] = item
    if not items:
        return None
    questions = [items[k] for k in sorted(items)]
    raw = [cases[k] for k in sorted({q["case_id"] for q in questions})]
    path = out.with_name(out.name + ".pending")
    with fresh(path) as packet:
        record = write_packet(
            packet,
            raw,
            design["adjudicator"],
            questions=questions,
            study_id=design["study_id"],
            phase="pending",
        )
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
            new = write_packet(
                dest / key,
                selected,
                p["reader"],
                timed=True,
                study_id=design["study_id"],
                phase="second",
            )
            if [human._key(q) for q in new["questions"]] != [
                human._key(q) for q in p["questions"]
            ] or common.digest(file) != digest:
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
            counts["answered_bad"] += int(result["answer"] != "timeout")
            counts["kept_correct"] += int(result["answer"] == expected)
        if before["answer"] != expected and advice == expected:
            counts["correct_advice_opportunities"] += 1
            counts["answered_good"] += int(result["answer"] != "timeout")
            counts["changed_to_correct"] += int(result["answer"] == expected)
    bad = counts["wrong_advice_opportunities"]
    good = counts["correct_advice_opportunities"]
    return {
        "answered_wrong_advice_opportunities": counts["answered_bad"],
        "answered_correct_advice_opportunities": counts["answered_good"],
        "timeout_wrong_advice": bad - counts["answered_bad"],
        "timeout_correct_advice": good - counts["answered_good"],
        "answered_initially_correct_retained": counts["kept_correct"]
        / counts["answered_bad"]
        if counts["answered_bad"]
        else None,
        "answered_initially_wrong_corrected": counts["changed_to_correct"]
        / counts["answered_good"]
        if counts["answered_good"]
        else None,
        "wrong_advice_opportunities": bad,
        "correct_advice_opportunities": good,
        "initially_correct_retained": counts["kept_correct"] / bad if bad else None,
        "initially_wrong_corrected": counts["changed_to_correct"] / good
        if good
        else None,
    }


def _report(args, *, decisions=None):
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
                if decisions is not None:
                    for entry in (initial, result):
                        if not entry["pending"]:
                            continue
                        decision_key = (
                            case,
                            entry["trigger_row"],
                            common.encode(entry["submitted"]),
                        )
                        decision = decisions[decision_key]
                        entry.update(
                            pending=False,
                            support_ok=decision,
                            correct=decision and entry["answer"] == entry["reference"],
                            citation="adjudicated_accept"
                            if decision
                            else "adjudicated_reject",
                        )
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
    return (
        cases,
        design,
        {
            "version": VERSION,
            "excluded_tied_first": design["excluded_tied_first"],
            "duplicate_anchors_collapsed": design["duplicate_anchors_collapsed"],
            "initial_timeouts_by_arm": {
                arm: sum(
                    entry["initial"]["answer"] == "timeout"
                    for entries in rows.values()
                    for entry in entries
                )
                for arm, rows in arms.items()
            },
            "stratum_sizes": design["stratum_sizes"],
            "scope": design["scope"],
            "additional_anchors_excluded": design["additional_anchors_excluded"],
            "reviewer_pairs": len(design["reviewers"]) // 2,
            "pilot_only": True,
            "cohort": design["cohort"],
            "label_reliance": _reliance(paired, cases),
            "allocation_sha256": args.allocation_sha256,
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


def score(args):
    if args.out.exists():
        raise FileExistsError(args.out)
    cases, design, report = _report(args)
    pending = _pending_packet(args.out, cases, report["cases"], design)
    report.update(pending_blind_review=pending, final=pending is None)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    common.dump(args.out, report)
    print("report_sha256", common.digest(args.out))


def finalize(args):
    """Bind supplemental decisions to the sealed study and the exact original report."""
    if args.out.exists():
        raise FileExistsError(args.out)
    if not args.provisional_sha256 or not args.review_answers_sha256:
        raise ValueError("Supply provisional and adjudication fingerprints")
    common.check_sha(args.provisional, args.provisional_sha256)
    original = common.read(args.provisional)
    cases, design, replayed = _report(args)
    pending = original.get("pending_blind_review")
    if not pending or common.encode(original) != common.encode(
        dict(replayed, final=False, pending_blind_review=pending)
    ):
        raise ValueError("Not a reproducible pending report")
    path = args.provisional.with_name(args.provisional.name + ".pending")
    if pending["directory"] != path.name:
        raise ValueError("Wrong review packet")
    packet = human._checked(path / "review.json", pending["review_sha256"])
    answers = path / "answers.csv"
    common.check_sha(answers, args.review_answers_sha256)
    decisions = {}
    for row in human._packet(path, packet):
        case, index = human._key(row)
        if (
            row["reader"] != design["adjudicator"]
            or row["study_id"] != design["study_id"]
            or row["phase"] != "pending"
            or row["snapshot"] != cases[case]["snapshot"]
            or row["packet_id"] != packet["packet_id"]
        ):
            raise ValueError("Wrong adjudicator or study")
        key = (case, index, row["candidate"])
        if key in decisions:
            raise ValueError("Duplicate review decision")
        if row["answer"].strip() == "reject":
            if not row["basis"].strip() or row["evidence_rows"].strip():
                raise ValueError("Give a reason and no citations for rejection")
            decisions[key] = False
        else:
            answer = human._answer(row, cases[case], reference=False)
            if common.encode(answer) != row["candidate"] or problems(
                cases[case], index, answer
            ):
                raise ValueError("Approval must exactly match a supported candidate")
            decisions[key] = True
    expected = set(_pending_rows(replayed["cases"]))
    if set(decisions) != expected or len(expected) != pending["questions"]:
        raise ValueError("Unmatched review decisions")
    common.check_sha(answers, args.review_answers_sha256)
    _, _, report = _report(args, decisions=decisions)
    if [(p["packet"], p["answers_sha256"]) for p in report["periods"]] != [
        (p["packet"], p["answers_sha256"]) for p in replayed["periods"]
    ]:
        raise ValueError("Changed answers during adjudication")
    if any(_pending_rows(report["cases"])):
        raise ValueError("Unresolved adjudications remain")
    report.update(
        final=True,
        pending_blind_review=None,
        provisional_sha256=args.provisional_sha256,
        review_answers_sha256=args.review_answers_sha256,
        review_sha256=pending["review_sha256"],
        adjudicated_candidates=len(decisions),
        approved_candidates=sum(decisions.values()),
    )
    args.out.parent.mkdir(parents=True, exist_ok=True)
    common.dump(args.out, report)
    print("final_sha256", common.digest(args.out))
