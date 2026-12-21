"""Development diagnostics. Insecure comparators stay here and never serve recipients."""

import json
from collections import Counter, defaultdict
from dataclasses import dataclass, replace
from itertools import product
from time import perf_counter

from v5.graph import key
from v52.release import load
from v55.policy import assess
from v60.policy import Grant
from v80.core import STABLE
from v82.samples import fixture, row

from .cqe import DENY, Choices, choose, encode
from .evidence import Limit, paths
from .legal import Context, scope
from .service import Audience, Scenario, Snapshot, digest, menu

METHODS = (
    "filter",
    "fixed",
    "legacy",
    "alternative",
    "label_only",
    "no_history",
    "strict",
    "history",
)


@dataclass(frozen=True)
class Family:
    name: str
    worlds: tuple
    viewer: Audience
    queries: tuple


def _family(name, worlds, queries, hidden=(), context=False):
    ids = frozenset(e["EventID"] for w in worlds for e in w.rows) - set(hidden)
    codes = frozenset(q[0] for q in queries)
    a = Audience(
        "P000",
        Grant("SYNTHETIC", "auditor", "audit", True, False, False, ids),
        "strict",
        codes,
        codes,
        allow_context=context,
    )
    return Family(name, tuple(worlds), a, tuple(queries))


def families():
    base = [e for e in fixture() if e["EventID"] != "cancel"]
    no_call = [e for e in base if e["EventID"] != "call"]
    first, second = Scenario(base, "1"), Scenario(no_call, "0")
    yield _family("hidden_call", [first, second], [("R12", "explain")], ["call"])
    yield _family("irrelevant_secret", [first, second], [("R21", "explain")], ["call"])
    extra = base + [
        row("other", "O_Create Offer", 12, MonthlyCost=30, OfferedAmount=120)
    ]
    yield _family(
        "hidden_obligation",
        [first, Scenario(extra, "0")],
        [("R21", "explain")],
        ["other"],
    )
    ctx = Context("SYNTHETIC", "creditor", True, True, True, True, False)
    yield _family(
        "secret_exception",
        [
            replace(first, context=ctx),
            Scenario(base, "0", replace(ctx, party="ancillary_supplier")),
        ],
        [("R12", "explain")],
        context=True,
    )
    yield _family(
        "secret_form",
        [
            replace(first, context=ctx),
            Scenario(base, "0", replace(ctx, immediate_form=True)),
        ],
        [("R12", "explain")],
        context=True,
    )
    # The secret is whether two binary facts match. Either alone is releasable.
    worlds = []
    for call, cost in product((True, False), repeat=2):
        rows = [dict(e) for e in (base if call else no_call)]
        rows[1]["MonthlyCost"] = 10 if cost else 0
        worlds.append(Scenario(rows, str(call == cost)))
    queries = [("R12", "status"), ("R21", "explain")]
    yield _family("composition", worlds, queries, ["call"])
    yield _family("reverse_composition", worlds, queries[::-1], ["call"])
    # A visible second dispatch is sufficient. The presence of the first is private.
    also = base + [
        row("z", "O_Create Offer", 1.5, MonthlyCost=99),
        row("zs", "O_Sent (mail and online)", 3.5, "z"),
    ]
    yield _family(
        "alternative_dispatch",
        [Scenario(also, "1"), Scenario([r for r in also if r["EventID"] != "s"], "0")],
        [("R15", "explain")],
        ["s"],
    )
    # All three rows are legitimate application-level anchors or witnesses.
    repeated = [
        row("a", "A_Accepted", 0),
        row("a1", "O_Create Offer", 1),
        row("z2", "O_Create Offer", 2),
    ]
    yield _family(
        "second_creation",
        [Scenario(repeated, "1"), Scenario([repeated[0], repeated[2]], "0")],
        [("R08", "explain")],
        ["a1"],
    )


def _best(m):
    return next(iter(m.exact), m.status)


def sequence(f, method, snapshots=None):
    """Evaluate *every* possible actual world. Partition by the full public transcript."""
    if method not in METHODS:
        raise ValueError("Unknown comparator")
    snaps = snapshots or tuple(Snapshot(w) for w in f.worlds)
    if method == "filter":
        snaps = tuple(
            Snapshot(
                replace(
                    w, rows=[e for e in w.rows if e["EventID"] in f.viewer.grant.events]
                )
            )
            for w in f.worlds
        )
    transcripts = [[] for _ in f.worlds]
    for code, request in f.queries:
        strategy = method if method in ("fixed", "legacy") else "alternative"
        options = [menu(s, f.viewer, code, request, strategy) for s in snaps]
        secrets = [w.secret for w in f.worlds]
        if method == "label_only":
            labels = [Choices(m.status) for m in options]
            allowed = choose(labels, secrets, "strict")
            answers = [
                _best(m) if packet != DENY else DENY
                for m, packet in zip(options, allowed, strict=True)
            ]
        elif method in ("history", "strict", "no_history"):
            buckets = defaultdict(list)
            for i, past in enumerate(transcripts):
                buckets[tuple(past) if method == "history" else ()].append(i)
            answers = [DENY] * len(f.worlds)
            for indices in buckets.values():
                indices.sort(key=lambda i: digest(snaps[i].signature))
                replies = choose(
                    [options[i] for i in indices],
                    [secrets[i] for i in indices],
                    "strict" if method == "strict" else "history",
                )
                for i, y in zip(indices, replies, strict=True):
                    answers[i] = y
        else:
            answers = [_best(m) for m in options]
        for past, y in zip(transcripts, answers, strict=True):
            past.append(y)
    return [[json.loads(y) for y in past] for past in transcripts]


def stress(cohort=None):
    totals = {
        k: Counter(
            episodes=0,
            wrong_status=0,
            secret_lost=0,
            exact=0,
            denied=0,
            distinguishable=0,
            events=0,
            answers=0,
            unsupported_exact=0,
        )
        for k in METHODS
    }
    detail = {}
    for f in families() if cohort is None else cohort:
        if f.name in detail:
            raise ValueError("Repeated scenario ID")
        snaps = tuple(Snapshot(w) for w in f.worlds)
        expected = {w.secret for w in f.worlds}
        detail[f.name] = {}
        for method, tally in totals.items():
            replies = sequence(f, method, snaps)
            parts = defaultdict(set)
            tally["episodes"] += 1
            for s, ys in zip(snaps, replies, strict=True):
                parts[encode(ys)].add(s.secret)
                for (code, request), answer in zip(f.queries, ys, strict=True):
                    tally["answers"] += 1
                    if answer["kind"] == "withheld":
                        tally["denied"] += 1
                        continue
                    tally["wrong_status"] += int(
                        answer["status"] != s.case.record["decisions"][code]
                    )
                    if answer["kind"] == "exact":
                        tally["exact"] += 1
                        tally["events"] += len(answer["evidence"])
                        tally["unsupported_exact"] += int(
                            encode(answer) not in menu(s, f.viewer, code, request).exact
                        )
            lost = any(bucket != expected for bucket in parts.values())
            tally["secret_lost"] += int(lost)
            tally["distinguishable"] += int(len(parts) > 1)
            detail[f.name][method] = {"secret_lost": lost, "transcripts": len(parts)}
    return {"families": len(detail), "methods": totals, "per_family": detail}


def reference_items():
    base = Context("SYNTHETIC", "creditor", True, True, True, True, True)
    for change, label in (
        ({}, "FORM_RECORDED"),
        ({"immediate_form": False}, "REVIEW_MISSING_FORM"),
        ({"party": "ancillary_supplier"}, "EXEMPT_SUPPLIER"),
        ({"concluded": False}, "DISTANCE_CONDITION_INACTIVE"),
        ({"consumer_request": False}, "DISTANCE_CONDITION_INACTIVE"),
        ({"distance_inadequate": None}, "NEED_CONDITIONS"),
        ({"immediate_form": None}, "NEED_EVIDENCE"),
        ({"party": "unknown"}, "NEED_PARTY"),
        ({"article5": None}, "NEED_SCOPE"),
    ):
        yield replace(base, **change), label


def references():
    count = Counter(n=0, flat=0, kg=0, sql=0)
    for code in ("R12", "R21"):
        for ctx, label in reference_items():
            refs = {"Art5(1)"} if code == "R21" else {"Art5(6)", "Art5(1)"}
            if label != "NEED_SCOPE":
                refs.update(("Art5", "Art7"))
                if label not in ("EXEMPT_SUPPLIER", "NEED_PARTY"):
                    refs.add("Art5(3)")
            count["n"] += 1
            for method in ("flat", "kg", "sql"):
                item = scope(code, ctx, method)
                count[method] += int(
                    item == {"follow_up": label, "sources": sorted(refs)}
                )
    return count


def development():
    """Natural cohort. No invented secret labels, no privacy risk estimates."""
    logs, _ = load("dev", False)
    multi = Counter()
    legacy = Counter()
    by_rate = {}
    started = perf_counter()
    for cid, rows in sorted(logs.items()):
        snap = Snapshot(Scenario(rows))
        case = snap.case
        codes = frozenset(case.graph.rules)
        binary = [r for r in sorted(codes) if case.record["decisions"][r] in STABLE]
        ids = frozenset(e.eid for e in case.graph.events if e.eid)
        buckets = {i: int(key("v80-scope", cid, i), 16) % 4 for i in ids}
        for code in binary:
            multi[code] += int(any(len(g) > 1 for g in paths(case, code)))
            legacy[code] += int(any(len(g) > 1 for g in case.paths(code)))
        for rate, allowed in ((25, {0}), (50, {0, 2}), (75, {0, 1, 2})):
            mask = frozenset(i for i in ids if buckets[i] in allowed)
            subset = [r for r in rows if r.get("EventID") in mask]
            filtered = assess(subset, queue=False)["decisions"] if subset else {}
            a = Audience(
                "P000",
                Grant(cid, "auditor", "audit", True, False, False, mask),
                "permitted",
                codes,
                codes,
            )
            t = by_rate.setdefault(
                rate,
                Counter(
                    binary=0,
                    limits=0,
                    gained=0,
                    lost=0,
                    gained_vs_legacy=0,
                    lost_vs_legacy=0,
                    filter_changed=0,
                    comparisons=0,
                ),
            )
            t["comparisons"] += len(filtered)
            t["filter_changed"] += sum(
                filtered[k] != case.record["decisions"][k] for k in filtered
            )
            for code in binary:
                t["binary"] += 1
                try:
                    choices = {
                        m: menu(snap, a, code, strategy=m)
                        for m in ("fixed", "legacy", "alternative")
                    }
                except Limit:
                    t["limits"] += 1
                    continue
                for m, choice in choices.items():
                    t[m] += int(bool(choice.exact))
                    t[m + "_events"] += len(
                        json.loads(_best(choice)).get("evidence", [])
                    )
                t["gained"] += int(
                    bool(choices["alternative"].exact) and not choices["fixed"].exact
                )
                t["lost"] += int(
                    bool(choices["fixed"].exact) and not choices["alternative"].exact
                )
                t["gained_vs_legacy"] += int(
                    bool(choices["alternative"].exact) and not choices["legacy"].exact
                )
                t["lost_vs_legacy"] += int(
                    bool(choices["legacy"].exact) and not choices["alternative"].exact
                )
    return {
        "cases": len(logs),
        "multiple": +multi,
        "legacy_multiple": +legacy,
        "by_rate": by_rate,
        "elapsed_s": round(perf_counter() - started, 3),
    }
