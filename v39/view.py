"""Self-contained read-only case viewer, never distributed as a blinded study form."""

from src.loan_v3 import common as c
from v38 import model as m

from . import HOME


def page(logs, result):
    traces = {}
    for cid, rows in logs.items():
        traces[cid] = []
        for row in rows:
            e = m.parse(row["_position"], row)
            ts = e.raw()[m.wf.TIME]
            traces[cid].append(
                [
                    e.pos,
                    None if e.time is None else ts.isoformat(),
                    e.act,
                    e.life,
                    e.eid,
                    e.owner,
                ]
            )
    payload = c.encode(
        {
            "traces": traces,
            "records": result["records.jsonl"],
            "queue": result["review.jsonl"],
        }
    ).replace("<", "\\u003c")
    return (
        (HOME / "review.html")
        .read_text(encoding="utf8")
        .replace("__PAYLOAD__", payload)
        .encode()
    )
