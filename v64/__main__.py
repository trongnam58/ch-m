"""Offline demo. New text stays local. A public benchmark ID can replay an archived hint."""
from argparse import ArgumentParser
from dataclasses import asdict
import json
from pathlib import Path

from v63.engine import roots
from v63.policy import present
from .live import DEST, texts, check
from .parser import answer, compose, normalize


def main():
    p = ArgumentParser()
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--question")
    g.add_argument("--text")
    p.add_argument("--dest",type=Path,default=DEST)
    args = p.parse_args()
    hint = None
    if args.question:
        if args.question not in texts("policy"):
            p.error("Unknown public question ID")
        text = texts("policy")[args.question]
        hint = check("policy",json.loads((args.dest/"policy.json").read_bytes()))[args.question]
    else:
        text = args.text
    analysis = compose(text,hint)
    result = answer(text,hint)
    print(json.dumps(dict(text=text,roots=roots(normalize(text)),proposed=hint,
                          **asdict(analysis),proof=asdict(result),response=present(result)),
                     ensure_ascii=False,indent=2))


if __name__=="__main__":
    main()
