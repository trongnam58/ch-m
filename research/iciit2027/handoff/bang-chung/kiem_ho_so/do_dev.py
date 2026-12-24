"""Read-only, simulated request on the public dev cohort. No LLM, no writes to user review files."""

import math
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[5]))

from openlaw import questions
from v10 import __main__ as cli
from v10 import actions, cases, chain, desk
from v90 import facts
from v90.base import rights
from v90.core.graph import ACT, CREATE, TIME


def main():
    before = cli._audit()
    print(before)
    world, gate = facts.dev(), cases.release()
    state = cli._draft()
    clauses = state["clauses"]
    base = world.base
    print("dev", len(base.clean), sum(len(rows) for rows in base.clean.values()))
    made = [r for rows in base.clean.values() for r in rows if r[ACT] == CREATE]
    print(
        "creation",
        len(made),
        "nonfinite amount/score",
        sum(
            any(
                not math.isfinite(float(r.get(f) or 0))
                for f in ("CreditScore", "OfferedAmount")
            )
            for r in made
        ),
    )
    print(
        "simultaneous acceptances",
        sum(
            len({r[TIME] for r in rows if r[ACT] == "O_Accepted"})
            < sum(r[ACT] == "O_Accepted" for r in rows)
            for rows in base.clean.values()
        ),
    )
    print(
        "simulated policy, auditor can see all, no recorded policy answers or documents"
    )
    active, exceptions = cli._confirmed()
    simulated = chain._checks(clauses, cli._proposed(state, clauses), chain.REFUSED)
    for label, checks, limits in [
        ("as configured", active, exceptions),
        ("hypothetical draft activation, no exceptions", simulated, {}),
    ]:
        d = desk.desk(world, base.policy, gate, questions.load(), checks, limits)
        print(label, len(checks), len(limits), len(desk.names(d)))
        stats, groups, byrule = Counter(), Counter(), Counter()
        unique = set()
        for rows in base.clean.values():
            access = rights.Access("simulated", rights.AUDITOR, rights.AUDIT, None)
            codes = desk.names(d)
            view = desk._look(d, rows, access)
            found = desk._work(d, view, codes, {}, (), {})
            notes = desk._notes(d, view, codes, found, {}, {})
            stats["steps"] += len(found)
            stats["case_specific_steps"] += sum(
                s.kind != actions.ASK_POLICY for s in found
            )
            stats["notes"] += len(notes)
            stats["with_step"] += bool(found)
            stats["with_note"] += bool(notes)
            stats["no_follow_up"] += not (found or notes)
            stats["no_step_other_than_policy"] += not any(
                s.kind != actions.ASK_POLICY for s in found
            )
            unique.update(s.what for s in found if s.kind == actions.ASK_POLICY)
            groups.update({s.kind for s in found})
            byrule.update({x for s in found for x in s.rules})
        print(dict(stats), dict(sorted(groups.items())), dict(sorted(byrule.items())))
        print("different policy prompts", len(unique), sorted(unique))
    if before != cli._audit():
        raise RuntimeError("code changed during audit")


if __name__ == "__main__":
    main()
