"""Recompute the published tables with extra data sources disabled for this process."""
from pathlib import Path
import runpy
import sys

ROOT = Path(__file__).resolve().parents[1]
DATASET = (ROOT/"data/interim/neuron_symbolic_MDE/benchmark_items.json").resolve()
BLOCKED = {"benchmark_rules_30.json","real_vs_injected_audit.json","real_llm_trajectories.json",
           "declare_profile_v2_evaluation.json","trace_safety_classifier.py","justification_tree.py",
           "constraint_ast.py"}


def main():
    checked = set()

    def inspect(event,args):
        if event!="open" or not isinstance(args[0],str):
            return
        path = Path(args[0]).absolute()
        if path==DATASET:
            checked.add(path)
            return
        if (path.suffix.lower() in {".parquet",".xes"} or path.name.lower() in BLOCKED
                or "neuron_symbolic_mde" in (s.lower() for s in path.parts)
                or "v65_mde" in path.parts or "earlier_exploration" in path.parts):
            raise RuntimeError("Unexpected auxiliary source "+path.name)

    sys.addaudithook(inspect)
    sys.argv = ["qa.score_v65_labels","--verify"]
    runpy.run_module("qa.score_v65_labels",run_name="__main__")
    if checked!={DATASET}:
        raise RuntimeError("Benchmark file not observed")
    print("Checked the single JSON input and all five tables")


if __name__=="__main__":
    main()
