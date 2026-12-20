"""Paired BPIC2017 replay. Fail if v6.1 results or any direct proof differ."""
import argparse
import json
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from contextlib import nullcontext
from dataclasses import replace
from pathlib import Path
from time import monotonic

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from v5.graph import ROOT, key, sha
from v52.controls import YES
from v60 import RULES
from v60.data import logs, require, select
from v60.experiment import assignment, paired
from v60.run import commit, write
from v61.policy import Review
from v61.run import INPUT
from .allocation import plan, greedy, simulate_pool, SEED
from .proof import obligations, covers, check_paths
from .attest import open_session, release, verify

BASE = ROOT/"research/iciit2027/v61"
OUT = ROOT/"results/loan/workflow_v62"
SIGNER = Ed25519PrivateKey.generate()  # disposable, per worker. Never written to disk.
PUBLIC = SIGNER.public_key()


def evaluate(rows):
    r = Review(rows)
    g = r.graph
    grant = assignment(g)
    view = r.allowed(grant)
    proofs = obligations(r)
    stats = Counter()
    old = {}
    for c in RULES:
        original = r.release(c,grant)
        old[c] = original["kind"]=="exact"
        stats[f"{c}/active"] += int(original["status"]!="INACTIVE")
        stats[f"{c}/refs"] += int(old[c] or "support" in original)
        for bad in (replace(grant,revoked=True), replace(grant,acted=True),
                    replace(grant,assigned=False),replace(grant,purpose="other"),
                    replace(grant,case="")):
            require(open_session(r,bad,"A",c,authorized=True) is None
                    and release(r,c,bad,"A",None,SIGNER)=={"kind":"withheld"},"Bad grant")
            stats["denied"] += 1
        for role,purpose in (("operator","status"),("reviewer","reconcile")):
            low = replace(grant,role=role,purpose=purpose)
            require(open_session(r,low,"A",c,authorized=True) is None and
                    release(r,c,low,"A",None,SIGNER)==r.release(c,low),"Low privilege drift")
        if original["status"]!=YES:
            continue
        stats[c+"/yes"] += 1
        require(c in proofs,"Missing mandatory witness for "+c)
        available = covers(proofs[c],grant.events)
        require(available==old[c],"Fixed-scope upper bound differs for "+c)
        if old[c]:
            require(check_paths(original,view,proofs[c]),"Wrong direct proof")
            stats[c+"/direct"] += 1
            continue
        s = open_session(r,grant,"A",c,authorized=True)
        packet = release(r,c,grant,"A",s,SIGNER)
        require({k:v for k,v in packet.items() if k!="attestation"}==original,"Altered proof")
        if "attestation" in packet:
            def valid(p,subject="A"):
                return verify(p,view,grant,subject,s,g.revision,PUBLIC)
            require(valid(packet),"Signature failure")
            damaged = packet | {"attestation":packet["attestation"]|{"signature":"00"*64}}
            require(not valid(damaged) and not valid(packet,"B"),"Receipt not bound")
            stats[c+"/signed"] += 1
            stats["negative_receipt_checks"] += 2
            stats[c+"/signed_with_fragment"] += int("support" in original)
        else:
            stats[c+"/unresolved"] += 1

    # Additional eligibility is drawn without consulting any outcome. Comparison
    # uses exactly the same base grant, eligible pool and per-channel limits.
    for pct in (25,50,75,100):
        pool = simulate_pool(g,grant,pct)
        proposal = plan(g,grant,pool,proofs)
        require(len(grant.events)==len(proposal.events) and proposal.events<=pool,"Budget")
        stats[f"moved/{pct}"] += len(proposal.events-grant.events)
        stats[f"changed/{pct}"] += int(grant!=proposal)
        chosen_view = r.allowed(proposal)
        other = greedy(g,grant,pool) if pct==50 else None
        for code,groups in proofs.items():
            tag = f"{code}/plan{pct}"
            direct = r.release(code,proposal)
            ok = direct["kind"]=="exact"
            require(ok==covers(groups,proposal.events) and (not old[code] or ok),"Lost proof")
            if ok:
                require(check_paths(direct,chosen_view,groups),"Bad proposed path")
            stats[tag] += int(ok)
            if other:
                simple = r.release(code,other)["kind"]=="exact"
                require(simple==covers(groups,other.events),"Heuristic mismatch")
                stats[code+"/greedy"] += int(simple)
                stats[code+"/pool"] += int(covers(groups,pool))
                stats[code+"/greedy_loss"] += int(old[code] and not simple)
    return commit(r.record["decisions"]),dict(stats)


def finish(records):
    totals = Counter()
    for record in records:
        totals.update(record)
    ci = {}
    for j,name in enumerate((*RULES,"all")):
        codes = RULES if name=="all" else (name,)
        values = []
        for r in records:
            def n(field):
                return sum(r.get(c+"/"+field,0) for c in codes)
            values.append((n("yes"),n("signed"),n("plan50")-n("direct"),
                           n("plan50")-n("greedy")))
        ci[name] = {metric:paired([(row[i],row[0]) for row in values],6300+j)
                    for i,metric in enumerate(("signed","plan50","vs_greedy"),1)}
    return totals,ci


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--split",choices=["dev","external"],required=True)
    p.add_argument("--inputs",type=Path,default=INPUT)
    p.add_argument("--out",type=Path,default=OUT)
    p.add_argument("--workers",type=int,default=7,choices=range(1,9))
    args = p.parse_args()
    start = monotonic()
    prior = json.loads((BASE/(args.split+".json")).read_bytes())["comparison"]
    for name,expected in prior["code"].items():
        require(sha((ROOT/"v61"/name).read_bytes().replace(b"\r\n",b"\n"))==expected,
                "v6.1 changed")
    code = {name:sha(Path(__file__).with_name(name).read_bytes().replace(b"\r\n",b"\n"))
            for name in ("run.py","attest.py","allocation.py","proof.py","__init__.py")}
    dest = args.out/args.split
    dest.mkdir(exist_ok=True,parents=True)
    path = dest/"compare.json"
    require(not path.exists(),"Use fresh directory")
    frame,cohort = select(args.inputs/"bpic2017_events.parquet",
                          args.inputs/"benchmark_items.json",args.split)
    require(prior["cohort"]==cohort,"Unpaired cohort")
    print(cohort["cases"],cohort["events"],flush=True)
    hashes,records = [],[]
    with (ProcessPoolExecutor(max_workers=args.workers) if args.workers>1 else nullcontext()) as pool:
        work = pool.map(evaluate,logs(frame),chunksize=32) if pool else map(evaluate,logs(frame))
        for i,(h,v) in enumerate(work,1):
            hashes.append(h)
            records.append(v)
            if i%2500==0:
                print(i,round(monotonic()-start,1),flush=True)
    require(len(hashes)==cohort["cases"] and key(hashes)==prior["decision_digest"],"Decision drift")
    totals,ci = finish(records)
    for c in RULES:
        for field,old in (("yes","yes"),("direct","exact"),("active","active")):
            require(totals[c+"/"+field]==prior["metrics"]["50/"+c+"/"+old],"Baseline mismatch")
        require(totals[c+"/refs"]==totals[c+"/direct"]+prior["metrics"].get("50/"+c+"/added",0),
                "Diagnostic count mismatch")
    write(path,dict(cohort=cohort,decision_digest=key(hashes),assignment=prior["assignment"],
                    optional_seed=SEED,code=code,metrics=totals,paired=ci,
                    elapsed_seconds=round(monotonic()-start,2)))
    print(ci["all"],flush=True)


if __name__=="__main__":
    main()
