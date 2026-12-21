import json

import pytest

from . import cli
from .assistant import graph_context, propose, segments
from .local import Local, ModelError, verify_model
from .test_assistant import Spy


def test_model_missing(tmp_path):
    with pytest.raises(ModelError):
        verify_model(tmp_path)
    with Local(tmp_path / "nothing") as llm:
        with pytest.raises(ModelError):
            llm.choose("intent", "query", ["A"])
        assert llm.failed
        with pytest.raises(ModelError):
            llm.choose("draft", "query", ["A"])
        with pytest.raises(ValueError):
            llm.choose("draft", "query", [])


def test_demo():
    r = cli.demo(Spy("exact"))
    assert r["status"] == "SATISFIED"
    assert r["mode"] == "local_llm" and r["evidence"]
    assert cli.demo(None)["mode"] == "symbolic"


def test_human(tmp_path, monkeypatch):
    monkeypatch.setattr(cli, "BASE", tmp_path)
    draft = propose("Art8(1)", Spy())
    assert cli.save_draft(draft).is_file()
    with pytest.raises(FileExistsError):
        cli.save_draft(draft)
    with pytest.raises(ValueError):
        cli.record_review("../draft", "P004", "accept")
    with pytest.raises(ValueError):
        cli.record_review(draft["digest"], "name", "accept")
    path = cli.record_review(draft["digest"], "P004", "revise")
    assert json.loads(path.read_bytes())["state"] == "revision_requested"
    with pytest.raises(FileExistsError):
        cli.record_review(draft["digest"], "P004", "accept")


def test_scope():
    text = graph_context("Art10(2)")["text"]
    assert "".join(text[a:b] for a, b in segments(text)) == text
    assert len(segments(text)) > 1
    with pytest.raises(ValueError):
        propose("Art8(1)", Spy(), 0)

    class Unsafe(Spy):
        def choose(self, kind, prompt, options):
            if kind == "draft":
                return "Thời hạn bắt buộc là 90 ngày."
            return options[0]

    with pytest.raises(ModelError):
        propose("Art8(1)", Unsafe())


def test_cli_defaults():
    with pytest.raises(SystemExit):
        cli.main(["heldout"])
    with pytest.raises(SystemExit):
        cli.main(["draft", "--symbolic-only"])
    with pytest.raises(SystemExit):
        cli.main(["ask", "--question", "R01"])
    with pytest.raises(SystemExit):
        cli.main(["demo", "--decision", "accept"])
    with pytest.raises(ValueError):
        cli.check_source("a" * 64)
