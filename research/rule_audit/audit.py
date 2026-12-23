"""Does each of the 22 handwritten rules check what the clause it cites says?

python -m research.rule_audit.audit

One reading by the project, not by a lawyer. The quotes are checked against the law text by code;
the judgement in `group` and `gap` is not. No label, rule or result of v9.0 is changed.
"""

import json
from collections import Counter
from collections.abc import Mapping
from pathlib import Path

from v90.base import facts
from v90.base.report import table as markdown
from v90.core.graph import catalog, clause_index
from v90.logic.assumptions import BINARY, NO

HOME = Path(__file__).parent
GROUPS = {
    "partial": "Luật có nghĩa vụ này, quy tắc chỉ kiểm được một dấu vết",
    "silent": "Luật không nói, đây là nề nếp của quy trình",
    "different": "Khoản được trích nói việc khác",
}


def load() -> dict[str, dict]:
    return json.loads((HOME / "audit.json").read_text(encoding="utf-8"))


def faults(rows: Mapping[str, Mapping]) -> list[str]:
    law, rules = clause_index(), catalog()
    out = [f"{k}: unknown group" for k, r in rows.items() if r["group"] not in GROUPS]
    return out + [
        f"{k}: not in {rules[k].clause}"
        for k, r in rows.items()
        if r["quote"] not in law[rules[k].clause]["text"]
    ]


def violations(rows: Mapping[str, Mapping], gold: Mapping[str, Mapping]) -> dict[str, tuple[int, int]]:
    """group -> (violations, pairs where the rule applies)"""
    broken, applies = Counter(), Counter()
    for verdicts in gold.values():
        for code, v in verdicts.items():
            if code in rows and v in BINARY:
                applies[rows[code]["group"]] += 1
                broken[rows[code]["group"]] += v == NO
    return {g: (broken[g], applies[g]) for g in GROUPS}


def groups(rows: Mapping[str, Mapping]) -> str:
    found = {g: [k for k, r in rows.items() if r["group"] == g] for g in GROUPS}
    return markdown(
        ("Nhóm", "Số quy tắc", "Quy tắc"), [(GROUPS[g], len(c), ", ".join(c)) for g, c in found.items()]
    )


def table(rows: Mapping[str, Mapping]) -> str:
    rules, short = catalog(), {"partial": "một phần", "silent": "luật không nói", "different": "việc khác"}
    return markdown(
        ("Quy tắc", "Khoản", "Kết quả", "Quy tắc kiểm gì", "Khác luật ở đâu", "Câu luật"),
        [
            (k, rules[k].clause, short[r["group"]], r["rule"], r["gap"], f"“{r['quote']}”")
            for k, r in rows.items()
        ],
    )


def main() -> int:
    rows = load()
    if found := faults(rows):
        raise SystemExit("\n".join(found))
    print(groups(rows), "\n")
    for g, (broken, applies) in violations(rows, facts.dev().gold).items():
        print(f"{GROUPS[g]}: {broken} vi phạm trên {applies} cặp có áp dụng (125 hồ sơ dev)")
    print("\n" + table(rows))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
