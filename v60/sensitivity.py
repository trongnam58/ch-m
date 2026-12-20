"""Post-hoc R15 sensitivity. Resample only synthetic offer permissions on fixed real logs."""
import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
import json
from pathlib import Path

from v5.graph import ACT, CASE, SENT, TIME, key
from .data import select, logs, require
from .policy import Review
from .run import write


def supports(rows):
    r = Review(rows)
    if r.record["decisions"]["R15"] != "SATISFIED":
        return None
    g = r.graph
    # Common application and cancellation nodes stay visible. One bit per offer chain.
    frozen = [r.index[path[1]].owner for path in r.record["details"]["R15"]["citations"]]
    choices = [{r.index[path[1]].owner for path, ok in group if ok}
               for group in r.eligible("R15",g.events)]
    require(len(frozen)==len(choices) and all(first in group for first,group in zip(frozen,choices)),
            "Full evidence mismatch")
    out = Counter()
    out["cases"]=1
    out["multi"]+=int(any(len(group)>1 for group in choices))
    for i in range(1,11):
        ranks = {owner:int(key(f"v60-scope-{i}",g.case,"offer",owner)[:8],16)
                 for group in choices for owner in group}
        for p in (25,50,75):
            allowed = {owner for owner,v in ranks.items() if v < (2**32 * p // 100)}
            out[f"{p}/{i}/single"] += int(set(frozen)<=allowed)
            out[f"{p}/{i}/search"] += int(all(group & allowed for group in choices))
    return out


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("home",type=Path)
    args=parser.parse_args()
    inputs = args.home/"inputs"
    folder = args.home/"external"
    base = json.loads((folder/"compare.json").read_bytes())
    frame,meta=select(inputs/"bpic2017_events.parquet",inputs/"benchmark_items.json","external")
    require(meta==base["cohort"],"Cohort drift")
    # Necessary condition: at least one recorded dispatch within 14 days before cancellation.
    sent=frame.loc[frame[ACT]==SENT,[CASE,TIME]]
    end=frame.loc[frame[ACT]=="A_Cancelled",[CASE,TIME]]
    pair=sent.merge(end,on=CASE,suffixes=("_s","_a"))
    days=(pair[TIME+"_a"]-pair[TIME+"_s"]).dt.total_seconds()
    ids=set(pair.loc[(days>0)&(days<=14*86400),CASE])
    total=Counter()
    with ProcessPoolExecutor(max_workers=5) as pool:
        for record in pool.map(supports,logs(frame[frame[CASE].isin(ids)]),chunksize=12):
            if record:
                total.update(record)
    m=base["metrics"]
    require(total["cases"]==m["R15/yes"] and total["50/1/single"]==m["R15/single_visible"]
            and total["50/1/search"]==m["R15/v60_exact"],"Initial run was not reproduced")
    print(total["cases"],total["multi"],flush=True)
    for p in (25,50,75):
        gains=[total[f"{p}/{i}/search"]-total[f"{p}/{i}/single"] for i in range(1,11)]
        print(p,gains,sum(gains)/10,flush=True)
    write(folder/"sensitivity.json",dict(cohort=meta,counts=total,post_hoc=True))


if __name__ == "__main__":
    main()
