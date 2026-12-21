"""Deterministic finite-world release predicates. Internal data only."""

import json
from collections import defaultdict
from dataclasses import dataclass
from itertools import product
from math import prod

DENY = '{"kind":"withheld"}'


def encode(data):
    return json.dumps(
        data, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
    )


@dataclass(frozen=True)
class Choices:
    status: str = DENY
    exact: tuple[str, ...] = ()
    public_label: str = DENY


def preserves(outputs, secrets):
    """For each observable output the entire prior set of secret values remains possible."""
    partitions = defaultdict(set)
    for packet, secret in zip(outputs, secrets, strict=True):
        partitions[packet].add(secret)
    return all(bucket == set(secrets) for bucket in partitions.values())


def _history(menus, secrets, budget):
    # A symbol must be available in at least one world for EVERY secret.
    # Otherwise no assignment using that symbol could meet the policy.
    domains = [
        tuple(dict.fromkeys((*m.exact, m.status, m.public_label, DENY))) for m in menus
    ]
    support = defaultdict(set)
    for domain, secret in zip(domains, secrets, strict=True):
        for answer in domain:
            support[answer].add(secret)
    required = set(secrets)
    feasible = [
        tuple(x for x in domain if support[x] == required) for domain in domains
    ]
    if prod(map(len, feasible)) > budget:
        # A uniform conservative response, never an unverified partial solution.
        return (DENY,) * len(menus)

    def score(x):
        obj = json.loads(x)
        return (
            int(obj["kind"] == "exact"),
            int(x != DENY),
            -len(obj.get("evidence", ())),
        )

    scores = {x: score(x) for domain in feasible for x in domain}

    def utility(outputs):
        return tuple(sum(col) for col in zip(*(scores[x] for x in outputs)))

    # Domains are sorted independently of the actual record. Resolve ties
    # using the caller's stable world IDs (see service.Session).
    return max((x for x in product(*feasible) if preserves(x, secrets)), key=utility)


def choose(menus, secrets, mode, budget=65536):
    """Prefer a complete proof, then permitted status, then uniform suppression."""
    if not menus or len(menus) != len(secrets):
        raise ValueError("Inconsistent policy domain")
    denied = (DENY,) * len(menus)
    if mode == "permitted":
        if len(menus) != 1 or secrets[0] is not None:
            return denied
        return (next(iter(menus[0].exact), menus[0].status),)
    if (
        mode not in ("strict", "history")
        or len(set(secrets)) < 2
        or any(type(x) is not str or not x for x in secrets)
    ):
        return denied
    common = set(menus[0].exact)
    for menu in menus[1:]:
        common.intersection_update(menu.exact)
    if mode == "history":
        return _history(menus, secrets, budget)
    if common:
        best = min(common, key=lambda x: (len(json.loads(x)["evidence"]), x))
        return (best,) * len(menus)
    labels = tuple(m.status for m in menus)
    if len(set(labels)) == 1:
        return labels
    general = tuple(m.public_label for m in menus)
    return general if len(set(general)) == 1 else denied
