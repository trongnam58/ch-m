from collections import Counter

import pytest

from v5.graph import sha
from v52.controls import NO, OFF, UNK, YES
from v53 import __main__ as app
from v53 import benchmark as b
from v53.policy import assess


def test_scoring_cannot_swap_silence_for_accuracy():
    ref = {"R01": YES, "R02": NO, "R03": OFF, "R04": UNK, "R05": YES, "R08": NO}
    answer = {"R01": YES, "R02": YES, "R03": NO, "R04": YES, "R05": UNK, "R08": OFF}
    scored = b.old.summary(b.old.measure(ref, answer))
    assert scored["determinate"] == 4 and scored["decisions"] == 2
    assert scored["wrong"] == 1 and scored["silent_misses"] == 1
    assert scored["unscored_claims"] == 2 and scored["coverage"] == 0.5
    assert scored["correct_yield"] == 0.25
    assert b.old.summary(Counter())["inconsistency"] is None


def test_defer_proxy_is_labelled_and_does_not_enter_predictions():
    ref = {"R01": YES, "R02": NO, "R03": UNK, "R05": NO}
    old = dict.fromkeys(ref, UNK)
    pred = {"R01": YES, "R02": YES, "R03": NO, "R05": UNK}
    changes = b.transition_summary(
        b.transitions(ref, {b.STRICT: old, b.PRIMARY: pred, "kg_observed": ref})
    )
    assert changes["newly_correct"] == 1 and changes["newly_wrong"] == 1
    assert changes["review_candidates"] == 1 and changes["new_withheld"] == 1
    assert changes["avoidable_proxy"] == 1 and changes[
        "recovered_fraction"
    ] == pytest.approx(1 / 3)
    assert b.transition_summary(Counter())["avoidable_proxy"] is None


@pytest.mark.parametrize(
    "args",
    [
        ["heldout"],
        ["dev", "--confirm-heldout"],
        ["check", "--verify"],
        ["smoke", "--confirm-heldout"],
        ["check", "--confirm-heldout"],
        ["heldout", "--confirm-heldout", "--fresh-controls"],
    ],
)
def test_invalid_modes_do_not_load_data(monkeypatch, args):
    monkeypatch.setattr(app.release, "load", lambda *a: pytest.fail("unexpected load"))
    with pytest.raises(ValueError):
        app.main(args + ["--lock-sha256", "0" * 64])


def test_cannot_substitute_cached_results_for_heldout(tmp_path):
    with pytest.raises(ValueError, match="only apply"):
        b.evaluate({"mock": []}, tmp_path, "heldout", 1, {})


def test_release_detects_change(monkeypatch):
    pin = sha(app.LOCK.read_bytes().replace(b"\r\n", b"\n"))
    with pytest.raises(ValueError, match="source lock"):
        app.check("0" * 64)
    monkeypatch.setattr(app, "inputs", dict)
    with pytest.raises(ValueError, match="source lock"):
        app.check(pin)


def test_missing_or_tampered_run_never_opens_split(monkeypatch, tmp_path):
    monkeypatch.setattr(app, "BASE", tmp_path)
    monkeypatch.setattr(app, "check", lambda pin: None)
    monkeypatch.setattr(
        app.release, "load", lambda *a: pytest.fail("unexpected input read")
    )
    with pytest.raises(ValueError, match="No sealed"):
        app.run("heldout", "fake", 1, confirmed=True, verify=True)
    d = tmp_path / "heldout"
    d.mkdir()
    (d / "manifest.json").write_text("{}", encoding="utf8")
    with pytest.raises(ValueError, match="Changed experiment"):
        app.run("heldout", "fake", 1, confirmed=True, verify=True)
    with pytest.raises(FileExistsError):
        app.run("heldout", "fake", 1, confirmed=True)


def test_cached_branch_matches_fresh_on_empty_view():
    saved = b.old.compute([])["predictions"]
    result = list(b.infer_new({"uid": []}, None, {"uid": saved}, 1))
    assert result == list(b.infer_new({"uid": []}, None, None, 1))
    assert result[0][1] == assess([])
    assert result[0][2][b.PRIMARY] == result[0][2][b.LOCAL]


def test_synthetic_publication_replay_and_tamper_detection(monkeypatch, tmp_path):
    from v5.graph import DEV_SHA
    from v52.tests.test_controls import trace

    calls = []

    def fake_load(split, confirmed):
        calls.append((split, confirmed))
        return {"a": trace()}, {"source": DEV_SHA, "evaluated_cases": 1}

    def sample(*args):
        # Do not use the real splitter, labels, or the official graph.
        return {
            "cases": 1,
            "events": 6,
            "unique_views": 1,
            "scenarios": {"clean": {}},
        }, iter(())

    def render(dest, *args):
        for name in app.EXPECTED:
            (dest / name).write_bytes(b"deterministic")

    monkeypatch.setattr(app, "BASE", tmp_path)
    monkeypatch.setattr(app, "check", lambda pin: None)
    monkeypatch.setattr(app.release, "load", fake_load)
    monkeypatch.setattr(app.links, "benchmark", lambda *args: {})
    monkeypatch.setattr(app, "evaluate", sample)
    monkeypatch.setattr(app, "render", render)
    args = ["heldout", "--lock-sha256", "test", "--confirm-heldout"]
    assert not app.main(args)["verified"]
    assert app.main(args + ["--verify"])["verified"]
    assert calls == [("heldout", True)] * 2
    with pytest.raises(FileExistsError):
        app.main(args)
    (tmp_path / "heldout" / "review.jsonl").write_bytes(b"other")
    with pytest.raises(ValueError, match="Changed experiment"):
        app.main(args + ["--verify"])
    assert len(calls) == 2
