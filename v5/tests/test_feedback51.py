"""Reviewer binding and decimal integrity, with synthetic evidence only."""

import json
import shutil
import subprocess
from decimal import Decimal
from pathlib import Path

import pytest

from v5.feedback import bind_fact, bind_reply, normalize_fact, validate_reply

SOURCE = "a" * 64
ISSUER = "REG-7"
FACT = {
    "case": "Example",
    "event": "o1",
    "field": "CreditScore",
    "value": 420.0,
    "document": "d1",
}
FORM = {**FACT, "revision": "b" * 64, "reviewer": "P007"}


def test_bound_review_survives_browser_number_formatting():
    r = bind_reply(FORM, SOURCE, ISSUER, FACT)
    assert (
        len(r) == 9
        and r["issuer"] == ISSUER
        and r["commitment"] == bind_fact(SOURCE, ISSUER, FACT)
    )
    parsed = validate_reply(r | {"value": 420}, SOURCE, ISSUER, FACT)
    assert parsed == r and type(parsed["value"]) is int
    assert r["commitment"] == bind_fact(
        SOURCE, ISSUER, FACT | {"value": Decimal("4.20E+2")}
    )


@pytest.mark.parametrize(
    "context", ["source", "issuer", "document", "event", "field", "value", "case"]
)
def test_binding_cannot_cross_contexts(context):
    r = bind_reply(FORM, SOURCE, ISSUER, FACT)
    f = FACT.copy()
    if context in f:
        v = {"value": 421, "field": "MonthlyCost"}.get(context, "other")
        r[context] = f[context] = v
    with pytest.raises(ValueError):
        validate_reply(
            r,
            SOURCE if context != "source" else "c" * 64,
            ISSUER if context != "issuer" else "REG-8",
            f,
        )


@pytest.mark.parametrize(
    "change",
    [
        {"issuer": "wrong"},
        {"commitment": "wrong"},
        {"value": True},
        {"reviewer": "auto"},
        {"reviewer": "  "},
        {"document": "d2"},
        {"event": "missing"},
        {"status": "pending"},
        {"commitment": "đổi"},
        {"extra": True},
    ],
)
def test_tampered_submission_rejected(change):
    reply = bind_reply(FORM, SOURCE, ISSUER, FACT) | change
    with pytest.raises(ValueError):
        validate_reply(reply, SOURCE, ISSUER, FACT)


def test_unbound_and_pending_submissions_are_requests_only():
    with pytest.raises(ValueError):
        validate_reply(FORM, SOURCE, ISSUER, FACT)
    with pytest.raises(ValueError):
        validate_reply(FORM | {"status": "pending"}, SOURCE, ISSUER, FACT)
    with pytest.raises(ValueError):
        bind_reply(FORM | {"value": 419}, SOURCE, ISSUER, FACT)


@pytest.mark.parametrize(
    "value",
    [
        True,
        Decimal("1.0000000000000001"),
        Decimal("1E-990"),
        Decimal("Infinity"),
        2**53,
        Decimal("1E+300"),
        float("nan"),
        "4.50",
        None,
    ],
)
def test_unsafe_decimal_or_wrong_type_rejected(value):
    with pytest.raises(ValueError):
        normalize_fact(FACT | {"field": "MonthlyCost", "value": value})


def test_exact_decimal_roundtrip_and_typed_selection():
    f = FACT | {"field": "MonthlyCost", "value": Decimal("403.1200")}
    assert normalize_fact(f)["value"] == 403.12
    assert normalize_fact(f | {"value": Decimal("1.123")})["value"] == 1.123
    assert normalize_fact(f | {"field": "Selected", "value": False})["value"] is False
    with pytest.raises(ValueError):
        normalize_fact(f | {"field": "Selected", "value": 0})


@pytest.mark.parametrize("k", ["case", "event", "document", "value"])
def test_null_like_identifiers_are_rejected(k):
    fact = FACT | {"field": "OfferID", "value": "o1"}
    with pytest.raises(ValueError):
        normalize_fact(fact | {k: "<NA>"})


def test_bound_form_can_generate_an_accepted_reply(tmp_path):
    node = shutil.which("node")
    if not node:
        pytest.skip("Node required for offline UI test")
    from v5.__main__ import export
    from v5.pipeline import run

    from .test_edges import graph
    from .test_loop import case, fact, registry

    g = graph(case())
    f = fact(g, "CreditScore", 420.0, "o1", "manual")
    reg = registry(g, f)
    record = run(g, rank=None, register=reg)
    pending = next(m for m in record["missing"] if m["field"] == "CreditScore")
    assert pending["binding"]["commitment"] == bind_fact(g.source, reg.issuer, f)
    export(tmp_path, [record])
    output = tmp_path / "out.json"
    subprocess.run(
        [
            node,
            Path(__file__).with_name("review_check.cjs"),
            tmp_path / "review.html",
            output,
        ],
        check=True,
        timeout=20,
    )
    reply = json.loads(output.read_bytes())
    updated = run(g, rank=None, register=reg, feedback=reply)
    assert updated["history"][0]["reviewer"] == "P007"
    assert updated["rules"]["R17"]["observed"] == "SATISFIED"
