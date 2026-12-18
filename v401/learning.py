"""Paired initializations with fixed corruptions, calibration and application splits."""

from collections import defaultdict
from dataclasses import replace

import numpy as np

from src.loan_v3.common import key
from v38 import faults
from v38 import model as m
from v39 import learning as prior
from v40.learning import (
    HIDDEN,
    METHODS,
    MIN_GROUPS,
    PENALTY,
    RATE,
    RISK_TARGET,
    SCOPES,
    STEPS,
    TEMPERATURES,
    THRESHOLDS,
    Model,
    Retrieval,
    _batch,
    _examples,
    _graph,
    _objective,
    _paired,
    _predict,
    _prob,
    _scores,
    _summary,
    group_key,
)

from . import PLAN


def _train_mlp(examples, seed):
    sizes = np.array([len(x) for x, _ in examples])
    starts = sizes.cumsum() - sizes
    targets = starts + np.array([target for _, target in examples])
    x = np.concatenate([np.asarray(v, dtype=float) for v, _ in examples])
    linear_x = prior._linear_matrix(x)
    rng = np.random.default_rng(seed)
    params = [
        np.zeros(linear_x.shape[1]),
        rng.normal(0, 1 / np.sqrt(x.shape[1]), (x.shape[1], prior.HIDDEN)),
        np.zeros(prior.HIDDEN),
        rng.normal(0, 1 / np.sqrt(prior.HIDDEN), prior.HIDDEN),
    ]
    momentum = [np.zeros_like(v) for v in params]
    variance = [np.zeros_like(v) for v in params]

    def residual(logits):
        exp = np.exp(logits - np.repeat(np.maximum.reduceat(logits, starts), sizes))
        p = exp / np.repeat(np.add.reduceat(exp, starts), sizes)
        p[targets] -= 1
        return p / len(examples)

    # Full-batch Adam with deterministic reductions. No early stopping on test cases.
    for step in range(1, prior.STEPS + 1):
        linear, hidden, bias, output = params
        dl = residual(np.einsum("ni,i->n", linear_x, linear))
        logits, h = prior._forward(x, hidden, bias, output)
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
            grad += prior.PENALTY * param
            u[:] = 0.9 * u + 0.1 * grad
            v[:] = 0.999 * v + 0.001 * grad * grad
            param -= (
                prior.RATE
                * (u / (1 - 0.9**step))
                / (np.sqrt(v / (1 - 0.999**step)) + 1e-8)
            )
    for a in params:
        if not np.isfinite(a).all():
            raise ArithmeticError("Non-finite link ranking parameter")
        a.setflags(write=False)
    return params


def fit(dev_logs, seed):
    """Train only on attributed source edges in the supplied training cases."""
    examples = []
    for rows in dev_logs.values():
        for q in rows:
            if q.act not in prior.STAGES or not q.offer:
                continue
            docs, x, _ = prior._features(rows, replace(q, offer=None))
            if len(docs) > 1 and q.offer in docs:
                examples.append((x, docs.index(q.offer)))
    if not examples:
        return prior.Model(len(dev_logs), 0)
    return prior.Model(
        len(dev_logs), len(examples), *_train_mlp(sorted(examples), seed)
    )


def _initialize(seed):
    rng = np.random.default_rng(seed)
    return [
        rng.normal(0, 1 / np.sqrt(n), shape)
        for n, shape in (
            (9, (9, HIDDEN)),
            (HIDDEN + 8, (HIDDEN + 8, HIDDEN)),
            (3 * HIDDEN + 5, (3 * HIDDEN + 5, HIDDEN)),
            (HIDDEN, (HIDDEN,)),
        )
    ]


def _train(b, penalty, seed):
    # Both GNNs start with exactly the same weights and see the same examples.
    params = _initialize(seed)
    momentum = [np.zeros_like(p) for p in params]
    variance = [np.zeros_like(p) for p in params]
    for t in range(1, STEPS + 1):
        _, grads = _objective(b, params, penalty)
        for w, g, u, v in zip(params, grads, momentum, variance, strict=True):
            u[:] = 0.9 * u + 0.1 * g
            v[:] = 0.999 * v + 0.001 * g * g
            w -= RATE * (u / (1 - 0.9**t)) / (np.sqrt(v / (1 - 0.999**t)) + 1e-8)
    for p in params:
        if not np.isfinite(p).all():
            raise ArithmeticError("Non-finite GNN weight")
        p.setflags(write=False)
    return params


def _calibrate(records):
    """Empirical grouped selection only, no confidence guarantee after tuning."""

    def average(groups):
        return float(np.mean([np.mean(items) for items in groups.values()]))

    def nll(t):
        groups = defaultdict(list)
        for group, logits, y in records:
            groups[group].append(-np.log(max(1e-15, _prob(logits, t)[y])))
        return average(groups)

    temp = min(TEMPERATURES, key=lambda t: (nll(t), abs(t - 1.0))) if records else 1.0
    summary = {
        "temperature": temp,
        "threshold": None,
        "selected_queries": 0,
        "risk": None,
    }
    ranked = [(g, _prob(s, temp).max(), int(s.argmax() != y)) for g, s, y in records]
    for threshold in THRESHOLDS:
        if threshold < PLAN["min_confidence"]:
            continue
        selected = defaultdict(list)
        for g, confidence, error in ranked:
            if confidence >= threshold:
                selected[g].append(error)
        if len(selected) >= MIN_GROUPS and average(selected) <= RISK_TARGET:
            summary.update(
                threshold=threshold,
                selected_groups=len(selected),
                selected_queries=sum(map(len, selected.values())),
                risk=average(selected),
            )
            break
    return summary


def _fit(train, cal, seed):
    baseline = fit(train, seed)
    examples = [(g, y) for _, g, y in _examples(train)]
    if len(examples) != baseline.training_queries:
        raise ValueError("Inconsistent training query inventory")
    nets = {}
    if examples:
        b = _batch(examples)
        nets = {"gnn": _train(b, 0.0, seed), "gnn_symbolic": _train(b, PENALTY, seed)}
    records = defaultdict(list)
    for group, g, y in _examples(cal, True):
        for k, s in _scores(g, baseline, nets).items():
            if nets or k in METHODS[:2]:
                records[k].append((group, s, y))
    calibration = {k: _calibrate(records[k]) for k in METHODS}
    audit = {
        "training_queries": len(examples),
        "training_applications": len(train),
        "calibration_applications": len(cal),
        "train_digest": key(sorted(train)),
        "calibration_digest": key(sorted(cal)),
        "fallback": not nets,
        "calibration": calibration,
        "queries_with_prior_terminal": sum(any(g.terminal) for g, _ in examples),
        "true_target_with_prior_terminal": sum(g.terminal[y] for g, y in examples),
    }
    return Model(baseline, nets, calibration, audit)


def _splits(dev_logs, eval_logs, same_split, seed):
    if not eval_logs:
        raise ValueError("Missing evaluation cases")
    shapes = {cid: group_key(rows) for cid, rows in dev_logs.items()}
    targets = {cid: group_key(rows) for cid, rows in eval_logs.items()}
    if same_split:
        if shapes != targets:
            raise ValueError("OOF requires matching development and evaluation cases")
    elif set(shapes) & set(targets) or set(shapes.values()) & set(targets.values()):
        raise ValueError("Development/evaluation overlap including aliases")
    # Same outer folds as v3.9. The next fold calibrates each OOF model.
    groups = {cid: int(s[:16], 16) % prior.FOLDS for cid, s in shapes.items()}
    for fold in sorted(set(groups.values())) if same_split else (None,):
        cal_fold = (fold + 1) % prior.FOLDS if same_split else 0
        train = {
            cid: rows
            for cid, rows in dev_logs.items()
            if groups[cid] not in (fold, cal_fold)
        }
        cal = {cid: rows for cid, rows in dev_logs.items() if groups[cid] == cal_fold}
        held = (
            {cid for cid, f in groups.items() if f == fold}
            if same_split
            else set(eval_logs)
        )
        yield fold, held, _fit(train, cal, seed)


def models_for(dev_logs, eval_logs, same_split, seed=PLAN["training_seeds"][0]):
    return {
        cid: model
        for _, ids, model in _splits(dev_logs, eval_logs, same_split, seed)
        for cid in ids
    }


def rank(events, model):
    """At most two unverified suggestions. Empty means manual lookup."""
    out = {}
    for q in events:
        if q.offer or q.act not in prior.STAGES:
            continue
        if q.pos in out:
            raise ValueError("Duplicate query row")
        g = _graph(events, q)
        scores = _scores(g, model.baseline, model.networks)[PLAN["rank"]]
        order, accepted, _, _ = _predict(scores, model.calibration[PLAN["rank"]])
        out[q.pos] = [g.docs[i] for i in order[: prior.BUDGET]] if accepted else []
    return out


def trial(dev_logs, eval_logs, same_split, weight_seed):
    flips = 0
    models = {}
    audit = []
    for fold, ids, model in _splits(dev_logs, eval_logs, same_split, weight_seed):
        models.update(dict.fromkeys(ids, model))
        audit.append(
            dict(
                model.audit,
                fold=fold,
                evaluation_applications=len(ids),
                evaluation_digest=key(sorted(ids)),
            )
        )
    buckets = {scope: {k: [] for k in METHODS} for scope in SCOPES}
    for label, selected, _, _ in faults.scenarios(eval_logs):
        if not label.startswith("E03/MCAR/20/"):
            continue
        seed = label.split("/")[-1]
        for cid, positions in selected.items():
            model = models[cid]
            source = eval_logs[cid]
            view = faults.apply(source, "E03", positions)
            answers = {e.pos: e.offer for e in source if e.pos in positions}
            if len(answers) != len(positions):
                raise ValueError("Invalid query positions")
            for q in sorted(view, key=m.chronological):
                if q.pos not in positions:
                    continue
                g = _graph(view, q)
                scores = _scores(g, model.baseline, model.networks)
                flips += int(
                    len(g.docs) > 1
                    and scores["gnn"].argmax() != scores["gnn_symbolic"].argmax()
                )
                for name, s in scores.items():
                    order, accepted, raw, confidence = _predict(
                        s, model.calibration[name]
                    )
                    docs = [g.docs[i] for i in order[: prior.BUDGET]]
                    truth = answers[q.pos]
                    hit = truth in docs
                    row = Retrieval(
                        cid,
                        seed,
                        len(g.docs),
                        bool(docs) and docs[0] == truth,
                        hit,
                        docs.index(truth) + 1 if hit else len(docs),
                        accepted,
                        raw,
                        confidence,
                        truth not in g.docs,
                    )
                    buckets["all"][name].append(row)
                    if row.count == 1:
                        buckets["single"][name].append(row)
                    if row.count > 1:
                        buckets["multi"][name].append(row)
                    if row.count > prior.BUDGET:
                        buckets["beyond_budget"][name].append(row)

    def stats(seed=None):
        return {
            scope: {
                k: _summary([v for v in values if seed is None or v.seed == seed])
                for k, values in methods.items()
            }
            for scope, methods in buckets.items()
        }

    return {
        "weight_seed": weight_seed,
        "models": audit,
        "penalty_top1_flips": flips,
        **stats(),
        "paired_multi": _paired(buckets["multi"]),
        "by_mask": {
            str(i): stats(str(i))
            for i in sorted({r.seed for r in buckets["all"]["mlp"]})
        },
    }


def evaluate(dev_logs, eval_logs, same_split):
    trials = [trial(dev_logs, eval_logs, same_split, i) for i in PLAN["training_seeds"]]

    def aggregate(k, field):
        values = [
            t["multi"][k][field] for t in trials if t["multi"][k][field] is not None
        ]
        return (
            {"mean": float(np.mean(values)), "min": min(values), "max": max(values)}
            if values
            else None
        )

    return {
        "selected_on_dev": PLAN["rank"],
        "deployment_seed": PLAN["training_seeds"][0],
        "min_confidence": PLAN["min_confidence"],
        "task": "E03/MCAR/20",
        "trials": trials,
        "multi": {
            k: {
                f: aggregate(k, f)
                for f in ("recall_at_1", "recall_at_2", "risk", "coverage", "opened")
            }
            for k in METHODS
        },
    }
