"""Paired replay on the pinned dev cohort. No real register writes or test-cohort selector."""

from research.bpic85_review import replay, study
from v5.graph import key
from v83 import release
from v85 import controls

from . import acquisition


def measure(logs, data):
    refs = controls.references(
        release._paths("dev")[1], data["stress"]["audit"]["ledger"]
    )
    if set(refs) != set(map(key, logs)):
        raise ValueError("Changed dev cohort")
    trials = list(replay.simulate(logs, refs))
    control = study.evaluate(trials)
    current, models = acquisition.evaluate(trials)
    for family, scopes in control.items():
        for scope, table in scopes.items():
            observed = current[family][scope]
            if (
                any(observed[k] != v for k, v in table["population"].items())
                or observed["queries"] > table["oracle"]["queries"]
                or observed["recovered"] > table["oracle"]["recovered"]
                or observed["recovered"] > observed["labels_back"]
            ):
                raise ValueError("Invalid paired replay")
            table["v86"] = {
                k: v for k, v in observed.items() if k not in table["population"]
            }
    return {"case_views": len(trials), "results": control, "models": models}
