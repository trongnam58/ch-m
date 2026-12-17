"""Publish trace evidence next to the six-obligation technical review."""

import json
from argparse import Namespace
from contextlib import redirect_stdout
from io import StringIO
from itertools import zip_longest

from src.loan_v3 import common
from src.loan_v32.storage import fresh
from src.loan_v35 import workflow as expert

from . import PROTOCOL, VERSION, policy, release, screen

FILES = ("workflow.jsonl", "coverage.json", "components.json", "r12_review.jsonl")


def report(args):
    lock = release.check(args.lock_sha256)
    release.separate(args.out)
    audit = policy.audit(common.read(policy.KG))
    source = common.digest(args.events)
    frame = screen.load(args.events)
    common.check_sha(args.events, source)
    metadata = {
        "source": lock,
        "events": source,
        "version": VERSION,
        "study_protocol": common.key(PROTOCOL),
        "legal_graph": common.digest(policy.KG),
    }
    if args.command == "verify-screen":
        meta = common.verify(args.out, "control-panel-v36", FILES)
        if any(meta.get(k) != v for k, v in metadata.items()) or audit != common.read(
            args.out / "components.json"
        ):
            raise ValueError("Source, protocol or graph mismatch")

        def replay():
            with (
                (args.out / "workflow.jsonl").open(encoding="utf8") as stream,
                (args.out / "r12_review.jsonl").open(encoding="utf8") as queue,
            ):
                for expected, line in zip_longest(screen.rows(frame), stream):
                    if (
                        not line
                        or not expected
                        or common.encode(json.loads(line)) != common.encode(expected)
                    ):
                        raise ValueError("Workflow evidence replay differs")
                    review = screen.referral(expected)
                    if review is not None and common.encode(review) != next(
                        queue, ""
                    ).rstrip("\n"):
                        raise ValueError("Review request differs from replay")
                    yield expected
                if next(queue, None) is not None:
                    raise ValueError("Unexpected review request")

        counts = screen.summary(replay())
        if common.encode(counts) != common.encode(
            common.read(args.out / "coverage.json")
        ):
            raise ValueError("Coverage differs from replay")
    else:
        with fresh(args.out) as dest:
            panel = dest
            if args.command == "workflow":
                panel = dest / "screen"
                panel.mkdir()
                with redirect_stdout(StringIO()):
                    expert.workflow(
                        Namespace(events=args.events, out=dest / "technical")
                    )
                common.check_sha(args.events, source)
            with (
                (panel / "workflow.jsonl").open(
                    "x", encoding="utf8", newline="\n"
                ) as output,
                (panel / "r12_review.jsonl").open(
                    "x", encoding="utf8", newline="\n"
                ) as queue,
            ):

                def writing():
                    for row in screen.rows(frame):
                        output.write(common.encode(row) + "\n")
                        review = screen.referral(row)
                        if review is not None:
                            queue.write(common.encode(review) + "\n")
                        yield row

                counts = screen.summary(writing())
            common.dump(panel / "coverage.json", counts)
            common.dump(panel / "components.json", audit)
            common.seal(panel, "control-panel-v36", **metadata)
    return dict(
        status="PASS",
        command=args.command,
        out=str(args.out),
        r12=counts["r12"],
        applications=counts["applications"],
        legal_accuracy="not assessed",
        **metadata,
    )
