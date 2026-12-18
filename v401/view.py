"""Offline coordinator view. Never included in blind reference packets."""

from src.loan_v3 import common as c
from v38 import model as m
from v40 import provenance, study

from . import CODES, HOME


def page(logs, result):
    traces = {}
    for cid, rows in logs.items():
        traces[cid] = []
        for row in rows:
            e = m.parse(row["_position"], row)
            attrs = [
                f"{k} = {v}"
                for k in study.FIELDS
                if (v := provenance.value(row.get(k))) is not None
            ]
            traces[cid].append(
                [
                    e.pos,
                    provenance.value(e.raw()[m.wf.TIME]),
                    e.act,
                    e.life,
                    e.eid,
                    e.owner,
                    " · ".join(attrs),
                ]
            )
    payload = c.encode(
        {
            "traces": traces,
            "records": result["records.jsonl"],
            "queue": result["review.jsonl"],
            "questions": {k: study.QUESTIONS[k] for k in CODES},
            "missing": len(result["summary.json"]["missing_case_hashes"]),
        }
    ).replace("<", "\\u003c")
    return (
        (HOME / "review.html")
        .read_text(encoding="utf8")
        .replace("__PAYLOAD__", payload)
        .encode()
    )
