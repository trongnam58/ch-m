"""BPIC2017 v3.1 technical review, masked retrieval and controlled evidence acquisition."""

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.loan_v3 import adjudication, common, experiment, human, queue
from src.loan_v31 import acquisition, release, study, workflow
from src.loan_v31.evidence import normalize


def step(args):
    item = common.read(args.query)
    if item["uid"] != common.key("query", item["events"]):
        raise ValueError("Query content differs")
    responses = (
        common.read(args.answers)
        if args.answers
        else {"uid": item["uid"], "answers": []}
    )
    if responses["uid"] != item["uid"]:
        raise ValueError("Wrong review scope")
    result = acquisition.session(
        [normalize(e) for e in item["events"]],
        responses["answers"],
        args.budget,
        "manual",
        alternatives=args.alternatives,
    )
    result.update(
        uid=item["uid"],
        scope="simulated technical review",
        available=acquisition.menu(item["events"], args.alternatives),
    )
    if args.out:
        common.dump(args.out, result)
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    subs = parser.add_subparsers(dest="command", required=True)
    for name in ("prepare", "run", "verify", "preflight"):
        p = subs.add_parser(name)
        p.add_argument("--root", type=Path, default=release.BASE)
        p.add_argument("--encoder", type=Path, default=experiment.DEFAULT_ENCODER)
        if name != "preflight":
            p.add_argument("--split", choices=["dev", "heldout_test"], default="dev")
            p.add_argument("--events", type=Path)
            p.add_argument("--exclude-protocol", type=Path, action="append", default=[])
        else:
            p.set_defaults(split="dev", events=None, exclude_protocol=[])
        p.set_defaults(handler=release.execute)
    p = subs.add_parser("workflow")
    p.add_argument("--events", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.set_defaults(handler=workflow.workflow)
    p = subs.add_parser("review-step")
    p.add_argument("--query", type=Path, required=True)
    p.add_argument("--answers", type=Path)
    p.add_argument("--budget", type=int, default=2)
    p.add_argument(
        "--alternatives",
        action="store_true",
        help="Allow a transaction bridge and signed offer for missing identity",
    )
    p.add_argument("--out", type=Path)
    p.set_defaults(handler=step)
    queue.register(subs)
    human.register(subs)
    adjudication.register(subs)
    for name, handler in {
        "queue": workflow.build_queue,
        "recheck": workflow.recheck,
        "human-prepare": study.prepare,
        "human-adjudicate": study.adjudicate,
        "human-seal": study.seal,
        "human-score": study.score,
    }.items():
        subs.choices[name].set_defaults(handler=handler)
    for sub in subs.choices.values():
        sub.add_argument("--lock-sha256")
    args = parser.parse_args(argv)
    try:
        if args.handler is not release.execute:
            release.check(args.lock_sha256)
        result = args.handler(args)
        if result is not None:
            print(common.encode(result))
        return 0
    except (
        ValueError,
        KeyError,
        TypeError,
        OSError,
        RuntimeError,
        ImportError,
        IndexError,
        OverflowError,
    ) as error:
        print(
            common.encode(
                {"status": "FAIL", "command": args.command, "error": str(error)}
            ),
            file=sys.stderr,
        )
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
