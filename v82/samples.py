"""Hand-built conformance fixtures. No source data or real identifiers."""

from datetime import UTC, datetime, timedelta


def row(eid, activity, minute, owner=None, **fields):
    stamp = datetime(2020, 1, 1, tzinfo=UTC) + timedelta(minutes=minute)
    return {
        "case:concept:name": "SYNTHETIC",
        "concept:name": activity,
        "EventID": eid,
        "OfferID": owner,
        "time:timestamp": stamp.isoformat(),
        "lifecycle:transition": "complete",
        **fields,
    }


def fixture():
    return [
        row("app", "A_Create Application", 0, **{"case:RequestedAmount": 100}),
        row(
            "o", "O_Create Offer", 1, MonthlyCost=10, OfferedAmount=100, CreditScore=50
        ),
        row("c", "O_Created", 2, "o"),
        row("s", "O_Sent (mail and online)", 3, "o"),
        row("call", "W_Call after offers", 4),
        row("confirm", "A_Validating", 5),
        row("accept", "O_Accepted", 6, "o"),
        row("pending", "A_Pending", 7),
        row("cancel", "O_Cancelled", 8, "o"),
        row("end", "A_Cancelled", 9),
    ]


def challenges(code):
    from .workflow import NO, UNK, YES

    rows = fixture()
    yield rows, YES
    if code == "R12":
        yield [e for e in rows if e["EventID"] != "call"], NO
    elif code == "R17":
        yield [dict(e, CreditScore=0) if e["EventID"] == "o" else e for e in rows], UNK
    elif code == "R21":
        yield (
            rows + [row("o2", "O_Create Offer", 10, MonthlyCost=0, OfferedAmount=50)],
            NO,
        )
    else:
        yield [e for e in rows if e["EventID"] != "s"], NO


def smoke():
    from .matched import compare
    from .workflow import bounded

    rows = fixture()
    observed = compare(rows)
    if observed["kg"] != observed["sql"] or len(observed["kg"]) != 8:
        raise ValueError("Expected eight matched controls")
    total = 0
    for code in observed["kg"]:
        for data, expected in challenges(code):
            pair = compare(data)
            if pair["kg"] != pair["sql"] or pair["kg"][code]["state"] != expected:
                raise ValueError("Counterexample failed for " + code)
            total += 1
    rows.append(row("b", "O_Create Offer", 1.5))
    example = bounded(
        rows, [("s", "OfferID", ["o", "b"])], lambda xs: compare(xs)["kg"]
    )
    if example["rules"]["R05"]["consensus"] != "UNKNOWN":
        raise ValueError("Ambiguity resolved without a witness")
    return {
        "status": "PASS",
        "dataset": "synthetic",
        "checks": total,
        "R05": example["rules"]["R05"],
        "legal_verdict": None,
    }
