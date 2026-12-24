"""I2 and CLI1 through the typed commands: every call is `python -m v10 ...` in a process of its own, on
folders that start empty.

    python -B -X utf8 <this file>          writes ket_qua.json next to it, and refuses to overwrite

The loan is synthetic, and the approvals of rights are simulated: they are written in the temporary folder
only. `model` has to have been run once. Nothing here says how often the module is right.
"""

import csv
import json
import os
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[6]
sys.path.insert(0, str(ROOT))

from v10 import dataset  # noqa: E402
from v10.__main__ import code_digest  # noqa: E402
from v90.base.tests.conftest import loan  # noqa: E402
from v90.core.graph import CASE  # noqa: E402

OUT = Path(__file__).with_name("ket_qua.json")
COLUMNS = (*dataset.REQUIRED, *dataset.OPTIONAL)
SELLER = ("--person", "User_2", "--purpose", "handle")
AUDITOR = ("--person", "User_9", "--purpose", "audit")  # simulated, in the temporary folder only
STRANGER = ("--person", "User_77", "--purpose", "handle")
RANDOM = ("id", "at", "time", "request", "prev", "hash", "previous")


def v10(*args):
    done = subprocess.run(
        [sys.executable, "-X", "utf8", "-B", "-m", "v10", *map(str, args)],
        cwd=ROOT, capture_output=True, text=True, encoding="utf-8", env={**os.environ, "OPENBLAS_NUM_THREADS": "1"},
    )  # fmt: skip
    return {"exit": done.returncode, "out": done.stdout, "err": done.stderr.strip()[-400:]}


def table(path, rows, columns=COLUMNS):
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, columns, extrasaction="ignore")
        w.writeheader()
        w.writerows({k: "" if v is None else v for k, v in r.items()} for r in rows)
    return path


def make(home, name, score, masked=()):
    """A folder with one loan whose credit score is `score`; `masked`: fields nobody is granted."""
    rows = [r | {CASE: "L1"} | ({"CreditScore": score} if r.get("CreditScore") is not None else {}) for r in loan()]
    folder = home / name
    steps = [v10("cases", table(home / f"{name}.csv", rows), "--data", folder, "--source", "ngân hàng thử")]
    steps += [v10("policy", "--data", folder)]
    policy = json.loads((folder / "policy.json").read_text(encoding="utf-8"))
    (folder / "policy.json").write_text(json.dumps(policy | {"auditors": ["User_9"]}), encoding="utf-8")
    steps += [v10("fields", "--data", folder)]
    path = folder / "fields.json"
    grants = json.loads(path.read_text(encoding="utf-8"))
    grants["rows"] = [r for r in grants["rows"] if r[2] not in masked]
    path.write_text(json.dumps(grants, ensure_ascii=False), encoding="utf-8")
    steps += [v10(m, "approve", "--data", folder) for m in ("policy", "fields")]
    assert all(s["exit"] == 0 for s in steps), steps
    return folder


def log(folder):
    """The access log without what is random or a clock."""
    lines = [json.loads(x) for x in (folder / "access.jsonl").read_text(encoding="utf-8").splitlines()]
    return [{k: v for k, v in x.items() if k not in RANDOM and not (isinstance(v, str) and len(v) == 32)} for x in lines]


def all_a_person_gets(folder, home, who):
    out = home / f"{folder.name}-{who[1]}.txt"
    asked = [v10("next", "--data", folder, *who, "--case", "L1", *more) for more in ((), ("--explain",))]
    asked += [v10("plan", "--data", folder, *who, "--case", "L1", "--out", out)]
    asked += [v10("plan", "--data", folder, *who, "--batch")]
    return {"screens": [(a["exit"], a["out"].replace(out.name, "FILE").replace(str(home), "")) for a in asked],
            "file": out.read_text(encoding="utf-8"), "log": log(folder)}  # fmt: skip


def main():
    if OUT.exists():
        raise SystemExit(f"{OUT.name} đã có.")
    before, found = code_digest(), {}
    with tempfile.TemporaryDirectory() as t, ThreadPoolExecutor(3) as pool:
        home = Path(t)
        hidden, open_ = ("CreditScore",), ()
        jobs = [("m1", 700.0, hidden), ("m2", 0.0, hidden), ("m3", "", hidden), ("o1", 700.0, open_), ("o2", 0.0, open_)]
        made = dict(zip([j[0] for j in jobs], pool.map(lambda j: make(home, *j), jobs), strict=True))
        got = dict(zip(made, pool.map(lambda f: all_a_person_gets(f, home, SELLER), made.values()), strict=True))
        all_ = dict(zip(made, pool.map(lambda f: all_a_person_gets(f, home, AUDITOR), made.values()), strict=True))
        for who, x in (("người xử lý", got), ("người thấy mọi sự kiện", all_)):
            found[f"{who}, trường bị che, ba giá trị khác nhau: mọi thứ nhận được giống nhau"] = x["m1"] == x["m2"] == x["m3"]
        found["người thấy mọi sự kiện, trường được xem: hai giá trị cho hai kết quả"] = all_["o1"]["screens"] != all_["o2"]["screens"]
        for n in ("m1", "o1", "o2"):
            found[f"R17 ở {n}"] = [x for x in all_[n]["screens"][1][1].splitlines() if "R17" in x]
        base = got["o1"]["screens"][0][1]

        a = made["o1"]
        ask = lambda *more, who=SELLER: v10("next", "--data", a, *who, *more)  # noqa: E731
        refused = ask("--case", "L1", who=STRANGER)["out"]
        found["người không làm hồ sơ này"] = refused.strip()
        found["sai mục đích, cùng câu từ chối"] = (
            ask("--case", "L1", who=("--person", "User_2", "--purpose", "audit"))["out"].replace("User_2", "User_77") == refused
        )
        found["mã hồ sơ không có, cùng câu từ chối"] = ask("--case", "L9")["out"].replace("L9", "L1") == refused
        # taken back between two questions of one session, then given again
        path = a / "fields.json"
        kept = path.read_text(encoding="utf-8")
        table_ = json.loads(kept)
        path.write_text(json.dumps(table_ | {"approved": ""}), encoding="utf-8")
        after = ask("--case", "L1")["out"]
        found["thu hồi bảng quyền trường giữa phiên: kết quả cũ không còn hiện"] = after != base and "[R17] Xem" not in after
        path.write_text(kept, encoding="utf-8")
        found["cấp lại: như lúc đầu"] = ask("--case", "L1")["out"] == base
        policy = a / "policy.json"
        kept = policy.read_text(encoding="utf-8")
        policy.write_text(json.dumps(json.loads(kept) | {"approved": ""}), encoding="utf-8")
        gone = ask("--case", "L1")
        found["thu hồi chính sách giữa phiên"] = (gone["out"] + gone["err"]).strip()[-200:]
        policy.write_text(kept, encoding="utf-8")

        # what goes wrong when loans are taken in, in the words the person reads
        rows = [r | {CASE: "L1"} for r in loan()]
        bad = {
            "thiếu cột": table(home / "x1.csv", rows, [c for c in COLUMNS if c != "OfferID"]),
            "sai loại tệp": home / "x2.xlsx",
            "ô lệch cột": home / "x3.csv",
        }
        bad["sai loại tệp"].write_text("x", encoding="utf-8")
        text = table(home / "x4.csv", rows).read_text(encoding="utf-8")
        bad["ô lệch cột"].write_text(text.rstrip() + ",9\n", encoding="utf-8")
        for name, file in bad.items():
            r = v10("cases", file, "--data", home / f"to {name}", "--source", "x")
            found[f"nhập tệp {name}"] = [r["exit"], r["err"].splitlines()[-1]]
        r = v10("cases", home / "o1.csv", "--data", a, "--source", "x")
        found["nhập đè thư mục đã có"] = [r["exit"], r["err"].splitlines()[-1].replace(str(home), "...")]
        bare = home / "bare"
        v10("cases", home / "o1.csv", "--data", bare, "--source", "x")
        r = v10("next", "--data", bare, *SELLER, "--case", "L1")
        found["chưa có chính sách"] = [r["exit"], (r["out"] + r["err"]).strip()[-200:].replace(str(home), "...")]
        found["màn hình mẫu của plan"] = got["o1"]["screens"][2][1].splitlines()[:4]
    assert code_digest() == before
    text = json.dumps({"code": before, "found": found}, ensure_ascii=False, indent=1)
    OUT.write_text(text + "\n", encoding="utf-8", newline="\n")
    print(text)


if __name__ == "__main__":
    main()
