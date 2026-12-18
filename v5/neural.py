"""Filter by graph constraints, score ambiguous matches on earlier neighbors only."""

import json
from dataclasses import dataclass
from functools import lru_cache
from math import log1p
from pathlib import Path

import numpy as np

from .graph import (
    CANCEL,
    CREATE,
    CREATED,
    DEV_SHA,
    ONLINE,
    REFUSE,
    SENT,
    STAGES,
    check_link,
    identifier,
    key,
    sha,
)

WEIGHTS = "a997f6e7e4e6f9440ba7fe58d8d277355094d671df057b66656fa5513f04e718"


@lru_cache(maxsize=1)
def bundle():
    raw = Path(__file__).with_name("mlp.json").read_bytes().replace(b"\r\n", b"\n")
    if sha(raw) != WEIGHTS:
        raise ValueError("Model drift")
    data = json.loads(raw)
    if data["source"] != DEV_SHA:
        raise ValueError("Unknown model provenance")
    return data


def fold(g):
    """Resolve once from original case identity. Never consult the future trace."""
    # The literal string "None" is the dev-trained model for unseen cases.
    return bundle()["cases"].get(key(g.case), "None")


def features(g, q):
    if q.act not in STAGES or q.life != "complete" or q.time is None:
        return [], []
    prefix = [e for e in g.events if e.time is not None and e.time < q.time and e.eid]
    unique = {e.eid: e for e in prefix}
    for eid, group in g.ids.items():
        if sum(e.time is not None and e.time < q.time for e in group) > 1:
            unique.pop(eid, None)
    origins = [
        e
        for e in unique.values()
        if e.act == CREATE
        and e.life == "complete"
        and identifier(e.values.get("OfferID")) in (None, e.eid)
    ]
    if len({e.time for e in origins}) != len(origins):
        return [], []
    origins.sort(key=lambda e: e.time, reverse=True)
    observed = {CREATED, SENT, ONLINE, "O_Returned", CANCEL, REFUSE}
    x = []
    for i, c in enumerate(origins):
        neighbors = [
            e
            for e in unique.values()
            if e.owner == c.eid
            and e.life == "complete"
            and e.time > c.time
            and e.act in observed
        ]
        last = max((e.time for e in neighbors), default=c.time)
        seen = {e.act for e in neighbors}
        x.append(
            [
                log1p((q.time - c.time) / 1e9) / 16,
                log1p((q.time - last) / 1e9) / 16,
                i == 0,
                i / max(len(origins) - 1, 1),
                min(len(neighbors), 6) / 6,
                CREATED in seen,
                bool({SENT, ONLINE} & seen),
                "O_Returned" in seen,
                CANCEL in seen,
                REFUSE in seen,
                *(STAGES[q.act] == s for s in range(4)),
            ]
        )
    return [e.eid for e in origins], x


@dataclass(frozen=True)
class Ranking:
    """Ordered IDs are diagnostic. Only selected IDs are sent for verification."""

    reason: str
    candidates: tuple = ()
    feasible: tuple = ()
    ordered: tuple = ()
    selected: tuple = ()
    issued_by: str = "none"
    confidence: float | None = None
    model_name: str | None = None


def _score(x, m):
    activation = np.tanh(
        np.einsum("ni,ij->nj", np.asarray(x, dtype=float), m["hidden"]) + m["bias"]
    )
    logits = np.einsum("ni,i->n", activation, m["output"])
    order = np.argsort(-logits, kind="stable")
    mass = np.exp((logits - logits.max()) / m["temperature"])
    return order, float(mass[order[0]] / mass.sum())


def assess(g, q, *, model_name=None):
    """The supplied graph defines the observation horizon of the structural gate.

    The pinned temperature and threshold are transferred unchanged. The filtered
    candidate set changes the score denominator, so confidence is exploratory.
    Neither singleton nor model selection attests a link.
    """
    if q.owner or q.act not in STAGES or g.issue(q):
        return Ranking("invalid_query")
    docs, x = features(g, q)
    if not docs:
        return Ranking("no_prior_or_unambiguous_origin")
    candidates = tuple(docs)
    indices = [i for i, owner in enumerate(docs) if check_link(g, q, owner) is None]
    valid = tuple(docs[i] for i in indices)
    if not valid:
        return Ranking("no_feasible", candidates)
    if len(valid) == 1:
        return Ranking("unique_candidate", candidates, valid, valid, valid, "symbolic")
    name = fold(g) if model_name is None else model_name
    known = bundle()["cases"].get(key(g.case))
    if name not in bundle()["models"] or (known is not None and name != known):
        raise ValueError("Invalid model or changed out-of-fold assignment")
    model = bundle()["models"][name]
    # Preserve coordinates from the original feature extractor. Compute no logits
    # for ineligible offers. Gates run before inspecting independent evidence.
    order, confidence = _score([x[i] for i in indices], model)
    ranked = tuple(valid[i] for i in order)
    accept = model["threshold"] is not None and confidence >= model["threshold"]
    return Ranking(
        "ranked" if accept else "below_threshold",
        candidates,
        valid,
        ranked,
        ranked[:2] if accept else (),
        "mlp" if accept else "none",
        confidence,
        name,
    )


def rank(g, q, *, model_name=None):
    return list(assess(g, q, model_name=model_name).selected)
