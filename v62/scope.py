"""Secondary analysis: how many new event identities enter the planned projection?"""
import argparse
from itertools import groupby
from pathlib import Path
from types import SimpleNamespace

from v5.graph import CASE, ACT, LIFE, Event, identifier, scalar, sha
from v60.data import select, require
from v60.experiment import assignment
from v60.run import write
from v61.run import INPUT
from .allocation import simulate_pool, greedy


def projection(case, rows):
    # Scope and type priority are independent of timestamps, amounts and scores.
    # Abort if the projected identity index would require deduplication.
    index = {}
    for _,eid,act,life,owner in rows:
        eid = identifier(scalar(eid))
        require(eid and eid not in index, "Ambiguous event")
        index[eid] = Event(eid,0,eid,identifier(act),life.strip().lower(),None,
                           {"OfferID":identifier(scalar(owner))})
    return SimpleNamespace(case=case,events=tuple(index.values()),one=index.get)


def count(frame):
    added,changed,total = 0,0,0
    columns = [CASE,"EventID",ACT,LIFE,"OfferID"]
    ordered = frame[columns].sort_values(CASE)
    for case,rows in groupby(ordered.itertuples(index=False,name=None),key=lambda x:x[0]):
        g = projection(case,rows)
        first = assignment(g)
        pool = simulate_pool(g,first,50)
        second = greedy(g,first,pool)
        require(len(first.events)==len(second.events),"Different budgets")
        added += len(second.events-first.events)
        changed += int(first.events!=second.events)
        total += 1
    return dict(new_events=added,changed_cases=changed,cases=total)


if __name__=="__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--inputs",type=Path,default=INPUT)
    p.add_argument("--out",type=Path,required=True)
    args = p.parse_args()
    result = {}
    for split in ("dev","external"):
        f,c = select(args.inputs/"bpic2017_events.parquet",args.inputs/"benchmark_items.json",split)
        values = count(f)
        require(values["cases"]==c["cases"],"Selection incomplete")
        result[split] = dict(**values,selection=c["selection"])
        print(split,values,flush=True)
    write(args.out,dict(**result,code=sha(Path(__file__).read_bytes().replace(b"\r\n",b"\n"))))
