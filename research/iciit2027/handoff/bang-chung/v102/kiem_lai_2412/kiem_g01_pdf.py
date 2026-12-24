"""Independent checks for the v10.2 CLI and the serialized PDF graph.

Run explicitly with LAW_FILES set. Temporary approvals are confined to tmp_path.
"""

import json
import os
from pathlib import Path

import pytest

from lawkg import source
from lawkg.document import flat
from v10 import __main__ as cli
from v10 import desk, importing
from v90 import __main__ as v90
from v90 import facts
from v90.base import service
from v90.core import graph


def test_stored_references(tmp_path):
    """Check the written graph, without querying references.of or regenerating the links."""
    data = (Path(os.environ["LAW_FILES"]) / "32008L0048.pdf").read_bytes()
    graph_file = importing.save(importing.read(data), tmp_path)
    check_stored(json.loads(graph_file.read_text(encoding="utf8")))


def test_mutated_offset_is_caught(tmp_path, monkeypatch):
    """Corrupt only the serialized reference. The surrounding paragraph is still intact."""
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "legal_kg"))
    import kiem_ban_thu_tren_san_pham as product

    kg = importing.read(product.PDF.read_bytes())
    edge = next(
        e
        for e in kg["edges"]
        if (e["type"], e["source"], e["target"]) == ("REFERS_TO", "Art2(5)", "Art10(2)")
    )
    use = edge["props"]["uses"][0]
    use["start"] = use["end"]
    item = source.Law(kg, tmp_path)
    # Document the current gap. A future fix of those tests should retire this observation.
    try:
        product.test_every_endpoint_exists_and_every_citation_has_a_source(item)
        product.test_ranges_and_lists_of_points(item, "Art2(5)", "Art10(2)", "abcdefghl")
    except AssertionError:
        print("Product checks caught the mutation")
    else:
        print("Product checks accepted the empty stored offset")
    with pytest.raises(AssertionError):
        check_stored(kg)


def check_stored(kg):
    texts = {n["id"]: flat(n["props"].get("text", "")) for n in kg["nodes"]}
    seen = {}
    for edge in kg["edges"]:
        if edge["type"] not in ("REFERS_TO", "REFERS_OUTSIDE", "UNRESOLVED"):
            continue
        a, b = edge["source"], edge["target"]
        assert a in texts and b in texts
        for u in edge["props"]["uses"]:
            start, end = u["start"], u["end"]
            assert 0 <= start < end <= len(texts[a])
            seen.setdefault((a, b), []).append((texts[a][start:end], tuple(u["points"]), u["effect"]))
    for a, b, points, exact in [
        ("Art2(3)", "Art4(2)", "abc", "Article 4(2)(a) to (c)"),
        ("Art2(5)", "Art10(2)", "abcdefghl", "points (a) to (h) and (l) of Article 10(2)"),
        ("Art2(6)", "Art10(2)", "abcdefghilr", "points (a) to (i), (l) and (r) of Article 10(2)"),
        ("Art5(2)", "Art5(1)", "cdefh", "points (c), (d), (e), (f) and (h) of paragraph (1)"),
        ("Art6(4)", "Art6(1)", "cefh", "points (c), (e), (f) and (h) of paragraph 1"),
        ("Art10(5)", "Art3", "gi", "Article 3(g) and (i)"),
    ]:
        assert [(s, ps) for s, ps, _ in seen[a, b]] == [(exact, tuple(f"({p})" for p in points))]
    assert {t for s, t in seen if s == "Art25(2)"} == {
        "1999/468:" + part for part in ("Art5a(1)", "Art5a(2)", "Art5a(3)", "Art5a(4)", "Art7", "Art8")
    }
    assert {x[2] for x in seen["Art6(3)", "Art6(1)"]} == {"relies on", "applies only"}
    assert seen["Art5(1)", "AnnexI"][0][:2] == ("point (b) of Part II of Annex I", (".PartII(b)",))
    print("PDF occurrences with offsets:", sum(map(len, seen.values())))


def test_g01_field_permissions(tmp_path, monkeypatch):
    """Repeat G01 with actual dev cases, v10.2 field grants and synthetic policy in a sandbox."""
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2]))
    import sau_sua as old

    world = facts.dev()
    assert len(world.base.clean) == 125
    waiting = old.v01_v02(world, cli._draft()["clauses"])
    assert len(waiting) == 10
    real = graph.key
    monkeypatch.setattr(graph, "key", lambda *args: waiting[0] if args == ("C",) else real(*args))
    monkeypatch.setattr(facts, "dev", lambda: world)
    monkeypatch.setattr(v90, "DESK", tmp_path)
    for key in ("POLICY", "APPROVED", "LEDGER"):
        monkeypatch.setattr(v90, key, tmp_path / getattr(v90, key).name)
    for key in ("FORM", "GRAPH", "ANSWERS", "FIELDS"):
        monkeypatch.setattr(cli, key, tmp_path / getattr(cli, key).name)
    ask = ["next", "--person", "Kiem_toan_thu", "--purpose", "audit", "--case", "C", "--rule", "R07"]

    def command(label, *argv, main=cli.main, stopped=False):
        out = old.run(main, *argv)
        print(label, " | ".join(out[:2]).replace(str(tmp_path), "<tmp>")[:340])
        assert out and out[0].startswith("dừng:") == stopped
        return "\n".join(out)

    assert "chính sách" in command("no policy", *ask, stopped=True)
    command("policy", "policy", main=v90.main)
    pol = json.loads(v90.POLICY.read_text(encoding="utf8"))
    cli._write(v90.POLICY, pol | {"auditors": ["Kiem_toan_thu"]})
    assert "quyền theo trường" in command("no grants", *ask, stopped=True)
    command("draft grants", "fields")
    command("approve grants for simulated audit", "fields", "approve")
    assert service.REFUSED == command("policy unsigned", *ask)
    command("approve simulated policy", "approve", main=v90.main)
    assert "online" in command("unanswered", *ask).lower()
    command("review", "law")
    form = json.loads(cli.FORM.read_text(encoding="utf8")) | {"reviewer": "giả lập"}
    assert old.RULE in form["items"]
    for name, x in form["items"].items():
        if name == old.RULE:
            x["decision"] = "có"
        elif x.get("of") == old.RULE and x["choice"] != old.ONLINE:
            x["decision"] = "không"
    cli._write(cli.FORM, form)
    assert "online" in command("approved candidate", *ask).lower()
    command("simulated Q1 yes", "answer", "Q1", "--say", "có", "--person", "giả lập")
    assert "Xem tài liệu" in command("after Q1", *ask)
    done = command("document examined", *ask, "--have", "R07")
    assert done == desk.DONE
    assert "R7" in command("invalid code", *ask, "--have", "R7", stopped=True)
    all_steps = command("all checks", *ask[:-2])
    assert len(all_steps.splitlines()) > 1 and "R12" in all_steps
    assert service.REFUSED == command("outsider", "next", "--person", "Nguoi_la", "--case", "C")
    monkeypatch.setattr(cli, "FIELDS", tmp_path / "revoked.json")
    assert "quyền theo trường" in command("withdraw grants", *ask, stopped=True)
