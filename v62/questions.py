"""Frozen, closed-world policy-graph QA. The retrievers never see the answer key."""
from collections import Counter, defaultdict
from dataclasses import dataclass
from functools import lru_cache
from math import log
from pathlib import Path
import re

from v5.graph import catalog, key, sources

FILE = Path(__file__).with_name("questions.txt")
TERMS = dict(zip((
    "consumer","creditor","credit agreement","overdraft facility","overrunning",
    "credit intermediary","total cost of the credit to the consumer",
    "total amount payable by the consumer","annual percentage rate of charge",
    "borrowing rate","fixed borrowing rate","total amount of credit","durable medium",
    "linked credit agreement"), (
    "consumer","creditor","agreement","overdraft","overrun","broker","cost",
    "payable","apr","rate","fixed","total","medium","linked"), strict=True))
BUDGET = 4


def node(name):
    if name.startswith("Concept:"):
        return TERMS[name.removeprefix("Concept:")]
    return name.removeprefix("Art").replace("(",".").replace(")","")


@lru_cache(maxsize=1)
def documents():
    policy = sources()[1]["policy"]
    rows = {node(t["id"]):defaultdict(list) for t in policy["nodes"]
            if not t["id"].startswith("Concept:")}
    for edge in policy["edges"]:
        a,b = node(edge["source"]),node(edge["target"])
        if edge["type"]=="HAS_PARAGRAPH":
            rows[a]["P"].append(b)
            rows[b]["U"].append(a)
        elif edge["type"] in ("MENTIONS","REFERS_TO"):
            rows[a]["M" if edge["type"]=="MENTIONS" else "R"].append(b)
    return {a:{k:sorted(set(v)) for k,v in d.items()} for a,d in rows.items()}


@dataclass(frozen=True)
class Query:
    rules: tuple
    paths: tuple
    choices: tuple

    @property
    def roots(self):
        return tuple(node(catalog()[r].clause) for r in self.rules)

    def text(self):
        terms = dict(U="đi lên điều cha",M="lấy khái niệm được nhắc đến",
                     R="đi theo tham chiếu",RA="chỉ theo tham chiếu đến điều nguyên",
                     RP="chỉ theo tham chiếu đến khoản")
        clauses = []
        for r,path in zip(self.rules,self.paths,strict=True):
            ops = [terms.get(k,"chọn khoản "+k[1:]) for k in path]
            clauses.append(f"Từ điều khoản chính của {r}, "+", rồi ".join(ops))
        return ". ".join(clauses)+". "+(
            "Lựa chọn nào cùng xuất hiện ở hai tập đích?" if len(clauses)>1
            else "Lựa chọn nào thuộc tập đích?")


@dataclass(frozen=True)
class Item:
    qid: str
    family: str
    query: Query
    answer: str
    support: frozenset


def bank():
    items = []
    for line in FILE.read_text(encoding="utf8").splitlines():
        if not line or line.startswith("#"):
            continue
        family,rules,paths,answer,a,b,c,support = line.split()
        q = Query(tuple(rules.split("+")),tuple(tuple(p.split(".")) for p in paths.split("&")),
                  (a,b,c))
        items.append(Item(f"Q{len(items)+1:02d}",family,q,answer,frozenset(support.split(","))))
    return items


def audit_bank(items):
    """Independent relational replay against original typed edges, not the search index."""
    edges = sources()[1]["policy"]["edges"]
    for item in items:
        q = item.query
        sets,needed = [],set()
        for rule,path in zip(q.rules,q.paths,strict=True):
            current = {catalog()[rule].clause}
            for op in path:
                needed.update(node(s) for s in current)
                new = set()
                for edge in edges:
                    a,b,t = edge["source"],edge["target"],edge["type"]
                    if op=="U" and b in current and t=="HAS_PARAGRAPH":
                        new.add(a)
                    if a not in current:
                        continue
                    if op.startswith("P") and t=="HAS_PARAGRAPH" and b.endswith("("+op[1:]+")"):
                        new.add(b)
                    if op=="M" and t=="MENTIONS":
                        new.add(b)
                    if t=="REFERS_TO" and (op=="R" or
                            (op=="RP" and "(" in b) or (op=="RA" and re.fullmatch("Art[0-9]+",b))):
                        new.add(b)
                current = new
            sets.append({node(s) for s in current})
        hit = set.intersection(*sets).intersection(q.choices)
        if (hit!=({item.answer} if item.answer!="NONE" else set()) or needed!=item.support
                or len(needed)>BUDGET or len(set(q.choices))!=3):
            raise ValueError((item.qid,hit,needed))
    if len(items)!=48 or len({i.query for i in items})!=len(items):
        raise ValueError("Invalid question count")


def step(d,op):
    if op=="RA":
        return [v for v in d.get("R",[]) if v.isdigit()]
    if op=="RP":
        return [v for v in d.get("R",[]) if "." in v]
    if op.startswith("P"):
        return [v for v in d.get("P",[]) if v.endswith("."+op[1:])]
    return d.get(op,[])


def ranked(query):
    """Strong flat lookup. BM25 scores document fields, IDs and public choices."""
    docs = documents()
    terms = list(query.roots)+list(query.choices)
    for path in query.paths:
        for op in path:
            terms += [op[0]]
    def tokens(a):
        return [a]*2+[v for k,vs in docs[a].items() for v in (k,*vs)]
    corpus = {a:tokens(a) for a in docs}
    df = Counter(w for t in corpus.values() for w in set(t))
    n = len(corpus)
    avg = sum(map(len,corpus.values()))/n
    def score(a):
        words = corpus[a]
        return sum(log(1+(n-df[t]+.5)/(df[t]+.5))*(words.count(t)*2.2)/
                   (words.count(t)+1.2*(.25+.75*len(words)/avg)) for t in terms)
    return sorted(docs,key=lambda a:(-score(a),a))


def retrieve(query, arm, budget=BUDGET):
    if arm not in ("lookup","expand","graph"):
        raise ValueError("Unknown arm")
    docs = documents()
    ids = list(dict.fromkeys(query.roots))
    ranking = ranked(query)
    if arm=="graph":
        # Walk question prefixes only. The last hop and intersection are for the reader.
        for root,path in zip(query.roots,query.paths,strict=True):
            frontier = {root}
            for op in path[:-1]:
                frontier = {b for a in frontier for b in step(docs[a],op) if b in docs}
                ids.extend(sorted(frontier))
    elif arm=="expand":
        # Single untyped key expansion, also using the ranked list to break ties.
        neighbors = {b for a in ids for vs in docs[a].values() for b in vs}
        ids.extend(a for a in ranking if a in neighbors)
    selected = list(dict.fromkeys(ids+ranking))[:budget]
    return sorted(selected,key=lambda a:key("v62-shuffle",query.rules,query.paths,a))


def row(a):
    return a+" "+" ".join(k+"="+",".join(v) for k,v in sorted(documents()[a].items()))


def prompt_row(query,arm):
    ids = retrieve(query,arm)
    paths = ["->".join((rule+"="+root,*path)) for rule,root,path in
             zip(query.rules,query.roots,query.paths,strict=True)]
    return {"walk":" & ".join(paths),"options":list(query.choices),
            "rows":{str(i):row(a) for i,a in enumerate(ids,1)}}
