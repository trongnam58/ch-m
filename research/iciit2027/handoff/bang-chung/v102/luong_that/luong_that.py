"""I1, B6, B7: from the real file of a law to the step a reviewer is told, through the typed commands.

    LAW_FILES=<folder with the files pinned in lawkg/readers/sources.json> \
    python -B -X utf8 -m pytest -q -s -p no:cacheprovider <this file>

The laws are real and public. The case is synthetic, the approvals are simulated in a temporary folder and
the norms come from sentence patterns, not from a language model. The table bang_noi.json, which says what
activity records an event, was written by hand. Nothing here says how often the module is right.
"""

import json
import os
from pathlib import Path

import pytest

from v10.tests.conftest import known, policy, small, world  # noqa: F401 - shared fixtures
from v10.tests.test_actions import SENT, changed
from v10.tests.test_flow import bench  # noqa: F401 - shared fixture
from v10.tests.test_import_flow import Law, approved
from v90.base.tests.conftest import loan

FILES = Path(os.environ["LAW_FILES"])
TABLE = json.loads(
    Path(__file__).with_name("bang_noi.json").read_text(encoding="utf-8")
)
OLD, NEWER, HOUSING = (
    "32008L0048.xhtml",
    "02008L0048-20190726.xhtml",
    "32014L0017.xhtml",
)
INFORM, ASSESS, HOME = "Art5(1).N1.Q1", "Art8(1).N1.Q1", "Art18(1).N1.Q1"
STATED = (
    "assesses the consumer's creditworthiness on the basis of sufficient information"
)


@pytest.fixture
def law(bench, tmp_path):  # noqa: F811
    made = Law(bench, tmp_path / "act")
    made.table.write_text(json.dumps(TABLE), encoding="utf-8")
    return made


def start(law, name, change=("", "")):
    text = (FILES / name).read_text(encoding="utf-8")
    assert change[0] in text
    law.read(
        text.replace(*change, 1).encode("utf-8")
        if change[0]
        else (FILES / name).read_bytes(),
        name,
    )
    law.propose()
    return law.file("review.json")["items"]


def step(law, rule, rows):
    """What the reviewer reads. A check that stands for a control of v9.0 goes by the control's name."""
    law.bench.case(rows)
    return law.next("--rule", rule)


CASES = {
    "Art5(1), R07": (OLD, INFORM, "R07", {SENT: None}, "Đối chiếu chứng từ"),
    "Art8(1), không có trong 21 mã của v9.0": (
        OLD,
        ASSESS,
        ASSESS,
        {"A_Validating": None},
        "A_Validating",
    ),
    "Art5(1), phiên bản 2019": (NEWER, INFORM, INFORM, {SENT: None}, "Tìm bản ghi A_Complete"),
    "Art8(1), phiên bản 2019": (
        NEWER,
        ASSESS,
        ASSESS,
        {"A_Validating": None},
        "A_Validating",
    ),
    "Art18(1) của 2014/17, ngoài danh mục cũ": (
        HOUSING,
        HOME,
        HOME,
        {"A_Validating": None},
        "A_Validating",
    ),
}


@pytest.mark.parametrize("name", CASES)
def test_from_the_real_file_to_the_step(law, name):
    file, rule, code, lost, record = CASES[name]
    items = start(law, file)
    assert not any(x["decision"] for x in items.values())
    assert rule not in str(law.next())
    law.decide(rule, say="không")
    assert rule not in approved_after(law)
    law.decide(rule)
    assert rule in approved_after(law)
    good, bad = step(law, code, loan()), step(law, code, changed(**lost))
    print(
        f"\n== {name}\nCâu luật: {items[rule]['quote'][:230]}\nQuy tắc: {items[rule]['rule']}"
    )
    print(
        "Đủ bản ghi:",
        good,
        "\nMất bản ghi:",
        bad,
        "\nTruy ngược:",
        law.say("why", rule)[1:3],
    )
    assert good != bad and record in " ".join(bad)


def test_a_clause_with_other_words_does_not_take_over_a_control(law):
    """Art5(1) was amended after 2008, so its rule is a check of its own and R07 stays what v9.0 says."""
    items = start(law, NEWER)
    assert "benchmark" in str(law.file("law.json")["nodes"]) and INFORM in items
    law.decide(INFORM)
    law.bench.case(changed(**{SENT: None}))
    assert "[R07" in " ".join(law.next("--rule", "R07"))
    assert f"[{INFORM}]" in " ".join(law.next("--rule", INFORM))


def approved_after(law):
    law.say("law")
    return approved(law)


def test_other_words_in_one_article_end_only_its_own_approval(law):
    start(law, OLD)
    law.decide(INFORM, ASSESS)
    assert approved_after(law) == {INFORM, ASSESS}
    start(law, OLD, (STATED, STATED.replace("sufficient ", "")))
    assert approved(law) == {INFORM}
    law.bench.case(changed(A_Validating=None))
    assert ASSESS not in " ".join(law.next())


def test_a_negation_turns_the_duty_round(law):
    was = start(law, OLD)[INFORM]["rule"]
    law.decide(INFORM, ASSESS)
    now = start(
        law,
        OLD,
        ("the credit intermediary shall, on", "the credit intermediary shall not, on"),
    )
    print(
        "\nTrước:",
        was,
        "\nSau:",
        {n: x["rule"] for n, x in now.items() if x["type"] == "rule"},
    )
    assert approved(law) == {ASSESS}
    assert INFORM not in now or now[INFORM]["rule"]["ban"]
