"""Replies written by hand to exercise the pipeline. They are not output of any model."""


def _norm(**kw):
    base = {"meaning": "m", "bearer": "creditor", "modality": "obligation", "kind": "order"}
    return base | {"limit": "", "condition": ""} | kw


ORDER8 = (
    "before the conclusion of the credit agreement, the creditor assesses the consumer's creditworthiness"
)
WINDOW14 = (
    "The consumer shall have a period of 14 calendar days in which to withdraw from the credit agreement "
    "without giving any reason. That period of withdrawal shall begin (a) either from the day of the "
    "conclusion of the credit agreement, or (b) from the day on which the consumer receives the "
    "contractual terms and conditions and information in accordance with Article 10"
)
NORMS = {
    "Art8(1)": _norm(
        quote="Member States shall ensure that, " + ORDER8,
        earlier=["the creditor assesses the consumer's creditworthiness"],
        later="the conclusion of the credit agreement",
    ),
    "Art11(1)": _norm(
        quote="Where applicable, the consumer shall be informed of any change in the borrowing rate, on paper "
        "or another durable medium, before the change enters into force",
        earlier=["the consumer shall be informed of any change in the borrowing rate"],
        later="the change enters into force",
        bearer="unstated",
        condition="Where applicable",
    ),
    "Art14(1)": _norm(
        quote=WINDOW14,
        bearer="consumer",
        modality="right",
        kind="window",
        earlier=[
            "the conclusion of the credit agreement",
            "the consumer receives the contractual terms and conditions",
        ],
        later="withdraw from the credit agreement",
        limit="14 calendar days",
    ),
}
