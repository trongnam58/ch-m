"""v9.0 on the dev cases under access policies it was not trained on. Offline, D4 is never read.

python -m research.access_policies.measure [--workers 3]

BPIC 2017 records nobody's rights, so the published policy is a guess from behaviour. Here the
models are learned once, under that policy, and stay fixed. Only the policy of the measured views
changes, which is what an administrator who edits it does. The yardstick is H1 of v9.0, chosen
before this ran: at most 1% wrong among all conclusions, upper 95% bound, in every situation.
"""

import argparse
from collections.abc import Mapping
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace

import numpy as np

from v90 import evaluate, facts, output, protocol
from v90.base import facts as facts89
from v90.base import rights
from v90.base.gate import SCORED
from v90.base.protocol import NAMES, pct, span
from v90.base.report import table as markdown

OUT = output.RESULTS / "access_policies"
PUBLISHED = "published"
TITLES = {
    "own": "Chỉ thấy việc mình làm",
    "strict": "Chặt: 8 vai trò, cần 1/2 số người làm",
    PUBLISHED: "Đang dùng: 5 vai trò, cần 1/3",
    "loose": "Lỏng: 3 vai trò, cần 1/5",
    "wide": "Rất lỏng: 3 vai trò, cần 1/20",
}
SCOPES = ("rights", "rights_common", "rights_extended")
ARMS = {"sql": "SQL trên phần được xem", evaluate.PRIMARY: "v9.0", evaluate.BIT: "v9.0 và bộ kiểm"}
V89 = evaluate.ARMS.index("v89")


def policies(clean: Mapping) -> dict[str, rights.Policy]:
    """The same people every time, with more or fewer activity types in view."""
    base = rights.propose(clean)
    found = {
        "own": replace(base, roles=dict.fromkeys(base.roles, frozenset())),
        "strict": rights.propose(clean, roles=8, share=1 / 2),
        PUBLISHED: base,
        "loose": rights.propose(clean, roles=3, share=1 / 5),
        "wide": rights.propose(clean, roles=3, share=1 / 20),
    }
    return {name: rights.approve(p) for name, p in found.items()}


def in_view(clean: Mapping, policy: rights.Policy) -> float:
    """Mean share of a case's events that a person who worked on it may see."""
    shares = [
        len(facts89.limited(rows, person, policy)[1]) / len(rows)
        for rows in clean.values()
        for person in facts89.team(rows, policy)
    ]
    return float(np.mean(shares))


def _table(job: tuple) -> facts.Table:
    return facts.table(*job)


def _tables(world: facts.World, pool: ProcessPoolExecutor, jobs: list) -> facts.Table:
    return facts.merge(list(pool.map(_table, [(world, *j) for j in jobs])))


def tally(table: facts.Table, columns: Mapping, learned: list, broken: frozenset) -> dict:
    """group -> scope -> arm -> rates, and the interval of the share of wrong statements"""
    where = {f: i for i, s in enumerate(evaluate.SCOPES.values()) for f in s}
    scope = np.array([where.get(f, -1) for f in table.families])
    group = np.array([k in broken for k in SCORED])
    rows = evaluate.score(table, columns, learned)
    counts = evaluate.counted(rows, group, scope, len(table.cases), len(evaluate.SCOPES))
    counts = np.insert(counts, V89, 0, axis=-2)  # v8.9 is not measured here
    out = {}
    for k, g in enumerate(evaluate.GROUPS):
        for i, s in enumerate(evaluate.SCOPES):
            if s not in (*SCOPES, "clean", "common", "extended"):
                continue
            spans = evaluate.intervals(counts[:, i, k])
            out.setdefault(g, {})[s] = {
                a: evaluate.summary(counts[:, i, k, evaluate.ARMS.index(a)].sum(0))
                | {"interval": spans[a]["statement_risk"]}
                for a in ARMS
            }
    return out


def measure(world: facts.World, workers: int, published: Mapping) -> dict:
    views = [("noise", i, 3) for i in range(3)] + [("clean", i, 2) for i in range(2)]
    # The jobs of evaluate.tables in the same order: the order of the rows moves the last digits of a fit.
    teach = [(s, i, 3) for s in ("plant", "lost") for i in range(3)] + [(s, 0, 1) for s in facts.TRAINING]
    clean, out = world.base.clean, {}
    made = policies(clean)
    if made[PUBLISHED] != world.base.policy:
        raise SystemExit("Chính sách đang dùng không còn là chính sách đã công bố.")
    with ProcessPoolExecutor(max_workers=workers) as pool:
        table = _tables(world, pool, [*views, *teach])
        columns, learned, final = evaluate.train(table, pool)
        for name in (PUBLISHED, *(n for n in made if n != PUBLISHED)):
            if name != PUBLISHED:
                table = _tables(world._replace(base=world.base._replace(policy=made[name])), pool, views)
            out[name] = {
                "in view": in_view(clean, made[name]),
                "roles": {r: len(a) for r, a in made[name].roles.items()},
                "people": len(made[name].people),
                "methods": tally(table, columns, learned, final.broken),
            }
            if name == PUBLISHED:
                check(out, published)
            print(name, f"{out[name]['in view']:.2f}", flush=True)
    return out


def check(found: Mapping, published: Mapping) -> None:
    """The published policy has to give the published counts, or this measures something else."""
    for g, scopes in found[PUBLISHED]["methods"].items():
        for s, arms in scopes.items():
            for a, r in arms.items():
                old = published["methods"][g][s][a]
                got, want = ([x[k] for k in ("pairs", "concluded", "wrong")] for x in (r, old))
                if got != want:
                    raise SystemExit(f"Không tái lập được số đã công bố: {g}, {s}, {a}: {got}, cần {want}.")


def report(found: Mapping) -> str:
    def cells(name, group, arm):
        rates = found[name]["methods"][group]
        return [f"{pct(rates[s][arm]['coverage'], 1)} / {pct(rates[s][arm]['risk'])}" for s in SCOPES]

    parts = [
        "# v9.0 dưới các chính sách quyền khác nhau · dev",
        "Mô hình học một lần dưới chính sách đang dùng rồi giữ nguyên. Chỉ quyền xem thay đổi. "
        "Mỗi ô là độ phủ / tỉ lệ sai. Đây là số dev, có tính mô tả.",
    ]
    for group, title in (("all", "Cả 21 quy tắc"), ("broken", "Tám quy tắc có vi phạm thật")):
        for arm, label in ARMS.items():
            rows = [
                (TITLES[n], pct(found[n]["in view"], 0), *cells(n, group, arm)) for n in TITLES if n in found
            ]
            header = ("Chính sách", "Phần hồ sơ thấy được", *(NAMES[s] for s in SCOPES))
            parts.append(f"## {title} · {label}\n\n" + markdown(header, rows))
    limit, rows = protocol.MAX_RISK, []
    for n in TITLES:
        if n in found:
            spans = [found[n]["methods"]["all"][s][evaluate.PRIMARY]["interval"] for s in SCOPES]
            ok = all(ci is None or ci[1] <= limit for ci in spans)
            rows.append((TITLES[n], *map(span, spans), "đạt" if ok else "không đạt"))
    header = ("Chính sách", *(NAMES[s] for s in SCOPES), f"Cận trên ≤ {pct(limit, 0)}")
    parts.append("## Tỉ lệ sai trên mọi câu kết luận của v9.0, KTC 95%\n\n" + markdown(header, rows))
    return "\n\n".join(parts) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--workers", type=int, default=3)
    args = parser.parse_args()
    dev = output.RESULTS / "dev"
    if issues := output.problems(dev):
        raise SystemExit("Chạy `python -m v90 dev` trước:\n" + "\n".join(issues))
    found = measure(facts.dev(), args.workers, output.read_json(dev / "metrics.json"))
    OUT.mkdir(parents=True, exist_ok=True)
    output.write_json(OUT / "metrics.json", {"code": output.code_digest(), "policies": found})
    text = report(found)
    (OUT / "REPORT.md").write_text(text, encoding="utf-8", newline="\n")
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
