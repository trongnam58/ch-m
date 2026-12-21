import pytest

from . import baseline, release
from .presentation import dashboard


@pytest.mark.parametrize(
    "mode", ["heldout", "external", "verify-heldout", "verify-external"]
)
def test_boundaries_before_io(mode):
    with pytest.raises(ValueError):
        release.boundary(mode, False, False)
    with pytest.raises(ValueError):
        release.boundary(mode, True, True)


def test_bad_flags():
    for mode in ("check", "smoke", "dev", "bogus"):
        with pytest.raises(ValueError):
            release.boundary(mode, True, False)
    with pytest.raises(ValueError):
        baseline.isolated("heldout")
    with pytest.raises(ValueError):
        baseline.isolated("check", confirmed=True)


def test_bad_pin():
    with pytest.raises(ValueError):
        release.check("0" * 64)


def test_manifest(tmp_path):
    path = tmp_path / "data.csv"
    path.write_text("a")
    stamp = release.seal(tmp_path, "smoke", "pin", {"n": 1})
    assert release.inspect(tmp_path, "smoke", "pin") == stamp
    with pytest.raises(ValueError):
        release.inspect(tmp_path, "dev", "pin")
    path.write_text("b")
    with pytest.raises(ValueError):
        release.inspect(tmp_path, "smoke", "pin")


def test_no_untrusted_html():
    from v55.controls import cases

    from .evaluation import evaluate_case

    sample = evaluate_case(next(iter(cases()))[2])
    sample["case_key"] = "</script><img src=x>"
    html = dashboard([sample], "smoke")
    assert "</script><img" not in html and "innerHTML" not in html
    assert "EventID" not in html and "proof_digest" not in html
