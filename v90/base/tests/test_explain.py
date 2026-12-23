"""The text says what the facts say; the checker catches everything else."""

import random

import pytest

from v90.core.graph import catalog

from .. import ask, explain, gate
from ..judge import Finding

NAMES = sorted({a for r in catalog().values() for a in (r.a, r.b) if a}) + ["VT1", "VT2"]
CLUES = (0,) * 13


def finding(tier="REFUTED", **sets):
    parts = {k: frozenset(sets.get(k, ())) for k in ("hidden", "doubted", "open")}
    return Finding("R07", "VIOLATION", tier, *parts.values(), CLUES, 0)


LIMITED = finding(
    hidden={"complete:O_Created", "complete:offer"},
    doubted={"timed:O_Accepted"},
    open={"complete:*", "valued:O_Create Offer.CreditScore", "semantics:P-R17-LR"},
)
SOUND = finding("CONDITIONAL_CHECKED")
EVENTS = {"O_Accepted": [12], "O_Sent (mail and online)": [6, 8]}
CASES = [
    (LIMITED, (gate.OPEN, "UNKNOWN", None)),
    (LIMITED, (gate.LEANING, "VIOLATION", 0.916)),
    (LIMITED, (gate.CONCLUDED, "VIOLATION", 0.9979)),
    (SOUND, (gate.CONCLUDED, "SATISFIED", 0.9999)),
    (SOUND, (gate.CONCLUDED, "INACTIVE", 0.9999)),
]


def make(f, level):
    return explain.packet(f, level, EVENTS, frozenset({"O_Created"}), ["VT1"], ["Art6"])


@pytest.mark.parametrize("intent", ask.ABOUT_A_RULE)
@pytest.mark.parametrize("case", CASES)
def test_template_passes_and_every_falsehood_is_caught(case, intent):
    p = make(*case)
    text = explain.narrate(p, intent)
    assert explain.check(text, p, intent) == []
    for seed in range(5):
        rng = random.Random(seed)
        assert explain.check(explain.reword(text, rng), p, intent) == []
        for mistake, wrong in explain.falsify(text, NAMES, rng).items():
            assert explain.check(wrong, p, intent), mistake


@pytest.mark.parametrize(
    "wrong",
    [
        "R07 không, đạt.",
        "R07 không. Đạt.",
        "R07 cho là không đạt.",
        "R07 không thì đạt.",
        "R07 không đạt?",
        "Có lẽ R07 không đạt.",
        "Vì vậy, R07 không đạt.",
        "Theo bạn, R07 không đạt.",
        "R07 không\nđạt.",
        "R07 không\u200b đạt.",
        "và R07 không đạt và.",
    ],
)
def test_a_change_of_meaning_by_small_words_or_marks_is_caught(wrong):
    p = make(SOUND, (gate.CONCLUDED, "VIOLATION", 0.99))
    rest = explain.narrate(p, ask.VERDICT)[1:]
    assert explain.check([{"facts": ["verdict"], "text": wrong}, *rest], p, ask.VERDICT)


@pytest.mark.parametrize("fine", ["R07 không đạt", "Hiện tại, r07 không đạt.", "Xin lưu ý: R07 không đạt."])
def test_connectors_and_a_final_stop_are_free(fine):
    p = make(SOUND, (gate.CONCLUDED, "VIOLATION", 0.99))
    rest = explain.narrate(p, ask.VERDICT)[1:]
    assert explain.check([{"facts": ["verdict"], "text": fine}, *rest], p, ask.VERDICT) == []


def test_two_facts_need_a_mark_or_a_connector_between_them():
    p = make(SOUND, (gate.CONCLUDED, "VIOLATION", 0.99))
    a, b = p["facts"]["verdict"].rstrip("."), p["facts"]["basis"]
    for glue, ok in (
        (", ", True),
        ("; ", True),
        (" và ", True),
        (". Ngoài ra, ", True),
        (" ", False),
        (" - ", False),
    ):
        text = [{"facts": ["verdict", "basis"], "text": a + glue + b}, *explain.narrate(p, ask.VERDICT)[2:]]
        assert (explain.check(text, p, ask.VERDICT) == []) is ok, glue


def test_the_template_of_every_rule_passes_for_every_intent():
    for code in catalog():
        f = Finding(code, "VIOLATION", "REFUTED", LIMITED.hidden, LIMITED.doubted, LIMITED.open, CLUES, 0)
        p = make(f, (gate.LEANING, "VIOLATION", 0.9))
        for intent in ask.ABOUT_A_RULE:
            assert explain.check(explain.narrate(p, intent), p, intent) == [], (code, intent)


def test_probability_is_rounded_down_and_estimates_say_so():
    p = make(LIMITED, (gate.CONCLUDED, "VIOLATION", 0.9979))
    assert "99%" in p["facts"]["basis"] and "ước lượng" in p["facts"]["basis"]
    assert "ước lượng" not in make(SOUND, (gate.CONCLUDED, "SATISFIED", 0.99))["facts"]["basis"]
    assert "100%" not in str(make(LIMITED, (gate.LEANING, "VIOLATION", 0.99999)))


def test_a_limited_answer_names_what_is_hidden_and_who_may_see_it():
    p = make(LIMITED, (gate.OPEN, "UNKNOWN", None))
    text = " ".join(s["text"] for s in explain.narrate(p, ask.WHO))
    assert "O_Create Offer" in text and "O_Created" in text and "VT1" in text
    nobody = explain.packet(LIMITED, (gate.OPEN, "UNKNOWN", None), {}, frozenset(), [], [])
    assert "kiểm toán" in nobody["facts"]["route"]


@pytest.mark.parametrize(
    "reply",
    [
        None,
        [],
        {},
        ["x"],
        [{"text": "R07 chưa rõ."}],
        [{"facts": [], "text": "R07 chưa rõ."}],
        [{"facts": ["verdict"], "text": 5}],
        [{"facts": ["secret"], "text": "R07 chưa rõ."}],
        [{"facts": [["verdict"]], "text": "R07 chưa rõ."}],
        [{"facts": ["verdict"], "text": "R07 chưa rõ.", "note": "x"}],
    ],
)
def test_a_malformed_reply_is_rejected(reply):
    p = make(LIMITED, (gate.OPEN, "UNKNOWN", None))
    assert explain.check(reply, p, ask.WHY)


def test_overview_ranks_open_checks_by_risk_and_passes_its_own_check():
    levels = {k: (gate.OPEN, "UNKNOWN", None) for k in catalog()}
    levels |= {"R01": (gate.CONCLUDED, "SATISFIED", 1.0), "R12": (gate.CONCLUDED, "VIOLATION", 1.0)}
    p = explain.overview(levels, {"R09": 0.7, "R05": 0.9})
    text = explain.narrate(p, ask.OVERVIEW)
    assert explain.check(text, p, ask.OVERVIEW) == []
    assert "1 đạt, 1 không đạt" in p["facts"]["counts"] and "R12" in p["facts"]["failed"]
    assert p["facts"]["first"].index("R05") < p["facts"]["first"].index("R09")


def test_every_atom_kind_has_a_phrase():
    from v90.logic.assumptions import OFF, VERDICTS, required
    from v90.logic.semantics import PATTERNS

    for code in catalog():
        for v in VERDICTS:
            for a in required(code, v):
                assert "{" not in explain._phrase(a)
    assert {p.key for p in PATTERNS} == set(explain.READING) and OFF in explain.SAY
    assert set(explain.SHORT) == set(catalog())
