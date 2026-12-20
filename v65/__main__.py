"""Show public predictions or parse a local question without network access."""
import argparse
from dataclasses import asdict
import json
from pathlib import Path

from . import DEST
from .intent import decide
from .routing import build, inputs, read, labels


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--dest",type=Path,default=DEST)
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--question")
    g.add_argument("--text")
    args = p.parse_args()
    if args.text is not None:
        obj = asdict(decide(args.text))
    else:
        q = args.question
        if q not in inputs():
            p.error("Invalid ID")
        _,s = build(read(args.dest/"case.json"))
        obj = dict(text=inputs()[q],v64=s["v64-"+q],v65=s["v65-"+q],target=labels()[q][1])
    print(json.dumps(obj,ensure_ascii=False,indent=2))


if __name__=="__main__":
    main()
