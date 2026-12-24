"""Scores the citation reader against labels a language model wrote without seeing its output.

python -X utf8 cham_dan_chieu.py [DIR]     from the root of the repository

The first number of each sample is of the output frozen before the labels existed. With DIR, a folder that
holds the laws read by `python -m v10 read` (DIR/<file name>/law.json), today's reader is scored as well.
Those later numbers were reached after looking at the errors, so they are no test of anything new.
The labels are the work of one model in one pass. They are not the labels of a lawyer.
"""

import json
import sys
from pathlib import Path

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE.parents[4]))
from lawkg import bench, source
from v10 import importing, references

LAWS = {"2014/17": "32014L0017.xhtml", "2023/2225": "32023L2225.fmx4.zip", "2011/83": "32011L0083.fmx4.zip"}
SAMPLES = (("nhan_mo_hinh", "lan_dau_luat_khac"), ("nhan_mo_hinh_2", "lan_hai_luat_khac"), ("nhan_mo_hinh_3", "lan_ba_luat_moi"))  # fmt: skip


def load(name: str) -> dict:
    return json.loads((HERE / f"{name}.json").read_text(encoding="utf-8"))


def today(labels: dict, folder: Path) -> dict:
    """The same sentences read by the code as it stands, found again by unit and number of the sentence."""
    out = {}
    for act, file in LAWS.items():
        wanted = [i for i in labels if i.startswith(act + "#")]
        if not wanted:
            continue
        with source.using(importing.load(folder / file)):
            for i in wanted:
                unit, _, at = i.split("#")[1].partition("@")
                start = int(at.split("-")[0])
                near = [x for x in references.of(unit) if abs(x.sentence[0] - start) <= 10]
                out[i] = [{k: getattr(x, k) for k in ("act", "target", "points", "effect")} for x in near]
    return out


def unseen(labels: dict, folder: Path) -> dict:
    """Exclusions the reader takes for something else: does the form still send a person to the sentence? A
    provision on a list of what still applies is not switched off by it, so it is not counted."""
    out = {"missed": 0, "named to the reviewer": 0, "silent": []}
    for act, file in LAWS.items():
        if not any(i.startswith(act + "#") for i in labels):
            continue
        with source.using(importing.load(folder / file)):
            for i, rows in labels.items():
                unit = i.split("#")[1].partition("@")[0]
                for c in rows if i.startswith(act + "#") else ():
                    if (
                        c["act"]
                        or c["effect"] not in bench.SWITCHES - {"applies only"}
                        or c["target"] not in references.texts()
                    ):
                        continue
                    if any(x.source == unit for x in references.limits(c["target"])):
                        continue
                    told = unit in references.unread(c["target"]) or unit == c["target"]
                    out["missed"] += 1
                    out["named to the reviewer"] += told
                    out["silent"] += [] if told else [f"{i} -> {c['target']} ({c['effect']})"]
    return out


def main() -> None:
    report = {}
    for labelled, frozen in SAMPLES:
        labels, first = load(f"nhan/{labelled}"), load(frozen)
        report[frozen] = {
            "code": first["code"],
            "frozen before the labels": bench.score(labels, first["links"]),
        }
        report[frozen]["differences"] = bench.differences(labels, first["links"])
        if len(sys.argv) > 1:
            report[frozen]["exclusions not read as one"] = unseen(labels, Path(sys.argv[1]))
            report[frozen]["after the errors were seen"] = bench.score(
                labels, today(labels, Path(sys.argv[1]))
            )
    text = json.dumps(report, ensure_ascii=False, indent=1)
    (HERE / "cham_dan_chieu.json").write_text(text + "\n", encoding="utf-8", newline="\n")
    for name, r in report.items():
        print(name, r.get("exclusions not read as one"))
        for when in ("frozen before the labels", "after the errors were seen"):
            if s := r.get(when):
                e, w = s["effect of a right target"], s["may switch the target off"]
                print(f"{name}, {when}: sentences {s['sentences']}, targets right {s['sentences with every target right']}, "
                      f"units F1 {s['units']['f1']:.3f}, points F1 {s['points']['f1']:.3f}, effects {e['right']}/{e['of']}, exclusions found {w['right']}/{w['wanted']}, wrongly {w['given'] - w['right']}")  # fmt: skip


if __name__ == "__main__":
    main()
