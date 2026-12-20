"""Offline annotation checks. Never import labels into prompts or retrieval."""
from dataclasses import dataclass
from v5.graph import sources
from v62.questions import node, bank
from .engine import HERE, Plan, Evidence, roots, questions, UNKNOWN, EMPTY


@dataclass(frozen=True)
class Gold:
    plan: Plan
    evidence: Evidence


def canonical(text):
    return ",".join(sorted(text.split(",")))


def labels(filename="gold.txt"):
    records = {}
    for line in (HERE/filename).read_text(encoding="utf8").splitlines():
        qid,l,r,j,f,a,ids = line.split()
        records[qid] = Gold(Plan(l,r,j,f),
                            Evidence(canonical(a),tuple(sorted(ids.split(","))) if ids!="-" else ()))
    return records


def case_labels():
    result = {}
    for line in (HERE/"case_gold.txt").read_text(encoding="utf8").splitlines():
        qid,code,intent = line.split()
        result[qid] = (code,intent)
    return result


def replay(text,plan):
    if plan.form=="unknown":
        return Evidence()
    data = sources()[1]["policy"]["edges"]
    sets,seen = [],set()
    for seed,ops in zip(roots(text),plan.paths(),strict=True):
        values = {seed}
        for op in ops:
            seen |= values
            relation = {"R":"REFERS_TO","M":"MENTIONS"}[op]
            values = {node(e["target"]) for e in data if node(e["source"]) in values
                      and e["type"]==relation}
        sets.append(values)
    if plan.join=="reverse":
        sets.reverse()
    result = sets[0]
    if plan.join!="take":
        if plan.join=="both":
            result = {a for a in result if a in sets[1]}
        else:
            result = {a for a in result if a not in sets[1]}
    value = str(len(result)) if plan.form=="count" else (",".join(sorted(result)) or EMPTY)
    return Evidence(value,tuple(sorted(seen)))


def audit():
    texts = questions()
    gold = labels()
    if len(gold)!=48 or set(texts)!=set(gold) or set(case_labels())!=set(questions("case_vi.txt")):
        raise ValueError("Wrong bank")
    old = {item.query.roots for item in bank()}
    for qid,item in gold.items():
        refs = roots(texts[qid])
        if not refs or replay(texts[qid],item.plan)!=item.evidence:
            raise ValueError((qid,refs,item,replay(texts[qid],item.plan)))
        if item.evidence.answer!=UNKNOWN and (refs in old or len(item.evidence.sources)>4):
            raise ValueError(("Old root combination or over budget",qid))
    other = questions("blind.txt")
    second = labels("blind_gold.txt")
    seen = {roots(t) for t in texts.values()}
    if len(other)!=24 or set(other)!=set(second) or set(other.values())&set(texts.values()):
        raise ValueError("Wrong confirmation sample")
    for qid,item in second.items():
        start = roots(other[qid])
        if not start or start in old or start in seen or replay(other[qid],item.plan)!=item.evidence:
            raise ValueError(("Reused combination or bad annotation",qid))
    return True
