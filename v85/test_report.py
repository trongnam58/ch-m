"""Check ordering across JSON persistence, using only artificial counts."""

import json

from .report import render


def test_reloading_metrics_keeps_rendering_stable():
    point = {
        "f1": 0.5,
        "precision": 0.5,
        "recall": 0.5,
        "decisions": 4,
        "coverage": 0.5,
        "wrong": 1,
        "selective_risk": 0.25,
        "false_compliance": 1,
    }
    arms = (
        "github",
        "github_lifecycle",
        "sql_object",
        "screen",
        "kg_trace",
        "hybrid",
        "decision",
    )
    block = {
        "determinate": 8,
        "methods": dict.fromkeys(arms, point),
        "screen_minus_lifecycle": {"delta": 0.01, "ci95": [0.0, 0.02]},
    }
    report = {
        "queue": {
            "cases": 1,
            "review_pairs": 2,
            "raw_requests": 3,
            "grouped_requests": 2,
            "source_batches": 1,
        },
        "api": {"completed": 0},
        "routing": {},
        "controls": dict.fromkeys(("clean", "common", "extended"), block),
        "shadow_only": {
            key: {"trace": point, "B5_neural": point} for key in ("clean", "common")
        },
        "methods": dict.fromkeys(
            ("B6_grouped", "B7_direct", "B8_verified", "shadow_agreement"), None
        ),
        "sources": {},
        "rank": {},
        "ties": {"slots": 1, "draws": 5, "methods": {}},
        "lookup_budget": {},
        "counterfactual_only": {
            key: {"additional_if_confirmed": 1, "of_eligible": 2}
            for key in ("scope_only", "link_only", "both")
        },
        "dev_manifest": "fixture",
    }
    assert render(report) == render(json.loads(json.dumps(report, sort_keys=True)))
