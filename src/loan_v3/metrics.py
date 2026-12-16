"""Technical D4 evaluation only. This module does not call the generator or checker."""

from __future__ import annotations

import hashlib
import json
import re
from collections import Counter, defaultdict
from itertools import combinations

import numpy as np

STATUSES = ("POSITIVE", "ZERO", "INSUFFICIENT", "CONFLICT", "NOT_ACTIVATED")
SIGNALS = frozenset(("POSITIVE", "ZERO"))
SEED = 719304


def _ratio(n, d):
    return n / d if d else None


def _name(value):
    return isinstance(value, str) and bool(value.strip()) and value.strip() == value


def _index(rows):
    result = {}
    for row in rows:
        if (
            not isinstance(row, dict)
            or not _name(row.get("uid"))
            or row["uid"] in result
        ):
            raise ValueError("Expected distinct, non-empty uid")
        result[row["uid"]] = row
    if not result:
        raise ValueError("No evaluation units")
    return result


def _strings(items):
    if (
        not isinstance(items, list)
        or not all(_name(k) for k in items)
        or len(set(items)) != len(items)
    ):
        raise ValueError("Expected distinct string identifiers")
    return frozenset(items)


def _requests(items, *, reference=False):
    if not isinstance(items, list):
        raise TypeError("Expected a list of alternative request sets")
    values = frozenset(_strings(option) for option in items)
    if len(values) != len(items) or (len(values) > 1 and frozenset() in values):
        raise ValueError("Duplicate or empty alternative")
    if reference and any(a < b for a in values for b in values):
        raise ValueError("Reference alternatives must be minimal")
    return values - {frozenset()}


def _validate_gold(refs):
    for g in refs.values():
        if (
            not all(_name(g.get(k)) for k in ("scenario", "group", "owner"))
            or g.get("status") not in STATUSES
            or not all(
                type(g.get(k)) is bool for k in ("identifiable", "available", "multi")
            )
        ):
            raise ValueError("Invalid D4 reference")
        owners = _strings(g.get("owners"))
        if (
            g["owner"] not in owners
            or (g["identifiable"] and len(owners) != 1)
            or (g["status"] in SIGNALS and not g["identifiable"])
        ):
            raise ValueError("Inconsistent reference owner")
        _requests(g.get("minimal"), reference=True)
        if g.get("paired_uid") is not None:
            peer = refs.get(g["paired_uid"], {})
            if (
                g["scenario"] != "G9"
                or peer.get("scenario") not in {f"G{i}" for i in range(1, 9)}
                or peer.get("group") != g["group"]
                or peer.get("status") != g["status"]
            ):
                raise ValueError("Invalid G9 reference pair")


def _record(g, p, *, paired_twin=False):
    if (
        not isinstance(p, dict)
        or p.get("status") not in STATUSES
        or "confirmed" not in p
        or type(p.get("top_tied", False)) is not bool
        or not (p["confirmed"] is None or _name(p["confirmed"]))
    ):
        raise ValueError("Invalid technical prediction")
    candidates = _strings(p.get("candidates"))
    requests = _requests(p.get("requests"))
    minimal = _requests(g["minimal"])
    true = g["status"]
    predicted = p["status"]
    decision = predicted in SIGNALS
    confirmation = p["confirmed"] is not None
    right_owner = g["identifiable"] and p["confirmed"] == g["owner"]
    unsafe = confirmation and not right_owner
    unsupported = decision and (not right_owner or true not in SIGNALS)
    correct = true == predicted
    grounded = correct and not unsafe and not unsupported
    # Everyone is scored once per observation. An arbitrary hidden twin is not a target.
    query = true != "NOT_ACTIVATED"
    expected = frozenset(g["owners"]) if g["available"] else frozenset()
    captured = query and bool(expected) and expected <= candidates
    # Ranking is retrospective only. G7 twins and their G9 controls must never
    # reward an arbitrary choice of the unobservable hidden world.
    rankable = (
        query
        and g["available"]
        and not g["identifiable"]
        and "worlds" not in g
        and g["scenario"] != "G7"
        and not paired_twin
    )
    return {
        "group": g["group"],
        "scenario": g["scenario"],
        "true": true,
        "predicted": predicted,
        # Aliases are independently re-keyed between a base query and G9.
        "confirmation_state": (confirmation, right_owner),
        "candidate_relevance": tuple(c in expected for c in p["candidates"]),
        "requests": requests,
        "confirmed": confirmation,
        "unsafe_confirmations": unsafe,
        "decisions": decision,
        "unsupported_decisions": unsupported,
        "wrong_decisions": decision and not correct,
        "decidable": true in SIGNALS,
        "missed_decisions": true in SIGNALS and not decision,
        "correct": correct,
        "grounded": grounded,
        "query": query,
        "captured": captured,
        "rankable": rankable,
        "hidden_top1_hit": rankable
        and not p.get("top_tied", False)
        and p["candidates"][:1] == [g["owner"]],
        "hidden_budget_hit": rankable and g["owner"] in candidates,
        "candidate_count": len(candidates) if query else 0,
        "needs_request": bool(minimal),
        "hit": bool(minimal & requests),
        "sound": bool(minimal) and bool(requests) and requests <= minimal,
        "exact": requests == minimal,
        "exact_needed": bool(minimal) and requests == minimal,
        "unnecessary": not minimal and bool(requests),
        "single": not g["multi"],
        "multi": g["multi"],
        "identifiable": g["identifiable"],
        "candidate_only": query and not g["identifiable"],
        "ambiguous": query and len(g["owners"]) > 1,
        "available": g["available"],
        "unavailable": not g["available"],
        "on_target": g.get("off_target") is False,
        "off_target": g.get("off_target") is True,
    }


def _classification(pairs):
    conf = Counter(pairs)
    n = conf.total()
    f1 = {}
    for label in STATUSES:
        support = sum(conf[label, p] for p in STATUSES)
        outputs = sum(conf[g, label] for g in STATUSES)
        if support:
            f1[label] = 2 * conf[label, label] / (support + outputs)
    return {
        "n": n,
        "status_accuracy": _ratio(sum(conf[s, s] for s in STATUSES), n),
        "macro_f1": _ratio(sum(f1.values()), len(f1)),
        "f1": f1,
        "confusion": {s: {t: conf[s, t] for t in STATUSES} for s in STATUSES},
    }


def _summary(rows):
    def count(field):
        return sum(r[field] for r in rows)

    n = len(rows)
    stats = _classification((r["true"], r["predicted"]) for r in rows)
    stats.update(
        {
            k: count(k)
            for k in (
                "confirmed",
                "unsafe_confirmations",
                "decisions",
                "wrong_decisions",
                "unsupported_decisions",
                "decidable",
                "missed_decisions",
            )
        }
    )
    stats.update(
        grounded_accuracy=_ratio(count("grounded"), n),
        decision_coverage=_ratio(count("decisions"), n),
        unsupported_decision_rate=_ratio(
            count("unsupported_decisions"), count("decisions")
        ),
        wrong_decision_rate=_ratio(count("wrong_decisions"), count("decisions")),
        unsafe_confirmation_rate=_ratio(
            count("unsafe_confirmations"), count("confirmed")
        ),
        missed_decision_rate=_ratio(count("missed_decisions"), count("decidable")),
        queries=count("query"),
        all_owners_recall=_ratio(count("captured"), count("query")),
        ranking_queries=count("rankable"),
        hidden_top1=_ratio(count("hidden_top1_hit"), count("rankable")),
        hidden_recall_at_budget=_ratio(count("hidden_budget_hit"), count("rankable")),
        mean_candidates=_ratio(count("candidate_count"), count("query")),
        request_units=count("needs_request"),
        minimal_hit=_ratio(count("hit"), count("needs_request")),
        minimal_sound=_ratio(count("sound"), count("needs_request")),
        minimal_exact=_ratio(count("exact"), n),
        minimal_exact_when_needed=_ratio(count("exact_needed"), count("needs_request")),
        unnecessary_request_rate=_ratio(
            count("unnecessary"), n - count("needs_request")
        ),
    )
    return stats


def _invariance(refs, records):
    pairs = [
        (records[uid], records[g["paired_uid"]])
        for uid, g in refs.items()
        if g.get("paired_uid") is not None
    ]
    n = len(pairs)
    result = {"n": n}
    for metric, key in (
        ("status", "predicted"),
        ("confirmation_state", "confirmation_state"),
        ("candidate_relevance", "candidate_relevance"),
        ("requests", "requests"),
    ):
        result[metric] = _ratio(sum(a[key] == b[key] for a, b in pairs), n)
    result["both_grounded"] = _ratio(
        sum(a["grounded"] and b["grounded"] for a, b in pairs), n
    )
    return result


def _breakdown(refs, records):
    rows = list(records.values())
    scenarios = defaultdict(list)
    groups = defaultdict(list)
    for r in rows:
        scenarios[r["scenario"]].append(r)
        groups[r["group"]].append(r)
    values = [
        sum(r["grounded"] for r in items) / len(items) for items in groups.values()
    ]
    return {
        "all": _summary(rows),
        "by_scenario": {s: _summary(items) for s, items in sorted(scenarios.items())},
        "by_group": {
            k: _summary([r for r in rows if r[k]])
            for k in (
                "single",
                "multi",
                "identifiable",
                "candidate_only",
                "ambiguous",
                "available",
                "unavailable",
                "on_target",
                "off_target",
            )
        },
        "applications": len(groups),
        "application_macro_grounded_accuracy": sum(values) / len(values),
        "application_all_grounded": sum(v == 1 for v in values) / len(values),
        "invariance": _invariance(refs, records),
    }


# Numerator and denominator are resampled jointly for each method and metric.
_RATIOS = {
    "status_accuracy": ("correct", None),
    "grounded_accuracy": ("grounded", None),
    "unsafe_confirmations_per_unit": ("unsafe_confirmations", None),
    "unsupported_decisions_per_unit": ("unsupported_decisions", None),
    "decision_coverage": ("decisions", None),
    "all_owners_recall": ("captured", "query"),
    "hidden_top1": ("hidden_top1_hit", "rankable"),
    "hidden_recall_at_budget": ("hidden_budget_hit", "rankable"),
    "mean_candidates": ("candidate_count", "query"),
    "minimal_sound": ("sound", "needs_request"),
    "minimal_exact": ("exact", None),
    "minimal_exact_when_needed": ("exact_needed", "needs_request"),
}


def _paired(observations, reps):
    """Percentile intervals for micro differences, clustering all variants of one application."""
    first = next(iter(observations.values()))
    groups = {
        key: i for i, key in enumerate(sorted({r["group"] for r in first.values()}))
    }
    n = len(groups)
    counts = np.zeros((n, len(observations), len(_RATIOS), 2), dtype=np.float64)
    for index, records in enumerate(observations.values()):
        for r in records.values():
            counts[groups[r["group"]], index] += [
                (r[value], r[base] if base else 1) for value, base in _RATIOS.values()
            ]
    names = list(observations)
    draws = reps if n > 1 and len(names) > 1 else 0
    sums = np.empty((draws + 1, *counts.shape[1:]))
    sums[0] = counts.sum(axis=0)
    rng = np.random.default_rng(SEED)
    for i in range(1, draws + 1):
        weights = np.bincount(rng.integers(0, n, n), minlength=n)
        sums[i] = np.einsum("i,ijkl->jkl", weights, counts)
    with np.errstate(invalid="ignore"):
        estimates = sums[..., 0] / sums[..., 1]
    comparisons = []
    for i, j in combinations(range(len(names)), 2):
        diff = estimates[:, j] - estimates[:, i]
        results = {}
        for k, key in enumerate(_RATIOS):
            delta = diff[0, k]
            values = diff[1:, k]
            # No silent substitution of zero for missing retrieval/request denominators.
            valid = int(np.isfinite(values).sum())
            ci = (
                np.quantile(values, [0.025, 0.975]).tolist()
                if draws and valid == draws
                else None
            )
            results[key] = {
                "delta": float(delta) if np.isfinite(delta) else None,
                "ci95": ci,
                "valid_replicates": valid,
            }
        comparisons.append({"method": names[j], "minus": names[i], "metrics": results})
    return {
        "unit": "application",
        "groups": n,
        "seed": SEED,
        "replicates": draws,
        "comparisons": comparisons,
    }


def score(gold: list[dict], predictions: list[dict], *, bootstrap=500) -> dict:
    """Compare identical units. A correct signal without a confirmed owner is unsupported."""
    if type(bootstrap) is not int or bootstrap < 0:
        raise ValueError("Expected a nonnegative bootstrap count")
    refs = _index(gold)
    submitted = _index(predictions)
    if refs.keys() != submitted.keys():
        raise ValueError("Prediction uid mismatch")
    _validate_gold(refs)
    observations = {}
    for uid in sorted(refs):
        methods = submitted[uid].get("methods")
        if (
            not isinstance(methods, dict)
            or not methods
            or not all(_name(m) for m in methods)
            or (observations and observations.keys() != methods.keys())
        ):
            raise ValueError("Inconsistent methods")
        for method in sorted(methods):
            observations.setdefault(method, {})[uid] = _record(
                refs[uid],
                methods[method],
                paired_twin=refs.get(refs[uid].get("paired_uid"), {}).get("scenario")
                == "G7",
            )
    return {
        "unit": "observed D4 query",
        "hidden_ranking_scope": "Descriptive retrieval of the masked source owner for active unresolved queries with an available candidate, excluding latent twins. This metric never validates ownership.",
        "groups": len({g["group"] for g in refs.values()}),
        "n": len(refs),
        "methods": {m: _breakdown(refs, v) for m, v in observations.items()},
        "paired_bootstrap": _paired(observations, bootstrap),
    }


_FIELDS = ("activity", "time", "lifecycle", "offer_id", "event_id", "score")


def _fingerprint(events):
    if not isinstance(events, list) or any(not isinstance(e, dict) for e in events):
        raise ValueError("Expected a list of events")
    aliases = {}

    def value(name, v):
        if name not in {"event_id", "offer_id"} or v is None:
            return v
        return aliases.setdefault(v, len(aliases))

    raw = [[value(k, e.get(k)) for k in _FIELDS] for e in events]
    return hashlib.sha256(
        json.dumps(raw, sort_keys=True, allow_nan=False).encode()
    ).digest()


def _features(uid, events, duplicates):
    missing = tuple(
        sum(e.get(key) is None or e.get(key) == "" for e in events) for key in _FIELDS
    )
    activities = tuple(sorted(Counter(str(e.get("activity")) for e in events).items()))
    # Exact sequence signatures rarely repeat across applications. This coarse
    # probe sees only local missingness, row shape and repeated keys, never
    # score values, time order, or an acceptance-to-creation join.
    accept = [e for e in events if e.get("activity") == "O_Accepted"]
    create = [e for e in events if e.get("activity") == "O_Create Offer"]
    ids = [e["event_id"] for e in create if e.get("event_id")]
    surface = (
        bool(accept),
        any(not e.get("offer_id") for e in accept),
        any(not e.get("time") for e in create),
        any(e.get("score") in (None, "") for e in create),
        any(e.get("offer_id") for e in create),
        len(set(ids)) != len(ids),
    )
    return {
        "majority": 0,
        "id_prefix": uid[:3],
        "id_format": (len(uid), re.sub(r"[0-9]+", "#", uid)[:12]),
        "length": len(events),
        "duplicate": duplicates,
        "missing": missing,
        "activities": activities,
        "shape_only": (len(events), duplicates, missing, activities),
        "surface_only": surface,
    }


def _plurality(counts):
    return max(STATUSES, key=lambda s: counts[s])


def shortcuts(blind: list[dict], gold: list[dict]) -> dict:
    """Group-out probes. Only duplicate frequency uses the entire unlabelled batch."""
    refs = _index(gold)
    data = _index(blind)
    if data.keys() != refs.keys():
        raise ValueError("Blind uid mismatch")
    forbidden = {
        "group",
        "scenario",
        "status",
        "owner",
        "owners",
        "minimal",
        "paired_uid",
        "identifiable",
        "available",
        "multi",
        "methods",
        "worlds",
        "off_target",
        "label",
        "ground_truth",
        "case_id",
        "split",
        "gold",
    }
    for uid, g in refs.items():
        if (
            not _name(g.get("group"))
            or g.get("status") not in STATUSES
            or forbidden.intersection(data[uid])
            or any(
                isinstance(e, dict) and forbidden.intersection(e)
                for e in data[uid].get("events") or ()
            )
        ):
            raise ValueError("Invalid group, label or reference fields in blind input")
    unique = {r["group"] for r in refs.values()}
    groups = sorted(unique, key=lambda g: hashlib.sha256(g.encode()).digest())
    k = min(5, len(groups))
    fold = {g: i % k for i, g in enumerate(groups)}
    keys = {uid: _fingerprint(r.get("events")) for uid, r in data.items()}
    counts = Counter(keys.values())
    group_sets = defaultdict(set)
    labels = defaultdict(set)
    features = {}
    for uid, key in keys.items():
        group_sets[key].add(refs[uid]["group"])
        labels[key].add(refs[uid]["status"])
        features[uid] = _features(uid, data[uid]["events"], counts[key])
    duplicate_by_status = Counter(
        refs[uid]["status"] for uid, key in keys.items() if counts[key] > 1
    )
    audit = {
        "duplicate_rows": duplicate_by_status.total(),
        "duplicate_by_status": dict(sorted(duplicate_by_status.items())),
        "cross_group_duplicate_rows": sum(
            len(group_sets[key]) > 1 for key in keys.values()
        ),
        "contradictory_blind_keys": sum(len(s) > 1 for s in labels.values()),
    }
    probes = {}
    # A single independent group has no out-of-sample training set.
    if k > 1:
        for feature in next(iter(features.values())):
            pairs = []
            seen = 0
            for i in range(k):
                train = defaultdict(Counter)
                support = Counter()
                test = []
                for uid, g in refs.items():
                    if fold[g["group"]] == i:
                        test.append(uid)
                    else:
                        train[features[uid][feature]][g["status"]] += 1
                        support[g["status"]] += 1
                for uid in test:
                    key = features[uid][feature]
                    seen += int(key in train)
                    guess = _plurality(train.get(key, support))
                    pairs.append((refs[uid]["status"], guess))
            probes[feature] = {
                **_classification(pairs),
                "seen_key_rate": seen / len(pairs),
            }
    return {
        "n": len(refs),
        "groups": len(groups),
        "folds": k if k > 1 else 0,
        "features": probes,
        "audit": audit,
        "duplicate_scope": "transductive, unlabelled batch",
    }
