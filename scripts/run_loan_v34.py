"""BPIC2017 v3.4 technical review, masked retrieval and controlled evidence acquisition."""

import argparse
import json
import sys
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.loan_v3 import adjudication, common, experiment, queue
from src.loan_v34 import (
    READ_BUDGET,
    VERSION,
    acquisition,
    limits,
    release,
    study,
    workflow,
)
from src.loan_v34.evidence import normalize


def read_answers(path):
    """Reject duplicate JSON keys and retain exact decimal score text."""

    def unique(pairs):
        obj = dict(pairs)
        if len(obj) != len(pairs):
            raise ValueError("Repeated JSON field")
        for field, value in obj.items():
            if isinstance(value, Decimal):
                if field != "score" or not value.is_finite():
                    raise ValueError("Unexpected decimal in submitted evidence")
                obj[field] = str(value)
        return obj

    return json.loads(
        path.read_text(encoding="utf8"),
        parse_float=Decimal,
        parse_constant=Decimal,
        object_pairs_hook=unique,
    )


def step(args):
    item = common.read(args.query)
    if item["uid"] != common.key("query", item["events"]):
        raise ValueError("Query content differs")
    responses = (
        read_answers(args.answers)
        if args.answers
        else {"uid": item["uid"], "answers": []}
    )
    if responses["uid"] != item["uid"]:
        raise ValueError("Wrong review scope")
    alternatives = args.alternatives or args.require_crosscheck
    costs = read_answers(args.costs) if args.costs else None
    if args.costs and not isinstance(costs, dict):
        raise ValueError("Expected a cost map")
    result = acquisition.session(
        [normalize(e) for e in item["events"]],
        responses["answers"],
        args.budget,
        "manual",
        alternatives=alternatives,
        require_crosscheck=args.require_crosscheck,
        costs=costs,
        model=args.model,
        seed=args.allocation_seed,
    )
    result.update(
        uid=item["uid"],
        scope="mandatory cross-check"
        if args.require_crosscheck
        else "local technical evidence",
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
    subs.add_parser(
        "limits", help="Exact bounds on synthetic panels only"
    ).set_defaults(handler=lambda args: limits.report())
    p = subs.add_parser("workflow")
    p.add_argument("--events", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.set_defaults(handler=workflow.workflow)
    p = subs.add_parser("review-step")
    p.add_argument("--query", type=Path, required=True)
    p.add_argument("--answers", type=Path)
    p.add_argument("--budget", type=int, default=READ_BUDGET)
    p.add_argument(
        "--alternatives",
        action="store_true",
        help="Allow a transaction bridge and signed offer for missing identity",
    )
    p.add_argument(
        "--require-crosscheck",
        action="store_true",
        help="Require receipt and bridge plus signed offer",
    )
    p.add_argument(
        "--costs", type=Path, help="JSON map of action to positive integer cost"
    )
    p.add_argument("--out", type=Path)
    p.set_defaults(handler=step)
    p.add_argument(
        "--model",
        choices=("symmetric", "independent"),
        help="Opt-in synthetic minimax trial only",
    )
    p.add_argument("--allocation-seed")
    queue.register(subs)
    subs.choices["queue"].add_argument("--events", type=Path, required=True)
    p = subs.add_parser(
        "human-prepare", help="Prepare time-limited raw and assisted packets"
    )
    p.add_argument("--queue", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--reviewers", nargs="+", required=True)
    p.add_argument("--references", nargs=2, required=True)
    p.add_argument("--adjudicator", required=True)
    p.add_argument("--budget-seconds", type=int, default=1800)
    p.add_argument("--seed", default=VERSION)
    p.add_argument("--baseline", choices=("raw",), default="raw")
    p.add_argument("--cohort", choices=("natural", "challenge"), default="natural")
    for command in (
        "human-adjudicate",
        "human-seal",
        "human-reveal",
        "human-score",
        "human-finalize",
    ):
        p = subs.add_parser(command)
        p.add_argument("--study", type=Path, required=True)
        p.add_argument("--design-sha256", required=True)
        if command in ("human-reveal", "human-score", "human-finalize"):
            p.add_argument("--gold-sha256", required=True)
        if command == "human-finalize":
            p.add_argument("--provisional", type=Path, required=True)
            p.add_argument("--provisional-sha256", required=True)
            p.add_argument("--review-answers-sha256", required=True)
        if command in ("human-score", "human-finalize"):
            p.add_argument("--allocation-sha256", required=True)
            p.add_argument("--out", type=Path, required=True)
    adjudication.register(subs)
    for name, handler in {
        "queue": workflow.build_queue,
        "recheck": workflow.recheck,
        "human-prepare": study.prepare,
        "human-adjudicate": study.adjudicate,
        "human-seal": study.seal,
        "human-reveal": study.reveal,
        "human-score": study.score,
        "human-finalize": study.finalize,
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
        AttributeError,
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
