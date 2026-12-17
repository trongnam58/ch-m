from itertools import permutations

import pandas as pd
import pytest

from src.kg import loan_workflow as wf
from src.loan_v3 import common, d4
from src.loan_v36 import controls, policy, screen


def event(name, minute=0, life="complete", **extra):
    return {
        wf.ACT: name,
        wf.CASE: "c",
        wf.TIME: f"2025-01-01T00:{minute:02}:00Z",
        d4.LIFE: life,
        **extra,
    }


@pytest.mark.parametrize(
    "tpl",
    [
        "Response",
        "Precedence",
        "Chain Response",
        "Chain Precedence",
        "Not Response",
        "Not Precedence",
    ],
)
def test_no_row_order_as_time(tpl):
    rule = wf.Rule("check", tpl, "A", "B")
    for events in permutations([event("A"), event("B")]):
        result = screen.evaluate(wf.Application(events), rule, "either")
        assert result["label"] == "BASELESS"
        assert result["reason"] == "TIME_TIE"


def test_adjacent_tie_bands_and_work_limit():
    rule = wf.Rule("c", "Chain Response", "A", "B")
    for first in permutations(["A", "C"]):
        for second in permutations(["B", "D"]):
            items = [event(a) for a in first] + [event(b, 1) for b in second]
            assert (
                screen.evaluate(wf.Application(items), rule, "either")["reason"]
                == "TIME_TIE"
            )
    many = [event("A"), *[event("B") for _ in range(6)]]
    assert (
        screen.evaluate(wf.Application(many), rule, "either")["reason"]
        == "TIME_TIE_LIMIT"
    )


def test_fixed_return_uses_only_unambiguous_visible_links():
    create = d4.record(d4.CREATE, event("x")[wf.TIME], "a", "x", "700")
    first = d4.record(d4.RETURN, event("x", 1)[wf.TIME], "b", "x")
    last = d4.record(d4.RETURN, event("x", 2)[wf.TIME], "c", None)
    anchor = d4.record(d4.ACCEPT, event("x", 3)[wf.TIME], "d", None)
    view = [create, first, anchor]
    assert controls.candidate(view) == "x"
    assert controls.candidate([first, anchor]) is None
    for problematic in [
        last,
        dict(last, time=None),
        dict(last, offer_id=" "),
        dict(last, offer_id="unknown"),
    ]:
        masked = [*view, problematic]
        row = {"uid": common.key("query", masked), "policies": {"fixed": {"cost": 1}}}
        assert controls.corrected(masked, row)["chosen_policy"] == "fixed"
        with pytest.raises(ValueError, match="Wrong masked"):
            controls.corrected(view, row)


def test_only_relevant_ties_matter():
    case = wf.Application([event("A"), event("other"), event("B", 1)])
    assert (
        screen.evaluate(case, wf.Rule("c", "Response", "A", "B"), "either")["label"]
        == "ENTAILED"
    )
    assert (
        screen.evaluate(case, wf.Rule("c", "Chain Response", "A", "B"), "either")[
            "label"
        ]
        == "BASELESS"
    )
    assert (
        screen.evaluate(case, wf.Rule("c", "Existence", "A", None), "either")["label"]
        == "ENTAILED"
    )
    same = wf.Application([event("A"), event("B"), event("B", 1)])
    assert (
        screen.evaluate(same, wf.Rule("c", "Response", "A", "B"), "either")["label"]
        == "ENTAILED"
    )


@pytest.mark.parametrize(
    ("state", "attempted", "finished"),
    [
        ("schedule", "CONTRADICTED", "CONTRADICTED"),
        ("start", "ENTAILED", "CONTRADICTED"),
        ("resume", "ENTAILED", "CONTRADICTED"),
        ("complete", "ENTAILED", "ENTAILED"),
        ("suspend", "CONTRADICTED", "CONTRADICTED"),
        ("ate_abort", "CONTRADICTED", "CONTRADICTED"),
        (None, "BASELESS", "BASELESS"),
        ("other", "BASELESS", "BASELESS"),
    ],
)
def test_call_strength_and_open_world(state, attempted, finished):
    frame = pd.DataFrame(
        [event("W_Call after offers", life=state), event("A_Validating", 1)]
    )
    result = next(r for r in screen.rows(frame) if r["rule_id"] == "R12")
    assert result[wf.CHANNELS[0]]["label"] == finished
    panel = result["call_evidence"]
    assert panel["any"]["label"] == "ENTAILED"
    assert panel["initiated"]["label"] == attempted
    assert panel["completed"]["label"] == finished
    assert all(p["open_world"] == "BASELESS" for p in panel.values())
    assert result["content"] == "REVIEW"


def test_call_order_and_no_activation():
    for a, b in [(0, 0), (1, 0)]:
        frame = pd.DataFrame(
            [event("W_Call after offers", a), event("A_Validating", b)]
        )
        row = next(r for r in screen.rows(frame) if r["rule_id"] == "R12")
        assert row[wf.CHANNELS[0]]["reason"] == ("TIME_TIE" if a == b else "VIOLATION")
    frame = pd.DataFrame([event("W_Call after offers", life=None)])
    row = next(r for r in screen.rows(frame) if r["rule_id"] == "R12")
    assert row[wf.CHANNELS[0]]["open_world"] == "NOT_ACTIVATED"


@pytest.mark.parametrize(
    ("value", "expected"),
    [(None, "BASELESS"), (0, "ENTAILED"), (1, "ENTAILED"), (2, "CONTRADICTED")],
)
def test_independent_oracle(value, expected):
    rule = wf.plans(wf.compile_catalog(), "evidence_probes")["fee"]
    events = [event(rule.a, EarlyRepaymentCompensationFee=value)]
    assert policy.reference(rule, events, True) == expected
    assert screen.evaluate(wf.Application(events), rule, "either")["label"] == expected


def test_deterministic_mentions_and_component_guard():
    assert policy.mentions("ab cd ef", ["cd ef", "ab cd"]) == {"ab cd"}
    kg = common.read(policy.KG)
    assert policy.audit(kg)["components"] == 15
    draft = common.read(common.ROOT / "configs/loan_components.json")[0]
    target = next(n for n in kg["policy"]["nodes"] if n["id"] == draft["clause"])
    target["props"]["text"] += " " + draft["quote"]
    with pytest.raises(ValueError, match="component"):
        policy.audit(kg)


def test_latest_band_does_not_fall_back_to_older_id():
    def row(t, owner):
        return {
            "time": event("x", t)[wf.TIME],
            "activity": d4.RETURN,
            "lifecycle": "complete",
            "offer_id": owner,
        }

    stop = controls.timestamp(row(4, None)["time"])
    old = row(1, "x")
    assert controls.latest_returns([old, row(2, None)], stop) == []
    assert controls.latest_returns([old, row(1, None)], stop) == []
    assert controls.latest_returns([old, row(1, "y")], stop) == []
    assert controls.latest_returns([old, row(4, None)], stop) == [old]
    assert controls.latest_returns([], stop) == []
    assert controls.latest_returns(
        [old, dict(row(2, None), lifecycle="start")], stop
    ) == [old]


def test_summary_keeps_inactive_separate_and_dual_channel():
    df = pd.DataFrame(
        [
            event("W_Call after offers", life="schedule"),
            event("A_Validating", 1),
            {**event("A_Concept"), wf.CASE: "z"},
        ]
    )
    rows = list(screen.rows(df))
    summary = screen.summary(rows)
    assert len(rows) == 44
    assert summary["applications"] == 2
    assert summary["r12"]["active"] == 1
    assert summary["r12"]["changed_vs_any"] == 1
    assert summary["r12"]["open_world"] == {"BASELESS": 1, "NOT_ACTIVATED": 1}
    assert summary["legal_accuracy"] == "not assessed"
