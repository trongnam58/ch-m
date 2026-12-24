"""Read-only reproduction of the dev counts in KIEM_DOC_LAP.md.

All decisions and alternative link annotations are simulated in memory.
No external model, study participant data, main evaluation or output files.
"""
import json
import sys
from collections import Counter
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[4]))

from openlaw import questions
from v10 import __main__ as cli
from v10 import cases, chain, desk, proofs, study, trial, usertest
from v90.base import rights
from v90.core.graph import ACT
from v90.core.sql import sql


def documents(world):
    state = cli._draft()
    clauses = state["clauses"]
    proposed = cli._proposed(state, clauses)
    auditor = rights.Access("", rights.AUDITOR, rights.HANDLE, None)
    base = desk.desk(world, world.base.policy, cases.release(), questions.load(), [], {})
    logs = list(world.base.clean.values())

    def steps(d, rows, answers, code="R07"):
        return tuple(s.kind for s in desk.work(d, rows, auditor, [code], answers, ()))

    selected = [s for s in logs if steps(base, s, {}) == ("ASK_POLICY",)]
    assert selected, "No R07 policy questions on this version"
    print("Dev / Q1", len(logs), len(selected))
    rule = "Art5(1).N1.Q1"
    reading = next(n for n, x in study.candidates(clauses, proposed).items()
                   if x.get("of") == rule and x["choice"] == "O_Sent (online only)")
    for level in ("direct", "uncertain", "partial"):
        facts = {"Art5(1).N1.E1": {
            "links": [
                {"activity": "O_Sent (mail and online)", "support": "direct"},
                {"activity": "O_Sent (online only)", "support": level},
            ],
            "claims": ["đã gửi", "có đủ nội dung"],
            "unseen": [],
        }}
        if problems := proofs.faults(facts):
            print(level, "rejected at input", problems)
            continue
        changed = clauses | {"Art5(1)": clauses["Art5(1)"] | {"claims": facts}}
        signed = {rule, reading}
        refused = set(study.candidates(changed, proposed)) - signed
        checks = study.checks(changed, proposed, signed, refused)
        assert any(x.name == "R07" for x in checks)
        d = base._replace(checks=checks)
        print("Online", level, Counter(steps(d, s, {"Q1": "có"}) for s in selected))

    checks = chain._checks(clauses, proposed, chain.REFUSED)
    score = next(c for c in checks if c.rule.field == "CreditScore" and "O_Accepted" in c.rule.trigger)
    d = base._replace(checks=checks)
    print("CreditScore", Counter(steps(d, s, {}, score.name) for s in logs))


def rehearsal(world, gates):
    original = usertest._task
    stats = Counter()

    def inspect(j, code, rows, access, clean, truth):
        t = original(j, code, rows, access, clean, truth)
        if t["rows"] and t["answer"] == usertest.UNSURE and t["useful"]:
            stats["open"] += 1
            stats["already correct in full damaged log"] += sql(rows, True)[code] == truth
            same = [a for a in t["useful"] if a not in t["withheld"]
                    and [r for r in rows if r[ACT] == a] == [r for r in clean if r[ACT] == a]]
            stats["all marked useful"] += len(t["useful"])
            stats["unchanged and visible"] += len(same)
            stats["tasks affected"] += bool(same)
        return t

    setting = trial.Setting(world, gates, questions.load(), json.loads(trial.HABIT.read_text(encoding="utf8")))
    with patch.object(usertest, "_task", side_effect=inspect):
        tasks = usertest.make(setting, 12, "v10 usertest")
    print("Rehearsal", len(tasks), stats)


if __name__ == "__main__":
    before = cli._audit()
    print("v10", before["v10"])
    world, gates = cli._dev()
    documents(world)
    rehearsal(world, gates)
    assert cli._audit() == before, "Source changed during review"
