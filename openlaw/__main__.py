"""python -m openlaw dev|external|graph|ask

dev       notes beside the v9.0 conclusions on the 125 dev cases, offline
external  owner run, once: the same on the external cases of v9.0. Needs its finished result.
graph     write the policy graph with the open questions
ask       the v9.0 question desk with one more line about open points of the law
"""

import argparse
import hashlib
import json
import sys
from pathlib import Path

from v90 import output

from . import VERSION, questions

HOME = Path(__file__).parent
RESULTS = output.ROOT / "results" / "loan" / "openlaw"


def code_digest() -> str:
    h = hashlib.sha256()
    for p in sorted([*HOME.glob("*.py"), *HOME.glob("*.json")]):
        h.update(p.name.encode() + p.read_bytes().replace(b"\r\n", b"\n"))
    return h.hexdigest()


def _published(split: str) -> dict:
    folder = output.RESULTS / split
    if found := output.problems(folder):
        raise SystemExit(f"Cần kết quả {split} còn nguyên của v9.0: {'; '.join(found)}")
    return output.read_json(folder / "metrics.json")


def _finish(world, gates, split: str, code: tuple[str, str], workers: int, published: dict) -> int:
    from . import measure, protocol, report

    result = measure.run(world, gates, workers)
    if changed := measure.unchanged(result, published):
        raise SystemExit(f"Kết luận của v9.0 không khớp số đã công bố ở: {', '.join(changed)}. Không ghi gì.")
    audit = {"split": split, "version": VERSION, "openlaw": code[0], "v90": code[1]}
    result |= {"audit": audit, "checks": protocol.judge(result)}
    folder = RESULTS / split
    folder.mkdir(parents=True, exist_ok=True)
    output.write_json(folder / "metrics.json", result)
    (folder / "REPORT.md").write_text(report.markdown(result), encoding="utf-8", newline="\n")
    print(folder / "REPORT.md")
    return 0


def _release():
    from v90 import gate

    return gate.load((output.RESULTS / "dev" / output.MODEL).read_text(encoding="utf-8"))


def dev(args: argparse.Namespace) -> int:
    from v90 import facts

    from . import gates

    code, published, world = (code_digest(), output.code_digest()), _published("dev"), facts.dev()
    learned = gates.folds(world, _release(), RESULTS / "gates.json", args.workers)
    return _finish(world, learned, "dev", code, args.workers, published)


def external(args: argparse.Namespace) -> int:
    from v90 import external as cohort

    if (RESULTS / "external" / "metrics.json").exists():
        raise SystemExit("Lượt này đã chạy. Chỉ chạy một lần; giữ kết quả đó.")
    if args.events is None:
        raise SystemExit("Cần --events: đường dẫn tới bpic2017_events.parquet.")
    code, published = (code_digest(), output.code_digest()), _published("external")
    _published("dev")  # the release model is read from there
    tried = RESULTS / "dev" / "metrics.json"
    if not tried.exists() or output.read_json(tried)["audit"]["openlaw"] != code[0]:
        raise SystemExit("Mã openlaw này chưa chạy trên dev. Chạy `python -m openlaw dev` trước.")
    world, _ = cohort.load(args.events)
    return _finish(world, [_release()], "external", code, args.workers, published)


def graph(args: argparse.Namespace) -> int:
    from . import graph as law

    RESULTS.mkdir(parents=True, exist_ok=True)
    built = law.build(questions.load())
    output.write_json(RESULTS / "graph.json", built.to_dict())
    print(json.dumps({c: law.trace(built, c) for c in args.rule or []}, ensure_ascii=False, indent=1))
    print(f"{len(built.nodes)} nút, {len(built.edges)} cạnh: {RESULTS / 'graph.json'}")
    return 0


def ask(args: argparse.Namespace) -> int:
    from v90 import __main__ as v90
    from v90 import breach, service
    from v90.core.graph import key

    from . import desk

    if not (args.person and args.case and args.question):
        raise SystemExit("Cần --person, --case và --question.")
    world, table = v90._desk(v90._policy(v90.POLICY))
    grants, fixed = v90._grants(v90.GRANTS), breach.Fixed(v90.FIXED)
    session = service.Session(table, world.base.clean, v90._ledger(), None, grants, fixed)
    # shortcut: as in v9.0, the name on the command line is trusted
    answer = desk.ask(session, questions.load(), args.person, args.purpose, key(args.case), args.question)
    print("\n".join(answer["text"]))
    return 0


MODES = {f.__name__: f for f in (dev, external, graph, ask)}


def main(argv: list | None = None) -> int:
    ap = argparse.ArgumentParser(
        prog="python -m openlaw",
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
        allow_abbrev=False,
    )
    ap.add_argument("mode", choices=MODES)
    ap.add_argument("--workers", type=int, default=2)
    ap.add_argument("--events", type=Path)
    ap.add_argument("--rule", action="append", help="graph: print what is open about this rule")
    ap.add_argument("--person")
    ap.add_argument("--purpose", choices=("handle", "audit"), default="handle")
    ap.add_argument("--case")
    ap.add_argument("--question")
    args = ap.parse_args(argv)
    return MODES[args.mode](args)


if __name__ == "__main__":
    sys.exit(main())
