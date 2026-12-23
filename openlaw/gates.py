"""The v9.0 release models of the dev folds, so that no dev case is judged by a model that saw it.

v9.0 learns them during `python -m v90 dev` but keeps only the final model. This repeats that
training and refuses the result unless its final model is the published one.
"""

import json
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

from v90 import evaluate, facts, gate, output
from v90.base.gate import BUDGET

# The tables of `v90.evaluate.tables`, in its order. The optimizer stops before full convergence,
# so another order of the same rows gives slightly other models, and those change a few conclusions.
JOBS = [("noise", i, 3) for i in range(3)] + [("clean", i, 2) for i in range(2)]
JOBS += [(s, i, 3) for s in ("plant", "lost") for i in range(3)]
JOBS += [(s, 0, 1) for s in facts.TRAINING]
NEAR = 1e-6


def _table(job: tuple) -> facts.Table:
    return facts.table(*job)


def same(a: gate.Gate, b: gate.Gate) -> bool:
    cuts, published = a.all_cuts[BUDGET], b.all_cuts[BUDGET]
    return (
        a.columns == b.columns
        and a.broken == b.broken
        and np.abs(a.weights - b.weights).max() <= NEAR
        and all(abs(cuts[k] - v) <= NEAR for k, v in published.items())
    )


def learn(world: facts.World, published: gate.Gate, workers: int) -> list[gate.Gate]:
    with ProcessPoolExecutor(max_workers=workers) as pool:
        parts = list(pool.map(_table, [(world, *job) for job in JOBS]))
        columns, crossed, final = evaluate.train(facts.merge(parts), pool)
    if not same(gate.Gate(columns, *final), published):
        raise ValueError("Học lại không ra mô hình v9.0 đã công bố.")
    return [gate.Gate(columns, *m) for m in crossed]


def folds(world: facts.World, published: gate.Gate, path: Path, workers: int) -> list[gate.Gate]:
    """From `path` when it was written by this v9.0 code, else learned and saved there."""
    code = output.code_digest()
    if path.exists() and (kept := output.read_json(path))["code"] == code:
        return [gate.load(json.dumps(g)) for g in kept["gates"]]
    gates = learn(world, published, workers)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"code": code, "gates": [g.dump() for g in gates]}), encoding="utf-8")
    return gates
