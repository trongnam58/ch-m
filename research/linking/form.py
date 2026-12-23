"""Build the page on which a reader says which log activities record an event of the law.

python -m research.linking.form [--out DIR]

The events are phrases of Directive 2008/48/EC, the activities are those of the public log with
the organiser's own explanation. The page shows no rule, no draft of a model and no case.
"""

import argparse
import json
from collections.abc import Mapping, Sequence
from functools import cache
from pathlib import Path

from lawkg import source
from v90.core.graph import key
from v90.output import ROOT

HOME = Path(__file__).parent
OUT = ROOT / "results" / "loan" / "linking"
NOTHING = "none"


@cache
def items() -> dict:
    return json.loads((HOME / "items.json").read_text(encoding="utf-8"))


def faults(data: Mapping) -> list[str]:
    out = [
        f"{e['id']}: not in {e['clause']}"
        for e in data["events"]
        if e["words"] not in source.clause(e["clause"]).text
    ]
    if set(data["activities"]) != set(source.activities()):
        out.append("the activities are not those of the log")
    return out


def page() -> dict:
    """The events stand in a fixed mixed order, so neighbours do not hint at each other."""
    data = items()
    events = [
        e | {"law": source.clause(e["clause"]).text}
        for e in sorted(data["events"], key=lambda e: key("linking-1", e["id"]))
    ]
    shown = {"events": events, "activities": data["activities"], "nothing": NOTHING}
    return {"form": key(shown)[:12], **shown}


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--out", type=Path, default=OUT)
    args = parser.parse_args(argv)
    if found := faults(items()):
        raise SystemExit("\n".join(found))
    data = page()
    args.out.mkdir(parents=True, exist_ok=True)
    text = json.dumps(data, ensure_ascii=False).replace("<", "\\u003c")
    html = (HOME / "page.html").read_text(encoding="utf-8").replace("__DATA__", text)
    (args.out / "Phieu-noi-su-kien.html").write_text(html, encoding="utf-8", newline="\n")
    print(f"Phiếu {data['form']}, {len(data['events'])} sự kiện: {args.out / 'Phieu-noi-su-kien.html'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
