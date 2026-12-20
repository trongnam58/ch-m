"""Single input replay. No external model, author code, cache, auxiliary log or network."""
from pathlib import Path
import platform
import sys
from . import ROOT,SOURCE

BLOCK = {"benchmark_rules_30.json","real_vs_injected_audit.json",
         "real_llm_trajectories.json","declare_profile_v2_evaluation.json",
         "trace_safety_classifier.py","justification_tree.py","constraint_ast.py"}


def restrict():
    # Cache the OS version before pandas import (Windows uses the ver command).
    platform.uname()
    seen = set()
    policy = {ROOT/"data/processed/loan_policy_2008_48.json"}
    def inspect(event,args):
        if event in ("socket.connect","socket.getaddrinfo","subprocess.Popen"):
            raise RuntimeError("Offline replay only")
        if event!="open" or not isinstance(args[0],str):
            return
        path = Path(args[0]).absolute()
        if path==SOURCE:
            seen.add(path)
            return
        parts = [x.casefold() for x in path.parts]
        if (path.suffix.lower() in (".parquet",".xes") or path.name.lower() in BLOCK
                or "neuron_symbolic_mde" in parts
                or any(x in parts for x in ("v65_mde","earlier_exploration","v65_labels"))
                or ((ROOT/"data") in path.parents and path not in policy)
                or (ROOT/"results/loan") in path.parents and "deps" not in parts):
            raise RuntimeError("Disallowed input "+path.name)
    sys.addaudithook(inspect)
    return seen
