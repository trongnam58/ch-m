"""Practice only. Keep development examples and independent annotations separate."""

import argparse
import json
from itertools import product
from pathlib import Path

from v80.core import Case
from v82.samples import row
from v84.__main__ import verify
from v84.benchmark import METHODS, Family, sequence
from v84.cqe import encode, preserves
from v84.evidence import covers, paths
from v84.io import example, parse, template

OUT = Path("results/loan/workflow_v84/practice")


def task(name, variants, questions, visible, mode="strict"):
    doc = example()
    a = doc["audience"]
    a["mode"] = mode
    a["status"] = a["evidence"] = sorted({q[0] for q in questions})
    a["grant"].update(case=name, events=visible)
    doc["queries"] = questions
    doc["worlds"] = [
        {
            "rows": [e | {"case:concept:name": name} for e in rows],
            "secret": value,
            "context": None,
            "expected": [template()[0]["worlds"][0]["expected"][0] for _ in questions],
        }
        for value, rows in variants
    ]
    return doc


def exercises():
    # Two visible substitutes. Neither may be the first offer.
    rows = [row("a", "A_Accepted", 0)] + [
        row(f"o{i}", "O_Create Offer", i) for i in (1, 2, 3)
    ]
    yield task(
        "LAB08",
        [("earlier", rows), ("absent", [rows[0], *rows[2:]])],
        [["R08", "explain"]],
        ["a", "o2", "o3"],
    )
    # Same sends in both versions. Exactly 14 days is within the proxy window.
    dispatch = [
        row("o1", "O_Create Offer", 0),
        row("s1", "O_Sent (mail and online)", 1, "o1"),
        row("o2", "O_Create Offer", 2),
        row("s2", "O_Sent (mail and online)", 3, "o2"),
    ]
    yield task(
        "LAB15",
        [
            (str(i), dispatch + [row("end", "A_Cancelled", 14 * 1440 + i)])
            for i in (1, 2)
        ],
        [["R15", "explain"]],
        ["o1", "s1", "o2", "s2", "end"],
    )
    # Add an invisible third creation. Both traces meet the cost predicate.
    offers = [
        row(f"o{i}", "O_Create Offer", i, MonthlyCost=10 + i, OfferedAmount=100)
        for i in (1, 2, 3)
    ]
    yield task(
        "LAB21",
        [("two", offers[:2]), ("three", offers)],
        [["R21", "explain"]],
        ["o1", "o2"],
    )
    # Same event ID, but only completion is an admissible call.
    base = [
        row("app", "A_Create Application", 0),
        row("o", "O_Create Offer", 1),
        row("send", "O_Sent (mail and online)", 2, "o"),
        row("valid", "A_Validating", 5),
    ]
    yield task(
        "LAB12",
        [
            (
                life,
                [
                    *base[:3],
                    row(
                        "phone",
                        "W_Call after offers",
                        4,
                        **{"lifecycle:transition": life},
                    ),
                    base[3],
                ],
            )
            for life in ("complete", "start")
        ],
        [["R12", "status"]],
        ["app", "o", "send", "valid"],
    )
    # Keep the relation of two private flags secret. Only activities are public.
    variants = [
        (
            str(x == y),
            [
                row("app", "A_Create Application", 0, **{"case:RequestedAmount": x}),
                row("o", "O_Create Offer", 1, MonthlyCost=y, OfferedAmount=100),
            ],
        )
        for x, y in product((0, 100), (0, 100))
    ]
    # Use a shared case ID for both question orders. Count only one base family.
    questions = [["R20", "status"], ["R21", "explain"]]
    for queries in (questions, questions[::-1]):
        yield task("LABSEQ", variants, queries + [queries[0]], ["app", "o"], "history")


def make(folder):
    docs = list(exercises())
    sample = json.loads(json.dumps(docs[:1]))
    # Hand-worked example only. Never derive a reference label from a model run.
    for w in sample[0]["worlds"]:
        w["expected"] = [
            {
                "status": "SATISFIED",
                "follow_up": "UNASSESSED",
                "sources": ["Art5(1)"],
                "kind": "exact",
                "minimum": 2,
                "proofs": [["a", "o2"], ["a", "o3"]],
            }
        ]
    folder.mkdir(parents=True, exist_ok=False)
    for name, content in (("cases", docs), ("worked_r08", sample)):
        (folder / (name + ".json")).write_text(
            json.dumps(content, indent=2) + "\n", encoding="utf8"
        )
    print("Practice only:", folder)


def read(path):
    value = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(value, list) or not value:
        raise ValueError("Expected a nonempty array of families")
    return value


def explore(docs):
    print("case | rule | world | state | groups | all sets | allowed sets (EventID)")
    for i, doc in enumerate(docs, 1):
        a, worlds, qs = parse(doc)
        for j, w in enumerate(worlds, 1):
            case = Case(w.rows)
            valid = {e.eid for e in case.graph.events if not case.graph.issue(e)}
            for code in dict.fromkeys(q[0] for q in qs):
                groups = paths(case, code)
                total = covers(groups, valid)
                allowed = covers(groups, valid & a.grant.events)
                print(
                    i,
                    code,
                    j,
                    case.record["decisions"][code],
                    len(groups),
                    len(total),
                    allowed,
                    sep=" | ",
                )


def challenge(docs):
    print("Development only. Counts are scenarios, not independent observations.")
    for method in METHODS:
        leaks = []
        exact = denied = total = 0
        for i, doc in enumerate(docs, 1):
            a, worlds, qs = parse(doc)
            # v84.benchmark.sequence models authorized queries; no live sessions.
            if (
                a.grant.level(a.grant.case) != "P2"
                or any(w.secret is None for w in worlds)
                or len({w.secret for w in worlds}) < 2
                or any(
                    not any(e.get("EventID") in a.grant.events for e in w.rows)
                    for w in worlds
                )
            ):
                raise ValueError(
                    "Use P2 scenarios with at least two secret values and a nonempty visible trace"
                )
            replies = sequence(Family(str(i), tuple(worlds), a, tuple(qs)), method)
            if not preserves([encode(r) for r in replies], [w.secret for w in worlds]):
                leaks.append(i)
            for seq in replies:
                total += len(seq)
                exact += sum(r["kind"] == "exact" for r in seq)
                denied += sum(r["kind"] == "withheld" for r in seq)
        print(
            f"{method:12} lost={len(leaks)}/{len(docs)} exact={exact}/{total} denied={denied}/{total} cases={leaks}"
        )


def normalized(label):
    if label.get("kind") not in ("status", "exact", "withheld") or not all(
        label.get(k) for k in ("sources", "status", "follow_up")
    ):
        raise ValueError("Complete all labels before comparison")
    proofs = sorted(sorted(p) for p in label.get("proofs", []))
    if label["kind"] == "exact":
        if not proofs or any(
            len(set(p)) != label["minimum"] or len(set(p)) != len(p) for p in proofs
        ):
            raise ValueError("Invalid exact proof")
    elif proofs or label["minimum"] is not None:
        raise ValueError("Unexpected proof")
    return label | {"proofs": proofs, "sources": sorted(label["sources"])}


def compare(one, two):
    if one and "item" in one[0]:
        from research.bpic84_forms.bpic import PRIVATE_FIELDS, design
        from research.bpic84_forms.intake import KINDS, STATES, require
        from v84.grading import check_sets

        meta = design()

        def indexed(rows):
            out = {}
            for row in rows:
                tag = row["item"]
                frozen, ids, _ = meta[tag]
                require(
                    tag not in out
                    and set(row) == set(frozen) | PRIVATE_FIELDS
                    and all(row[k] == v for k, v in frozen.items()),
                    "Unpaired real forms",
                )
                require(
                    row["status"] in STATES.values() and row["kind"] in KINDS.values(),
                    tag,
                )
                internal = check_sets(row["internal_proofs"], ids)
                visible = check_sets(row["proofs"], set(row["allowed_shown_ids"]))
                require(
                    bool(internal) == (row["status"] in ("SATISFIED", "VIOLATION"))
                    and bool(visible) == (row["kind"] == "exact")
                    and (not visible or internal),
                    tag,
                )
                out[tag] = (row["status"], row["kind"], internal, visible)
            require(out.keys() == meta.keys(), "Missing BPIC case")
            return out

        a, b = indexed(one), indexed(two)
        diff = [k for k in a if a[k] != b[k]]
        print(f"Agreed {len(a) - len(diff)}/{len(a)}. Disagreements (case):", diff)
        return

    def separate(docs):
        labels = {}
        for i, doc in enumerate(docs, 1):
            parse(doc)
            for j, w in enumerate(doc["worlds"], 1):
                expected = w.pop("expected")
                if len(expected) != len(doc["queries"]):
                    raise ValueError("Need one label per question")
                for k, label in enumerate(expected, 1):
                    labels[i, j, k] = normalized(label)
        return docs, labels

    x, a = separate(one)
    y, b = separate(two)
    if encode(x) != encode(y):
        raise ValueError("Inputs or family order differ between readers")
    different = [k for k in a if a[k] != b[k]]
    print(
        f"Agreed {len(a) - len(different)}/{len(a)}. Disagreements (family, world, question):",
        different,
    )


def main():
    p = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = p.add_subparsers(dest="action", required=True)
    sub.add_parser("make").add_argument("folder", type=Path, nargs="?", default=OUT)
    for name in ("challenge", "paths"):
        sub.add_parser(name).add_argument(
            "file", type=Path, nargs="?", default=OUT / "cases.json"
        )
    c = sub.add_parser("compare")
    c.add_argument("reader_a", type=Path)
    c.add_argument("reader_b", type=Path)
    args = p.parse_args()
    verify()
    if args.action == "make":
        make(args.folder)
    elif args.action == "compare":
        compare(read(args.reader_a), read(args.reader_b))
    elif args.action == "paths":
        explore(read(args.file))
    else:
        challenge(read(args.file))


if __name__ == "__main__":
    main()
