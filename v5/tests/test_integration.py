import json

import pandas as pd
import pytest

from v5.__main__ import main
from v5.feedback import bind_reply
from v5.graph import CREATE, DEV, ROOT, Graph, key, sha
from v5.neural import features, rank
from v5.pipeline import run

from .test_loop import case, event, fact, registry


def test_cli_roundtrip(tmp_path):
    path = tmp_path / "tiny.parquet"
    pd.DataFrame(case()).to_parquet(path)
    source = sha(path.read_bytes())
    out = tmp_path / "review"
    cmd = ["screen", "--log", str(path), "--sha256", source, "--no-neural"]
    main(cmd + ["--output", str(out)])
    data = json.loads((out / "records.jsonl").read_text(encoding="utf8"))
    assert len(data["rules"]) == 22 and data["legal_verdict"] is None
    assert "R05" in (out / "review.html").read_text(encoding="utf8")
    f = fact(Graph.build(case(), source))
    m = tmp_path / "external.json"
    m.write_text(json.dumps({"source": source, "issuer": "test", "facts": [f]}))
    reply = tmp_path / "reply.json"
    reply.write_text(
        json.dumps(
            [
                bind_reply(
                    dict(**f, revision=data["revision"], reviewer="P007"),
                    source,
                    "test",
                    f,
                )
            ]
        )
    )
    output = tmp_path / "done"
    cmd += ["--output", str(output), "--register", str(m), "--feedback", str(reply)]
    with pytest.raises(ValueError):
        main(cmd + ["--register-sha256", "0" * 64])
    assert not output.exists()
    main(cmd + ["--register-sha256", sha(m.read_bytes())])
    fixed = json.loads((output / "records.jsonl").read_text(encoding="utf8"))
    assert fixed["rules"]["R05"]["observed"] == "SATISFIED"
    assert fixed["history"][0]["reviewer"] == "P007"
    assert source == sha(path.read_bytes())
    main(cmd + ["--register-sha256", sha(m.read_bytes()), "--verify"])
    (output / "summary.json").write_text("{}")
    with pytest.raises(ValueError):
        main(cmd + ["--register-sha256", sha(m.read_bytes()), "--verify"])
    with pytest.raises(FileExistsError):
        main(cmd + ["--register-sha256", sha(m.read_bytes())])


def test_wrong_first_candidate_does_not_override_register():
    g = Graph.build([event(CREATE, "other", 1)] + case(), key("export"))
    r = run(g, rank=lambda g, e: ["other", "o1"], register=registry(g, fact(g)))
    assert r["history"][0]["value"] == "o1"
    assert r["history"][0]["suggestions"][0]["check"] == "register_disagrees"


def test_feature_prefix_and_missing_identity():
    a = Graph.build(case(), key(1))
    b = Graph.build(case() + [event(CREATE, "future", 6)], key(2))
    assert features(a, a.one("e")) == features(b, b.one("e"))
    assert rank(a, a.one("e")) == ["o1"]
    assert rank(a, a.one("c")) == []


def test_full_dev_reference():
    if (
        not DEV.exists()
        or not (ROOT / "results/loan/workflow_v401/dev/records.jsonl").exists()
    ):
        pytest.skip("Requires dev data and reference")
    from v5.__main__ import read_log
    from v5.experiments.compare import compare
    from v5.graph import DEV_SHA

    result = compare(read_log(DEV, DEV_SHA))
    d = result["counts"]
    assert d["case_rule_channels"] == 5500
    assert d["masked_links"] == d["manual_repaired"] == 192
    # Under the structural gate each retrospective single-mask query is unique.
    assert d["wrong_top1"] == 0
    assert d["wrong_top1_corrected"] == 0 and d["direct_lookup_repaired"] == 192
    assert d["diagnostics"] == 750
    assert d["truth_in_top2"] == d["auto_repaired"]
    assert d["auto_repaired"] + d["needs_manual_lookup"] == 192
