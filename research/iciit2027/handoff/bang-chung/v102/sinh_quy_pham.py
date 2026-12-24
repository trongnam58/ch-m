"""Draft the norms of the two labelled samples again with the present code, and score them.

    python -X utf8 sinh_quy_pham.py <folder of laws read by `v10 law`>

Both samples have been seen by now, so these numbers say what the later changes did to known sentences.
They are no measure of unseen law; the frozen outputs in cham_quy_pham.json are."""

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[4]), str(HERE)]

import cham_quy_pham

from lawkg import grounds, propose, source, verify
from v10 import importing

FIELDS = ("bearer", "modality", "kind", "earlier", "later", "limit", "condition")


def drafts(law: Path) -> dict[str, dict]:
    out = {}
    with source.using(importing.load(law)):
        parties, texts = source.parties(), source.texts()
        for unit in importing.clauses():
            for i, n in enumerate(propose.norms(unit, texts[unit], parties), 1):
                rest = verify.limits(n["quote"], [n["condition"]])
                seen = {
                    "problems": n["problems"],
                    "doubts": grounds.doubts(n, texts[unit], rest),
                }
                out[f"{unit}.N{i}"] = {
                    "quote": n["quote"],
                    "may": {k: n[k] for k in FIELDS} | seen,
                }
    return out


def main(folder: Path) -> None:
    out = {}
    for name, law in (("lan_bon", "32011L0083"), ("lan_nam", "32023L2225")):
        frozen = json.loads(
            (HERE / f"{name}_quy_pham.json").read_text(encoding="utf-8")
        )
        made = drafts(
            next(p for p in sorted(folder.iterdir()) if p.name.startswith(law))
        )
        rows = [{"id": r["id"], **made[r["id"]]} for r in frozen["đầu ra"]]
        # A draft that is no longer an order holds the whole sentence, so one quote may open the other.
        for a, b in zip(rows, frozen["đầu ra"], strict=True):
            assert a["quote"].startswith(b["quote"]) or b["quote"].startswith(
                a["quote"]
            ), a["id"]
        file = f"{name}_sau_sua.json"
        (HERE / file).write_text(
            json.dumps(frozen | {"đầu ra": rows}, ensure_ascii=False, indent=1) + "\n",
            encoding="utf-8",
            newline="\n",
        )
        labels = (
            "quy_pham_nhan_mo_hinh.json"
            if name == "lan_bon"
            else "quy_pham_2_nhan_mo_hinh.json"
        )
        out[name] = cham_quy_pham.score(file, labels)
    text = json.dumps(out, ensure_ascii=False, indent=1)
    (HERE / "cham_quy_pham_sau_sua.json").write_text(
        text + "\n", encoding="utf-8", newline="\n"
    )
    for name, r in out.items():
        tops = [f"{k} {r[k]['đúng, mọi câu']}" for k in ("bearer", "modality", "kind")]
        print(name, *tops, "| im lặng:", len(r["sai mà không có cảnh báo nào"]))


if __name__ == "__main__":
    main(Path(sys.argv[1]))
