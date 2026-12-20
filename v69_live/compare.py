"""Only published aggregate reference scores. No MDE code, outputs per item, or inputs."""
import csv
from io import StringIO
from .audit import RESULTS, table, check, save

SOURCE_URL = ("https://github.com/kienquang/neuron_symbolic_MDE/blob/"
              "1310a415d62762b0df2e1bc46ebd0692ad97dd23/results/")
# Reported percentages, not counts. The unique compatible integer is reconstructed below.
PAPER = "rq1_rq2_rq3_paper_tables.md"
DETAIL = "declare_profile_v2_evaluation.json"
REFERENCE = {
    "all": (300, 88.33, 0.8836, "full_all_300"),
    "BPIC2017_REAL": (224, 88.39, 0.8716, "Real Unaltered BPIC 2017 (All)"),
    "real_heldout_test": (99, 78.79, 0.7559, "HELDOUT Real Unaltered"),
    "other_76": (76, 88.16, 0.7965, "Controlled Fault-Injected (All)"),
    "dev": (150, 92.67, 0.9258, "DEV"),
    "heldout_test": (150, 84.00, 0.8391, "full_heldout_150")
}


def main():
    metrics = {(r["group"],r["arm"]):r for r in table(RESULTS / "metrics.csv")}
    rows = []
    for group, (n, acc, f1, field) in REFERENCE.items():
        matching = [i for i in range(n+1) if round(100*i/n, 2) == acc]
        check(len(matching)==1, "Not a uniquely recoverable count")
        count, = matching
        for arm in ("offline","llm_graph","live_checked"):
            r = metrics[group, arm]
            check(int(r["n"]) == n, "Different population")
            correct = int(r["correct"])
            rows.append(dict(group=group,n=n,arm=arm,correct=correct,accuracy_pct=round(100*correct/n,4),
                             macro_f1=r["macro_f1"],no_output=r["no_output"],
                             mde_correct_inferred=count,mde_published_pct=acc,mde_published_macro_f1=f1,
                             delta_correct=correct-count,delta_pp=round(100*(correct-count)/n,4),
                             mde_field=field,mde_source=SOURCE_URL+(PAPER if group=="dev" else DETAIL)))
    out = StringIO()
    writer = csv.DictWriter(out, fieldnames=rows[0].keys(), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    save(RESULTS/"comparison.csv",out.getvalue().encode())
    print("Compared",len(REFERENCE),"reported groups against 3 local arms each.")


if __name__ == "__main__":
    main()
