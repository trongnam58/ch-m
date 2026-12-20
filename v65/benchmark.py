"""Import only the pinned BPIC2017 inputs from a local neuron_symbolic_MDE checkout."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path

from scripts.fetch_loan_benchmark import FILES
from v5.graph import ROOT, RESERVED, CASE
from v60 import RULES
from v60.data import require

LOCAL = ROOT/"data/interim/neuron_symbolic_MDE"
PARQUET = "data/interim/bpic2017_events.parquet"
PINS = {**FILES,PARQUET:RESERVED}


def checked(path,pin):
    data = path.read_bytes()
    normalized = data.replace(b"\r\n",b"\n") if path.suffix==".json" else data
    require(hashlib.sha256(normalized).hexdigest()==pin,"Unrecognized input "+path.name)
    return data


def copy_inputs(source,destination=LOCAL):
    # Preflight every file before writing. Never execute source code or overwrite data.
    pending = []
    for rel,pin in PINS.items():
        name = Path(rel).name
        data = checked(source/rel,pin)
        target = destination/name
        if target.exists():
            require(checked(target,pin)==data,"Different existing copy "+name)
        else:
            pending.append((target,data))
    destination.mkdir(parents=True,exist_ok=True)
    for path,data in pending:
        with path.open("xb") as f:
            f.write(data)
        require(path.read_bytes()==data,"Incomplete copy "+path.name)


def audit(home=LOCAL):
    for name,pin in PINS.items():
        checked(home/Path(name).name,pin)
    items = json.loads((home/"benchmark_items.json").read_bytes())
    rules = json.loads((home/"benchmark_rules_30.json").read_bytes())
    require(len(items)==len({i["benchmark_id"] for i in items})==
            len({i["events"][0][CASE] for i in items})==300,"Benchmark coverage")
    require(len(rules)==30 and {i["rule_id"] for i in items}=={r["rule_id"] for r in rules},
            "Rule inventory")
    require(Counter(i["ground_truth_label"] for i in items)==
            Counter(ENTAILED=100,CONTRADICTED=100,BASELESS=100),"Label inventory")
    result = {}
    for split in ("dev","heldout_test"):
        group = [i for i in items if i["dataset_split"]==split]
        require(len(group)==150,"Split")
        result[split] = dict(n=len(group),labels=Counter(i["ground_truth_label"] for i in group),
                             origins=Counter(i["trace_origin"].split("_")[0] for i in group),
                             five_rules=Counter(i["rule_id"] for i in group if i["rule_id"] in RULES))
    return result


if __name__=="__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--source",type=Path)
    args = p.parse_args()
    if args.source:
        copy_inputs(args.source)
    print(json.dumps(audit(),indent=2,sort_keys=True))
