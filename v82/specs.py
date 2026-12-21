"""Ground a technical draft. Review can enable sandbox replay only."""

import json
import re
from hashlib import sha256

from .matched import compare
from .samples import challenges

SUPPORTED = frozenset(("R05", "R07", "R09", "R12", "R15", "R16", "R17", "R21"))


def digest(value):
    return sha256(
        json.dumps(
            value,
            sort_keys=True,
            ensure_ascii=False,
            allow_nan=False,
            separators=(",", ":"),
        ).encode()
    ).hexdigest()


def draft(code, *, proposal=None):
    """Reuse the reviewed catalog instead of guessing missing legal facts."""
    from v5.graph import catalog, clause_index
    from v55.mapping import describe

    rule = catalog()[code]
    info = describe()[code]
    text = clause_index()[rule.clause]["text"]
    span = [0, len(text)]
    if proposal is not None:
        if proposal["candidate_proxy"] != code or proposal["clause"] != rule.clause:
            raise ValueError("Unrelated suggestion")
        # Revalidate source and digest. Only the anchored span is imported.
        # No reviewer or approval is synthesized.
        from v5.graph import key
        from v81.assistant import graph_context, segments

        ctx = graph_context(rule.clause)
        part = proposal.get("part")
        spans = segments(text)
        if (
            type(part) != int
            or not 1 <= part <= len(spans)
            or ctx["text"] != text
            or proposal.get("span") != list(spans[part - 1])
            or proposal.get("quote") != text[slice(*spans[part - 1])]
            or proposal.get("source") != info["citation"]
            or proposal.get("executable") is not False
            or proposal.get("proxy_verified") is not False
            or proposal.get("legal_verdict") is not None
            or key({k: v for k, v in proposal.items() if k != "digest"})
            != proposal.get("digest")
        ):
            raise ValueError("Untrusted proposal")
        span = proposal["span"]
    scope = (
        "offer"
        if code in {"R04", "R05", "R07", "R09", "R16", "R18", "R21"}
        else (
            "application_with_offer_evidence"
            if code in {"R03", "R06", "R11", "R12", "R14", "R15", "R17", "R19", "R22"}
            else "application"
        )
    )
    body = {
        "version": "8.2",
        "proxy": code,
        "subject": scope,
        "clause": rule.clause,
        "source": info["citation"],
        "source_hash": digest(text),
        "span": span,
        "quote": text[slice(*span)],
        "references": info["references"],
        "quantifier": info["quantifier"],
        "observed": info["observed"],
        "evidence_gap": info["missing"],
        "template": rule.template,
        "activities": [x for x in (rule.a, rule.b) if x],
        "guard": list(rule.guard or []),
        "window_days": rule.days,
        "exceptions": "manual_review_required",
        "completeness": "observed_only",
        "executable": False,
        "legal_verdict": None,
    }
    return body | {"digest": digest(body)}


def compile_replay(spec, reviews, *, proposal=None):
    """Create an immutable sandbox plan for supported catalog entries only."""
    code = spec["proxy"]
    expected = draft(code, proposal=proposal)
    if digest(spec) != digest(expected) or code not in SUPPORTED:
        raise ValueError("Edited or unsupported mapping")
    if len(reviews) != 2:
        raise ValueError("Two independent reviews needed")
    for item in reviews:
        if (
            not re.fullmatch("P[0-9]{3,6}", item["reviewer"])
            or item.get("decision") != "accept"
            or item.get("digest") != spec["digest"]
            or any(
                item.get(k) is not True
                for k in ("scope_checked", "exceptions_checked", "evidence_checked")
            )
        ):
            raise ValueError("Review is incomplete")
    if reviews[0]["reviewer"] == reviews[1]["reviewer"]:
        raise ValueError("Repeated reviewer")
    for rows, state in challenges(code):
        results = compare(rows)
        if (
            results["kg"][code] != results["sql"][code]
            or results["kg"][code]["state"] != state
        ):
            raise ValueError("Counterexample invalidates mapping")
    return {
        "mode": "technical_replay_only",
        "rule": code,
        "spec_digest": spec["digest"],
        "reviews_digest": digest(reviews),
        "legal_verdict": None,
        "production_change": False,
    }
