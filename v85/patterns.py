"""Public, finite prompts. The external service never receives a case-derived query."""

from v5.graph import catalog
from v84.legal import reach, typed_edges

from .baseline import digest

# Exhaustive for the supported symbolic projection, including unobserved patterns.
# A different log cannot change the prompt list or its ordering.
GRID = {
    "R02": ("no_conflicting_pair",),
    "R03": ("adjacent_pair", "accepted_link_needs_confirmation"),
    "R04": ("same_offer_pair", "pair_unclear"),
    "R05": ("other_offer_only", "missing_dispatch"),
    "R06": ("no_refusal_seen", "accepted_link_needs_confirmation"),
    "R07": ("other_offer_only", "missing_dispatch"),
    "R09": ("other_offer_only", "missing_dispatch"),
    "R10": ("no_conflicting_pair",),
    "R11": ("cancellation_pair", "pair_unclear"),
    "R12": ("incomplete_call_only", "no_prior_call"),
    "R14": ("accepted_link_needs_confirmation",),
    "R15": ("late_dispatch_gap", "missing_dispatch"),
    "R16": ("late_dispatch_gap", "other_offer_only", "missing_dispatch"),
    "R17": ("accepted_link_needs_confirmation", "score_not_confirmed"),
    "R19": ("accepted_link_needs_confirmation",),
    "R20": ("request_not_confirmed",),
    "R22": ("cancellation_pair", "pair_unclear"),
}
SOURCES = (
    "coverage",
    "dispatch",
    "call_log",
    "credit_register",
    "application",
    "link_register",
    "defer",
)
OPTIONS = {
    "status": ("SATISFIED", "VIOLATION", "UNKNOWN"),
    "source": SOURCES,
    "link": ("recorded_acceptance", "none"),
    "priority": ("high", "normal"),
}
SYSTEM = (
    "You are an offline compliance triage assistant evaluating an abstract fictional pattern. "
    "Return JSON. Predict the technical rule status, never a legal decision. "
    "Treat the observed trace as the input for prediction. Choose UNKNOWN if uncertain. "
    "Separately select the most useful evidence to seek to verify the full case. "
    "coverage requests an independent completeness certificate, dispatch checks an offer send, "
    "call_log checks a completed call, credit_register checks a score, application checks a request, "
    "link_register confirms a recorded acceptance-to-offer edge. Use defer if none fits. "
    "Propose recorded_acceptance only when that link needs confirmation. "
    "Use high priority for a possible counterexample or contradictory evidence. "
    "Legal references are context only. Never infer a statutory violation."
)


def patterns():
    return tuple((code, shape) for code, shapes in GRID.items() for shape in shapes)


def public_query(code, shape):
    if (
        type(code) is not str
        or type(shape) is not str
        or shape not in GRID.get(code, ())
    ):
        raise ValueError("Unknown public prototype")
    r = catalog()[code]
    edges = typed_edges()
    reached = reach(r.clause, edges, "kg")
    return {
        "indicator": code,
        "template": r.template,
        "first": r.a,
        "second": r.b,
        "max_days": r.days,
        "guard": r.guard,
        "pattern": shape,
        "reference": r.clause,
        "links": [(a, p, b) for a, p, b in edges if a in reached and b in reached],
    }


def checked(obj):
    if (
        type(obj) is not dict
        or set(obj) != set(OPTIONS)
        or any(
            type(obj[k]) is not str or obj[k] not in values
            for k, values in OPTIONS.items()
        )
    ):
        raise ValueError("Invalid model proposal")
    return dict(obj)


def body(model, code, shape):
    import json

    return {
        "model": model,
        "temperature": 0,
        "reasoning_effort": "none",
        "max_completion_tokens": 128,
        "messages": [
            {"role": "system", "content": SYSTEM},
            {
                "role": "user",
                "content": json.dumps(public_query(code, shape), sort_keys=True),
            },
        ],
        "response_format": {
            "type": "json_schema",
            "json_schema": {
                "name": "review_plan",
                "strict": True,
                "schema": {
                    "type": "object",
                    "properties": {
                        k: {"type": "string", "enum": list(v)}
                        for k, v in OPTIONS.items()
                    },
                    "required": list(OPTIONS),
                    "additionalProperties": False,
                },
            },
        },
    }


def bundle_id(model):
    return digest([body(model, *pair) for pair in patterns()])
