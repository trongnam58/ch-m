import pandas as pd
import pytest

from lawkg import readings as r
from v90.core.graph import ACT, LIFE, TIME

from .replies import NORMS

SENT, ONLINE, BACK, YES = ("O_Sent (mail and online)", "O_Sent (online only)", "O_Returned", "O_Accepted")


def option(*acts, gap=""):
    return {"activities": list(acts), "gap": gap}


def links(name, *events):
    return {f"{name}.E{i}": {"options": o, "missing": ""} for i, o in enumerate(events, 1)}


def order(earlier, later):
    return r.Reading("x", r.ORDER, earlier, later, None, ())


def log(*steps):
    """(activity, day, offer)"""
    t = pd.Timestamp("2016-01-01", tz="UTC")
    return [
        {ACT: a, LIFE: "complete", TIME: t + pd.Timedelta(days=d), "OfferID": o, "EventID": f"e{i}"}
        for i, (a, d, o) in enumerate(steps)
    ]


def test_every_combination_of_options_is_a_reading():
    events = links("N", [option("W_Validate application")], [option(BACK), option(YES), option(BACK, YES)])
    built = r.build("N", NORMS["Art8(1)"], events)
    assert [x.later for x in built] == [(BACK,), (YES,), (YES, BACK)]
    assert len({x.id for x in built}) == 3


def test_an_event_without_a_trace_gives_no_reading():
    assert r.build("N", NORMS["Art11(1)"], links("N", [], [])) == []


def test_one_activity_is_never_both_events():
    assert r.build("N", NORMS["Art8(1)"], links("N", [option(YES)], [option(YES)])) == []


def test_a_vague_time_word_leaves_the_order_checkable():
    norm = NORMS["Art8(1)"] | {"limit": "In good time"}
    assert r.unsupported(norm) is None
    built = r.build("N", norm, links("N", [option(SENT)], [option(YES)]))
    assert [(x.kind, x.days) for x in built] == [(r.ORDER, None)]


@pytest.mark.parametrize("limit", ["30 calendar days", "In good time, 30 days", "a fortnight"])
def test_an_order_with_a_real_deadline_is_still_refused(limit):
    assert r.unsupported(NORMS["Art8(1)"] | {"limit": limit})


def test_order_is_judged_inside_one_offer():
    rule = order(((SENT, ONLINE),), (YES,))
    assert r.verdict(rule, log((SENT, 0, "a"), (YES, 1, "a"))) == r.MET
    assert r.verdict(rule, log((ONLINE, 0, "a"), (YES, 1, "a"))) == r.MET
    assert r.verdict(rule, log((SENT, 0, "a"), (YES, 1, "b"))) == r.BROKEN
    assert r.verdict(rule, log((SENT, 0, "a"))) == r.UNUSED


def test_the_same_instant_is_not_before():
    assert r.verdict(order(((SENT,),), (YES,)), log((SENT, 0, "a"), (YES, 0, "a"))) == r.BROKEN


def test_an_unfinished_activity_does_not_count():
    rows = log(("W_Validate application", 0, None), (YES, 1, "a"))
    rows[0] = rows[0] | {LIFE: "ate_abort"}
    assert r.verdict(order((("W_Validate application",),), (YES,)), rows) == r.BROKEN


@pytest.mark.parametrize("day, want", [(14, r.INSIDE), (15, r.OUTSIDE)])
def test_a_window_counts_calendar_days_from_the_last_start(day, want):
    rule = r.Reading("x", r.WINDOW, ((SENT,), (YES,)), ("A_Cancelled",), 14, ())
    rows = log((SENT, -30, "a"), (YES, 0, "a"), ("A_Cancelled", day, None))
    assert r.verdict(rule, rows) == want


def test_a_right_is_never_violated():
    events = links("N", [option(YES)], [option(SENT)], [option("A_Cancelled")])
    (rule,) = r.build("N", NORMS["Art14(1)"], events)
    assert rule.days == 14
    assert r.BROKEN not in {want for want, _ in r.examples(rule)}
    assert r.failures(rule) == []


def test_examples_catch_a_wrong_compiler(monkeypatch):
    rule = order(((SENT,),), (YES,))
    assert r.failures(rule) == []
    monkeypatch.setattr(r, "_judge", lambda *_: {r.MET})
    assert r.failures(rule)


def test_readings_must_agree():
    assert r.together([r.MET, r.MET]) == r.MET
    assert r.together([r.MET, r.BROKEN]) == r.DEPENDS


def test_a_staff_activity_does_not_mix_the_offers():
    rule = order((("W_Validate application",), (BACK,)), (YES,))
    check = ("W_Validate application", 0, None)
    assert r.verdict(rule, log(check, (BACK, 1, "a"), (YES, 2, "b"))) == r.BROKEN
    assert r.verdict(rule, log(check, (BACK, 1, "a"), (YES, 2, "a"))) == r.MET


def test_events_that_share_an_activity_still_have_valid_counterexamples():
    assert r.failures(order(((YES, BACK), (BACK,)), ("A_Pending",))) == []
    window = r.Reading("x", r.WINDOW, ((YES, BACK), (BACK,)), ("A_Cancelled",), 14, ())
    assert r.failures(window) == []


SHAPES = [
    order(((SENT, ONLINE),), (BACK, YES)),
    r.Reading("x", r.WINDOW, ((SENT, ONLINE), (YES,)), ("A_Cancelled", "A_Denied"), 14, ()),
]


@pytest.mark.parametrize(
    "old, new, caught_by",
    [
        ("r[TIME] < row[TIME]", "r[TIME] <= row[TIME]", (0, 1)),
        ("r[ACT] in g)", "r[ACT] == g[0])", (0, 1)),
        ("not in reading.later", "!= reading.later[0]", (0, 1)),
        ("- max(", "- min(", (1,)),
        ("if reading.by_offer", "if False", (0,)),
    ],
)
def test_each_way_to_compile_a_rule_wrongly_is_caught(monkeypatch, old, new, caught_by):
    import inspect

    assert [r.failures(s) for s in SHAPES] == [[], []]
    source = "".join(inspect.getsource(f) for f in (r._judge, r.verdict))
    assert old in source
    space = dict(vars(r))
    exec(source.replace(old, new), space)  # noqa: S102 - our own source with one change
    monkeypatch.setattr(r, "verdict", space["verdict"])
    for i in caught_by:
        assert r.failures(SHAPES[i])


def test_a_conditional_norm_never_gives_a_plain_verdict():
    norm = NORMS["Art8(1)"] | {"condition": "if the parties agree"}
    (rule,) = r.build("N", norm, links("N", [option(SENT)], [option(YES)]))
    bad = log((YES, 1, "a"))
    assert r.verdict(rule, bad) == r.BROKEN
    assert r.stated(rule, bad) == r.BROKEN + r.IF_APPLIES
    assert r.stated(rule, log((SENT, 0, "a"))) == r.UNUSED  # nothing to judge, so no condition to add
    assert r.failures(rule) == []
    (plain,) = r.build("N", NORMS["Art8(1)"], links("N", [option(SENT)], [option(YES)]))
    assert r.stated(plain, bad) == r.BROKEN


def test_a_sentence_that_only_says_what_counts_as_done_gives_no_check():
    assert r.unsupported(NORMS["Art8(1)"] | {"modality": "deeming"})
