"""KG2: the records of a loan through a graph walk, through one table of the same relations, and as v10 does it.

    graph   start at a rule, walk rule -> activity type -> event -> offer over adjacency lists. The walk of
            v90/base/kg.py, which also checks the right before an event is held
    table   event(i, id, act, offer, t), reads(rule, act): the same facts and the same right in one SQL join
    v10     what the product runs: v10/rules.py on the records of the person's view. It uses no graph for
            this. Knowledge is asked only which role may see a type (actions.route)

For R07 each way then answers per acceptance: which creation and which sending of the same offer came
before it. The graph and the table are two programs over the same relations and not two sources of knowledge,
so equal answers are the expected result and are reported as equal. This is a study of its own: the product
does not take its verdicts from either. The walk and v10 are also compared on the offer, and on the records v10
rests an order on, which have to be on the walk's path.

Every way starts from the rows of one loan, so loading them is part of its time. The table way also loads the
rights again for every look, inside v90/base/kg.py, which the graph way does not. Its time is an upper bound and
no ground for calling the graph faster. The time of its last query alone is given beside it.
"""

import json
import sqlite3
import sys
import time
import tracemalloc
from collections import Counter
from pathlib import Path
from random import Random

sys.path.insert(0, str(Path(__file__).resolve().parents[6]))

from v10 import rules, trial
from v10.__main__ import code_digest
from v90 import facts, repair
from v90.base import facts as facts89
from v90.base import kg, rights
from v90.core.graph import ACT, CREATE, identifier

OUT = Path(__file__).with_name(sys.argv[1] if len(sys.argv) > 1 else "kg_ho_so.json")
RULE = rules.catalogue()["R07"]
SENT, ACCEPT = RULE.needed[0][0], RULE.trigger[0]


def by_graph(know, rows, access):
    """{position of an acceptance: (its offer, creations, sendings before it)} from the walk."""
    got = know.retrieve("R07", rows, access)
    of = {}  # offer -> events, the edge the walk found, read backwards
    for i, o in got.offers.items():
        of.setdefault(o, []).append(i)
    out = {}
    for i in got.events:
        if rows[i][ACT] != ACCEPT:
            continue
        o, t = got.offers.get(i), repair.when(rows[i])
        near = of.get(o, []) if o else []
        out[i] = o, _of(rows, near, CREATE), _before(rows, near, t)
    return got.events, out


def _of(rows, near, act):
    return tuple(sorted(i for i in near if rows[i][ACT] == act))


def _before(rows, near, t):
    times = {i: repair.when(rows[i]) for i in _of(rows, near, SENT)}
    return tuple(sorted(i for i, x in times.items() if t is not None and x is not None and x < t))


def by_table(rows, access, policy, clock):
    events = kg.sql_retrieve("R07", rows, policy, access)
    db = sqlite3.connect(":memory:")
    db.execute("CREATE TABLE event(i INTEGER, act TEXT, offer TEXT, t REAL)")
    facts_ = [
        (i, rows[i][ACT], identifier(rows[i].get("EventID" if rows[i][ACT] == CREATE else "OfferID")), repair.when(rows[i]))
        for i in events
    ]
    db.executemany("INSERT INTO event VALUES(?,?,?,?)", [(i, a, o, None if t is None else int(t)) for i, a, o, t in facts_])
    start = time.perf_counter()
    found = db.execute(
        """SELECT x.i, x.offer, y.i, y.act FROM event x LEFT JOIN event y ON y.offer = x.offer
        AND (y.act = ? OR (y.act = ? AND y.t < x.t)) WHERE x.act = ? ORDER BY x.i, y.i""",
        (CREATE, SENT, ACCEPT),
    ).fetchall()
    clock["riêng câu truy vấn cuối của bảng"] += time.perf_counter() - start
    db.close()
    out = {}
    for i, o, j, act in found:
        _, made, sent = out.get(i, (o, (), ()))
        out[i] = o, (*made, j) if act == CREATE else made, (*sent, j) if act == SENT else sent
    return events, out


def by_v10(rows, access):
    """The offers and records the verdict of the product rests on."""
    view = [{**r, "at": i} for i, r in enumerate(rows) if access.sees(r)]
    out = {}
    names = {identifier(r.get("EventID")): r["at"] for r in view}
    for i, ids in rules.supported(RULE, view):
        out[names.get(i.event)] = i.offer, i.verdict, tuple(sorted(names[x] for x in ids if x in names))
    return out


def timed(work):
    start = time.perf_counter()
    found = work()
    return found, time.perf_counter() - start


def views(world, damage):
    base = world.base
    for case, clean in sorted(base.clean.items()):
        rng = Random(f"v102/kg2/{damage}/{case}")
        rows = trial.DAMAGE[damage](clean, rng) if damage else clean
        if not rows:
            continue
        yield case, "whole", rows, rights.Access("", rights.AUDITOR, rights.AUDIT, None)
        if people := facts89.team(rows, base.policy):
            yield case, "limited", rows, rights.decide(base.policy, rng.choice(people), rights.HANDLE, rows)


def shown(rows, case, graph, table, v10):
    """One path, with positions in the loan in place of identifiers."""
    offers = {o: f"offer {n}" for n, o in enumerate(sorted({identifier(r.get("EventID")) for r in rows if r[ACT] == CREATE}), 1)}
    path = [
        {
            "chấp nhận ở vị trí": i, "offer": offers.get(o), "bản ghi tạo": list(made), "bản ghi gửi trước đó": list(sent),
            "bảng cho cùng kết quả": table.get(i) == (o, made, sent), "v10 kết luận": v10.get(i, (None, None, ()))[1],
            "v10 dựa trên vị trí": list(v10.get(i, (None, None, ()))[2]),
        }
        for i, (o, made, sent) in graph.items()
    ]  # fmt: skip
    return {"hồ sơ": case[:8], "số offer": len(offers), "đường": path}


def main():
    if OUT.exists():
        raise SystemExit(f"{OUT} đã có.")
    before, world = code_digest(), facts.dev()
    policy, know = world.base.policy, kg.Knowledge(world.base.policy)
    out, traces = {}, {}
    for damage in ("", *trial.DAMAGE):
        c, spent = Counter(), Counter()
        for case, viewer, rows, access in views(world, damage):
            (seen_g, graph), a = timed(lambda rows=rows, access=access: by_graph(know, rows, access))
            (seen_t, table), b = timed(lambda rows=rows, access=access, spent=spent: by_table(rows, access, policy, spent))
            v10, e = timed(lambda rows=rows, access=access: by_v10(rows, access))
            spent.update({"đồ thị": a, "bảng, gồm nạp quyền": b, "v10 đọc bản ghi": e})
            c["lượt nhìn"] += 1
            c["cùng tập bản ghi"] += seen_g == seen_t
            c["cùng offer, bản ghi tạo và bản ghi gửi"] += graph == table
            c["lượt chấp nhận"] += len(graph)
            yes = {i for i, (o, made, sent) in graph.items() if o and len(made) == 1 and sent}
            c["đủ căn cứ theo đồ thị"] += len(yes)
            right = {i for i, x in v10.items() if x[1] == rules.YES}
            c["v10 cho đúng thứ tự"] += len(right)
            c["v10 đúng thứ tự mà đồ thị thiếu căn cứ"] += len(right - yes)
            c["đồ thị đủ căn cứ mà v10 không cho đúng"] += len(yes - right)
            for i in right:
                o, _, ids = v10[i]
                path = {i, *graph.get(i, ("", (), ()))[1], *graph.get(i, ("", (), ()))[2]}
                c["v10 cho đúng thứ tự, cùng offer với đồ thị"] += i in graph and graph[i][0] == o
                c["v10 cho đúng thứ tự, mọi bản ghi nằm trên đường đồ thị"] += bool(ids) and set(ids) <= path
            many = len({o for o, *_ in graph.values()} | {identifier(r.get("EventID")) for r in rows if r[ACT] == CREATE}) > 1
            if not damage and viewer == "whole":
                if "một offer" not in traces and graph and not many:
                    traces["một offer"] = shown(rows, case, graph, table, v10)
                if "nhiều offer" not in traces and graph and many:
                    traces["nhiều offer"] = shown(rows, case, graph, table, v10)
        n = c["lượt nhìn"]
        out[damage or "log sạch"] = dict(c) | {"mili giây mỗi lượt": {k: round(1000 * v / n, 3) for k, v in spent.items()}}
    rows = max(world.base.clean.values(), key=len)
    everyone = rights.Access("", rights.AUDITOR, rights.AUDIT, None)
    memory = {}
    for name, work in (("đồ thị", lambda: by_graph(know, rows, everyone)), ("v10 đọc bản ghi", lambda: by_v10(rows, everyone))):
        tracemalloc.start()
        work()
        memory[name] = tracemalloc.get_traced_memory()[1]
        tracemalloc.stop()
    body = {
        "mã": before, "quy tắc": "R07", "kết quả": out, "vết": traces,
        "byte đỉnh ở hồ sơ dài nhất": memory,
        "ghi chú bộ nhớ": "Không đo được bảng: SQLite cấp phát ngoài bộ đếm của Python.",
    }  # fmt: skip
    if code_digest() != before:
        raise SystemExit("Mã đã đổi trong lúc đo.")
    OUT.write_text(json.dumps(body, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps(body, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
