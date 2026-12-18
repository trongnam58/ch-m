from collections import Counter

import pytest

from v52.benchmark import evaluate, interval, measure, scenarios
from v52.controls import ARMS, NO, OFF, UNK, YES
from v401 import CODES

from .test_controls import trace


def test_fixed_reference_denominators():
    gold = dict.fromkeys(CODES, OFF) | {"R01": YES, "R02": NO, "R03": YES, "R13": UNK}
    output = dict.fromkeys(CODES, UNK) | {"R01": NO, "R02": YES, "R03": NO, "R13": YES}
    d = measure(gold, output)
    assert d["determinate"] == 3 and d["decisions"] == 3 and d["wrong"] == 3
    assert d["negative_reference"] == d["silent_misses"] == 1
    assert d["positive_reference"] == d["false_alarms"] == 1
    assert d["unscored_claims"] == 1


def test_bootstrap_paired():
    a = Counter(determinate=2, decisions=1)
    b = Counter(determinate=2, decisions=2)
    assert interval([a, b], [a, b])["coverage"]["percentile_95"] == [0, 0]
    assert interval([a])["inconsistency"]["percentile_95"] is None


def test_smoke_design_on_fake_case(tmp_path):
    logs = {"a": [r | {"_position": i} for i, r in enumerate(trace())]}
    assert len(list(scenarios(logs))) == 136
    result = evaluate(logs, tmp_path, 1, smoke=True)
    assert len(result["scenarios"]) == 10
    assert set(result["scenarios"]["clean"]["all"]) == set(ARMS)
    assert result["unique_views"] > 1
    assert (tmp_path / "ledger.jsonl").is_file()
    assert len(result["by_rule"]) == 22
    with pytest.raises(ValueError):
        evaluate({}, tmp_path, 1)
