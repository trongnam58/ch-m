"""Advisory temporal link retrieval. None of the rankings can assert an offer link.

An example is an observed child with its own edge hidden. Only strictly prior
edges in its application can contribute to candidate features. Both learned
rankers minimize a listwise softmax loss on queries with competing documents.
"""

from collections import Counter, defaultdict
from dataclasses import dataclass, replace
from math import log1p

import numpy as np

from src.loan_v3.common import key
from v38 import PLAN as BASELINE
from v38 import faults, metrics
from v38 import model as m

FOLDS = 5
SEED = 3901
HIDDEN = 8
STEPS = 96
RATE = 0.035
PENALTY = 0.01
METHODS = ("chronology", "heuristic", "linear", "neural")
SEND = {m.SENT, m.ONLINE}
STAGES = {m.CREATED: 0, m.SENT: 1, m.ONLINE: 1, m.ACCEPT: 2, m.CANCEL: 3}
OBSERVED = {m.CREATED, *SEND, "O_Returned", "O_Refused", m.CANCEL}
BUDGET = BASELINE["retrieval"]["budget"]
if BUDGET != 2:
    raise ValueError("E03 must retain its original two-document budget")


@dataclass(frozen=True, slots=True)
class Model:
    applications: int
    training_queries: int
    # None means no trainable comparisons. Fallback is explicit in the report.
    linear: np.ndarray | None = None
    hidden: np.ndarray | None = None
    bias: np.ndarray | None = None
    output: np.ndarray | None = None


def group_key(events):
    """A conservative split guard, invariant to relabeling and a shifted clock."""
    start = min((e.time for e in events if e.time is not None), default=0)
    return key(
        sorted(
            (e.time is None, 0 if e.time is None else e.time - start, e.act, e.life)
            for e in events
        )
    )


def _features(events, query):
    # Event IDs are equality keys only. Neither ID order, row position, terms,
    # score nor application outcomes are features. Ties cannot reveal row order.
    if query.time is None or query.life != "complete":
        return [], [], []
    prior = {}
    conflicts = set()
    for e in events:
        if e.time is None or e.time >= query.time or not e.eid:
            continue
        signature = (e.time, e.act, e.offer, e.life)
        if prior.setdefault(e.eid, signature) != signature:
            conflicts.add(e.eid)
    origins = {
        eid: t
        for eid, (t, act, owner, life) in prior.items()
        if eid not in conflicts
        and act == m.CREATE
        and life == "complete"
        and owner in (eid, None)
    }
    if len(set(origins.values())) != len(origins):
        # The chronological comparator cannot order competing tied documents.
        return [], [], []
    history = defaultdict(list)
    for eid, (t, act, owner, life) in prior.items():
        if (
            eid not in conflicts
            and life == "complete"
            and owner in origins
            and t > origins[owner]
            and act in OBSERVED
        ):
            history[owner].append((t, act))

    docs = sorted(origins, key=origins.get, reverse=True)
    stage = STAGES[query.act]
    vectors = []
    priorities = []
    for i, doc in enumerate(docs):
        t = origins[doc]
        neighbors = history[doc]
        last = max((s for s, _ in neighbors), default=t)
        seen = {act for _, act in neighbors}
        created = m.CREATED in seen
        sent = bool(SEND & seen)
        returned = "O_Returned" in seen
        closed = m.CANCEL in seen or "O_Refused" in seen
        # A non-learned baseline: prefer open offers at the expected stage,
        # then the most recent linked activity and the most recent creation.
        context = ((not created,), (not sent, created), (returned, sent), (sent,))[
            stage
        ]
        priorities.append((not closed, *context, last, t))
        vectors.append(
            (
                log1p((query.time - t) / 1e9) / 16,
                log1p((query.time - last) / 1e9) / 16,
                i == 0,
                i / max(len(docs) - 1, 1),
                min(len(neighbors), 6) / 6,
                created,
                sent,
                returned,
                m.CANCEL in seen,
                "O_Refused" in seen,
                *(stage == s for s in range(4)),
            )
        )
    return docs, vectors, priorities


def _linear_matrix(x):
    # Allow activity-specific interactions even for the non-neural comparator.
    interaction = np.einsum("ni,nj->nij", x[:, -4:], x[:, :-4])
    return np.column_stack((x[:, :-4], interaction.reshape(len(x), -1)))


def _forward(x, hidden, bias, output):
    activation = np.tanh(np.einsum("ni,ij->nj", x, hidden) + bias)
    return np.einsum("ni,i->n", activation, output), activation


def _train(examples):
    sizes = np.array([len(x) for x, _ in examples])
    starts = sizes.cumsum() - sizes
    targets = starts + np.array([target for _, target in examples])
    x = np.concatenate([np.asarray(v, dtype=float) for v, _ in examples])
    linear_x = _linear_matrix(x)
    rng = np.random.default_rng(SEED)
    params = [
        np.zeros(linear_x.shape[1]),
        rng.normal(0, 1 / np.sqrt(x.shape[1]), (x.shape[1], HIDDEN)),
        np.zeros(HIDDEN),
        rng.normal(0, 1 / np.sqrt(HIDDEN), HIDDEN),
    ]
    momentum = [np.zeros_like(v) for v in params]
    variance = [np.zeros_like(v) for v in params]

    def residual(logits):
        exp = np.exp(logits - np.repeat(np.maximum.reduceat(logits, starts), sizes))
        p = exp / np.repeat(np.add.reduceat(exp, starts), sizes)
        p[targets] -= 1
        return p / len(examples)

    # Full-batch Adam with deterministic reductions. No early stopping on test cases.
    for step in range(1, STEPS + 1):
        linear, hidden, bias, output = params
        dl = residual(np.einsum("ni,i->n", linear_x, linear))
        logits, h = _forward(x, hidden, bias, output)
        dy = residual(logits)
        dh = dy[:, None] * output * (1 - h * h)
        gradients = (
            np.einsum("ni,n->i", linear_x, dl),
            np.einsum("ni,nj->ij", x, dh),
            dh.sum(axis=0),
            np.einsum("ni,n->i", h, dy),
        )
        for param, grad, u, v in zip(
            params, gradients, momentum, variance, strict=True
        ):
            grad += PENALTY * param
            u[:] = 0.9 * u + 0.1 * grad
            v[:] = 0.999 * v + 0.001 * grad * grad
            param -= (
                RATE * (u / (1 - 0.9**step)) / (np.sqrt(v / (1 - 0.999**step)) + 1e-8)
            )
    for a in params:
        if not np.isfinite(a).all():
            raise ArithmeticError("Non-finite link ranking parameter")
        a.setflags(write=False)
    return params


def fit(dev_logs):
    """Train only on attributed source edges in the supplied training cases."""
    examples = []
    for rows in dev_logs.values():
        for q in rows:
            if q.act not in STAGES or not q.offer:
                continue
            docs, x, _ = _features(rows, replace(q, offer=None))
            if len(docs) > 1 and q.offer in docs:
                examples.append((x, docs.index(q.offer)))
    if not examples:
        return Model(len(dev_logs), 0)
    return Model(len(dev_logs), len(examples), *_train(sorted(examples)))


def _rank(events, q, model):
    docs, vectors, priorities = _features(events, q)
    result = dict.fromkeys(METHODS, docs)
    if len(docs) < 2:
        return result

    def order(values):
        return [
            docs[i]
            for i in sorted(range(len(docs)), key=values.__getitem__, reverse=True)
        ]

    result["heuristic"] = order(priorities)
    if model is not None and model.linear is not None:
        x = np.asarray(vectors, dtype=float)
        result["linear"] = order(np.einsum("ni,i->n", _linear_matrix(x), model.linear))
        result["neural"] = order(_forward(x, model.hidden, model.bias, model.output)[0])
    return result


def rank(events, model, method="neural"):
    """Return advisory creation IDs for orphan children, indexed by source row."""
    if method not in METHODS or (method in {"linear", "neural"} and model is None):
        raise ValueError("Select a supported method and supply its fitted model")
    result = {}
    for q in events:
        if q.act in STAGES and not q.offer:
            if q.pos in result:
                raise ValueError("Duplicate query position")
            result[q.pos] = _rank(events, q, model)[method]
    return result


def _splits(dev_logs, eval_logs, same_split):
    if not eval_logs:
        raise ValueError("Missing evaluation cases")
    dev_shapes = {cid: group_key(rows) for cid, rows in dev_logs.items()}
    shapes = {cid: group_key(rows) for cid, rows in eval_logs.items()}
    if same_split:
        if dev_shapes != shapes:
            raise ValueError("OOF requires the same case inventory and event traces")
        # Grouping is fixed before corruption. The split digest and case ID
        # are never supplied to either model's feature extractor.
        groups = defaultdict(set)
        for cid, shape in shapes.items():
            groups[int(shape[:16], 16) % FOLDS].add(cid)
        for fold, held in sorted(groups.items()):
            train = {cid: rows for cid, rows in dev_logs.items() if cid not in held}
            yield fold, held, fit(train)
    else:
        if set(dev_logs) & set(eval_logs) or set(dev_shapes.values()) & set(
            shapes.values()
        ):
            raise ValueError(
                "Development/evaluation overlap, including relabelled or time-shifted aliases"
            )
        yield None, set(eval_logs), fit(dev_logs)


def models_for(dev_logs, eval_logs, same_split):
    """Assign only a model that could not train on the corresponding application."""
    return {
        cid: model
        for _, ids, model in _splits(dev_logs, eval_logs, same_split)
        for cid in ids
    }


def _summary(bucket):
    result = {}
    for method in METHODS:
        c = bucket[method]
        result[method] = {
            k: c[k]
            for k in (
                "requests",
                "first",
                "recovered",
                "opened",
                "no_candidates",
                "target_outside_candidates",
            )
        }
        for name, num, den in (
            ("recall_at_1", "first", "requests"),
            ("recall_at_2", "recovered", "requests"),
            ("opens_per_request", "opened", "requests"),
            ("opens_per_recovery", "opened", "recovered"),
        ):
            result[method][name] = metrics.ratio(c[num], c[den])
    return result


def _paired(cases):
    # Aggregate within seed, then average represented seeds in each application.
    # The CI is conditional on the fitted models, not a population inference.
    out = {}
    for control in METHODS[:-1]:
        pairs = {}
        for measure in ("recall_at_1", "recall_at_2", "opens_per_request"):
            diffs = {
                cid: [s["neural"][measure] - s[control][measure] for s in cases[cid]]
                for cid in cases
            }
            stats = metrics.paired([], diffs)["secondary"]
            pairs[measure] = {
                "applications": stats["n"],
                "difference": stats["B7_minus_B6_recovery"],
                "paired_bootstrap_95": stats["paired_bootstrap_95"],
            }
        out["neural_minus_" + control] = pairs
    return out


def evaluate(dev_logs, eval_logs, same_split):
    """Reproduce v3.8 E03 MCAR 20% interventions with case-disjoint fitting."""
    models = {}
    audit = []
    for fold, ids, model in _splits(dev_logs, eval_logs, same_split):
        models.update(dict.fromkeys(ids, model))
        audit.append(
            {
                "fold": fold,
                "evaluation_applications": len(ids),
                "evaluation_digest": key(sorted(ids)),
                "training_applications": model.applications,
                "training_queries": model.training_queries,
                "fallback": model.linear is None,
            }
        )
    scopes = ("all", "multi", "beyond_budget")
    totals = {scope: defaultdict(Counter) for scope in scopes}
    cases = {scope: defaultdict(list) for scope in scopes}
    by_seed = {}
    for label, chosen, _, n in faults.scenarios(eval_logs):
        if not label.startswith("E03/MCAR/20/"):
            continue
        seed = label.split("/")[-1]
        aggregate = {scope: defaultdict(Counter) for scope in scopes}
        for cid, positions in chosen.items():
            source = eval_logs[cid]
            view = faults.apply(source, "E03", positions)
            answers = {q.pos: q.offer for q in source if q.pos in positions}
            per_case = {scope: defaultdict(Counter) for scope in scopes}
            for q in view:
                if q.pos not in positions:
                    continue
                ranked = _rank(view, q, models[cid])
                # Truth is used only after ranking the entire corrupted prefix.
                target = answers[q.pos]
                for method, docs in ranked.items():
                    opened = docs[:BUDGET]
                    hit = target in opened
                    cost = {
                        "requests": 1,
                        "first": int(bool(opened) and opened[0] == target),
                        "recovered": int(hit),
                        "opened": opened.index(target) + 1 if hit else len(opened),
                        "no_candidates": int(not docs),
                        "target_outside_candidates": int(target not in docs),
                    }
                    per_case["all"][method].update(cost)
                    if len(docs) > 1:
                        per_case["multi"][method].update(cost)
                    if len(docs) > BUDGET:
                        per_case["beyond_budget"][method].update(cost)
            for scope in scopes:
                if per_case[scope]:
                    cases[scope][cid].append(_summary(per_case[scope]))
                for method, costs in per_case[scope].items():
                    aggregate[scope][method].update(costs)
                    totals[scope][method].update(costs)
        if any(aggregate["all"][method]["requests"] != n for method in METHODS):
            raise ValueError("Masked events missing from evaluation")
        by_seed[seed] = {s: _summary(aggregate[s]) for s in scopes}
    return {
        "settings": {
            "task": "E03/MCAR/20",
            "seeds": BASELINE["seeds"],
            "budget": BUDGET,
            "training": "grouped_oof" if same_split else "dev_only",
            "folds": FOLDS if same_split else 1,
            "hidden": HIDDEN,
            "steps": STEPS,
            "seed": SEED,
            "rate": RATE,
            "penalty": PENALTY,
            "advisory_only": True,
        },
        "models": audit,
        "by_seed": by_seed,
        **{s: _summary(totals[s]) for s in scopes},
        "paired": {s: _paired(cases[s]) for s in scopes},
    }
