"""Validate human citations independently from KG and SQL joins."""

from collections import defaultdict
from decimal import Decimal
from itertools import combinations

from src.loan_v3.reasoning import ACCEPT, CREATE, timestamp
from src.loan_v32.evidence import normalize

from .human import REASONS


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
        record(e)
        for e in creates.values()
        if e["offer_id"] == owner and e["event_id"] and e["lifecycle"] == "complete"
    }
    relevant = {
        i: e
        for i, e in creates.items()
        if owner
        and (
            e["offer_id"] == owner
            or (e["event_id"] == owner and owner in offers)
            or record(e) in links
        )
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
                for witness in offers[owner]:
                    contradictions["conflicting_owner"].append({i, witness})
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


def validate(case, index, answer):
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


def problems(case, index, answer):
    """The entire prefix can defeat an answer. Only cited rows can support it."""
    flags = set(validate(case, index, answer))
    if flags:
        return sorted(flags)
    for group in answer["supports"]:
        selected = {"events": [case["events"][j] for j in group]}
        local = dict(answer, supports=[list(range(len(group)))])
        if validate(selected, group.index(index), local):
            flags.add("incomplete_cited_path")
    return sorted(flags)
