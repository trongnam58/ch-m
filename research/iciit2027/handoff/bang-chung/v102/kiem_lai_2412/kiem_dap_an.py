"""Offline paired audit on 125 dev cases. No writes to the working policy, forms or responses."""

import json
from collections import Counter
from pathlib import Path
from unittest.mock import patch

from openlaw import layer, questions
from research.compare_github import upstream, v102
from v10 import __main__ as cli
from v10 import actions, cases, choose, desk, store, trial, usertest
from v90.base import rights
from v90.core.sql import sql
from v90.logic.assumptions import NO, UNK


def comparison(world, book, answers):
    base, gate, check = world.base, cases.release(), upstream.checker()
    changed = tuple(q for q in book if answers[q] != book[q].now)
    assert changed == ("Q2",) and book["Q2"].rules == ("R12",)
    totals, delta, sensitivity = {}, Counter(), Counter()
    for case, rows in base.clean.items():
        group = v102.fold(case)
        # _job indexes the second fold with 0. Keep that protocol separate
        # from the fold(case) used by trial._Judge when it has five gates.
        d = desk.Desk(base.policy, base.models[case][0], world.known[case][0], gate, book, [], {})
        access = rights.Access("", rights.AUDITOR, rights.AUDIT, None)
        view = desk._look(d, rows, access)
        old = v102._said(view, book)
        paired = d._replace(model=base.models[case][group], known=world.known[case][group])
        alternate = v102._said(desk._look(paired, rows, access), book)[v102.SETTLED]
        theirs = check(rows)
        aligned = {**theirs, "R12": check(v102.aligned(rows))["R12"]}
        new = old[v102.SETTLED].copy()
        if (
            view.notes.get("R12")
            and view.notes["R12"].status == layer.DEPENDS
            and old[v102.NINE]["R12"] != UNK
        ):
            new["R12"] = actions._under(view, "R12", book, answers)
        other = sql(list(questions.read_as(book, rows, changed)), True)
        for c, y in base.gold[case].items():
            if y not in v102.BINARY:
                continue
            actual = other[c] if c == "R12" else y
            if old[v102.SETTLED][c] != alternate[c]:
                sensitivity[(group, c, old[v102.SETTLED][c], alternate[c])] += 1
            if actual != y:
                delta[c, y, actual] += 1
            for name, pred, gold in (
                ("legacy_unanswered", old[v102.OURS], y),
                ("legacy_settled", old[v102.SETTLED], y),
                ("legacy_same_fold_sensitivity", alternate, y),
                ("legacy_aligned_upstream", aligned, y),
                ("adopted_settled", new, actual),
                ("adopted_upstream", theirs, actual),
            ):
                result = pred[c]
                t = totals.setdefault(name, Counter())
                t.update(
                    n=1,
                    answered=int(result in v102.BINARY),
                    errors=int(result in v102.BINARY and result != gold),
                    violations=int(gold == NO),
                    flagged=int(result == NO),
                    hits=int(result == gold == NO),
                )
    for t in totals.values():
        t["f1"] = 2 * t["hits"] / (t["flagged"] + t["violations"])
        t["recall"] = t["hits"] / t["violations"]
    print("Label changes:", dict(delta))
    print("Sensitivity, by fold and rule:", dict(sensitivity))
    print(json.dumps(totals, indent=2))
    assert sum(delta.values()) == 85 and totals["adopted_settled"]["n"] == 1708


def hints(world, gates, book, answers):
    setting = trial.Setting(world, gates, book, json.loads(trial.HABIT.read_text(encoding="utf8")))
    original = choose.duties

    def with_answers(*args, **kwargs):
        return original(*args, known=choose.Known(answers=answers), **kwargs)

    for seed in ("dien tap", "v10 usertest"):
        default = usertest.make(setting, 12, seed)
        with patch.object(choose, "duties", side_effect=with_answers):
            alternative = usertest.make(setting, 12, seed)
        changes = []
        for a, b in zip(default, alternative, strict=True):
            assert {k: v for k, v in a.items() if k != "hint"} == {k: v for k, v in b.items() if k != "hint"}
            if a["hint"] != b["hint"]:
                changes.append((a["task"], a["rule"], a["hint"][:90], b["hint"][:90]))
        print(seed, len(default), Counter(t["rule"] for t in default), "different hints", changes)
        if seed == "dien tap":
            file = Path(__file__).resolve().parents[1] / "nguoi_duyet/dien_tap/try/key.json"
            saved = json.loads(file.read_text(encoding="utf8"))["tasks"]
            print("Matches archived rehearsal:", saved == default)


if __name__ == "__main__":
    before = cli.code_digest()
    world, gates = cli._dev()
    assert len(world.base.clean) == 125
    book = questions.load()
    answers = store.Answers(cli.ANSWERS, book, cli._text_id()).current()
    print("v10", before, "policy", answers, flush=True)
    hints(world, gates, book, answers)
    comparison(world, book, answers)
    assert before == cli.code_digest()
