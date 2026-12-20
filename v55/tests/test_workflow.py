"""Independent integration checks without private data or real official input."""

import json
import subprocess

import pytest

from v5.graph import ACCEPT, ACT, CREATE, CREATED, SENT
from v52.controls import NO, UNK, YES
from v55 import __main__ as cli
from v55 import controls, engine, faults, mapping, planner, policy, release, report
from v55.controls import event


def fixture():
    return [
        event("app", policy.APP, 1, **{policy.AMOUNT: 2000}),
        event("o", CREATE, 2, CreditScore=700, MonthlyCost=250, OfferedAmount=2000),
        event("created", CREATED, 3, "o"),
        event("dispatched", SENT, 4, "o"),
        event("call", "W_Call after offers", 5),
        event("validate", "A_Validating", 6),
        event("accepted", ACCEPT, 7, "o"),
        event("pending", "A_Pending", 8),
    ]


def test_contracts():
    assert len(controls.run()) >= 14
    rules = mapping.describe()
    assert len(rules) == 22
    assert all(
        r["legal_verdict"] is None and r["missing"] and r["node_digest"]
        for r in rules.values()
    )
    assert rules["R21"]["quantifier"] == "all_recorded_creations"


def test_r17_zero_and_temporal_pair():
    rows = fixture()
    assert policy.assess(rows)["decisions"]["R17"] == YES
    rows[1] = rows[1] | {"CreditScore": 0}
    record = policy.assess(rows)
    assert record["decisions"]["R17"] == UNK
    assert record["pending"]["R17"]["tasks"][0]["source"] == "credit_register"
    rows[1] = rows[1] | {"CreditScore": -2}
    assert policy.assess(rows)["decisions"]["R17"] == "CONFLICT"


def test_no_unscoped_certificates():
    rows = fixture()
    with pytest.raises(ValueError):
        policy.assess(rows, certified=["R12"])
    before = policy.assess(rows)
    out = policy.assess(rows, certified=["R04"])
    assert before["decisions"]["R04"] == UNK and out["decisions"]["R04"] == YES
    assert out["decisions"]["R03"] == UNK
    assert out["details"]["R04"]["scope"] == "certified_case_scope"
    assert out["legal_verdict"] is None
    assert (
        policy.assess(rows + [event("other", "A_Concept", 3)], certified=["R04"])[
            "decisions"
        ]["R04"]
        != YES
    )


@pytest.mark.parametrize(
    "code,expected",
    [
        ("F13", "correct_rejection"),
        ("F16", "correct_rejection"),
        ("F17", "both_resolved"),
    ],
)
def test_document_probes(code, expected):
    rows = fixture()
    assert faults.challenge(rows, code, ("dispatched",)) == expected
    assert rows == fixture()


def test_paired_quotas_no_double_count():
    scenarios = list(faults.grid({"fixture": fixture()}))
    assert len(scenarios) == 135
    assert len({s[0] for s in scenarios}) == 135
    assert all(len(chosen) <= eligible for _, chosen, eligible in scenarios)
    assert all(n == 0 for f, _, n in scenarios if f.startswith("F18/"))
    values = engine.Counter()
    engine.metric(
        {"R01": NO, "R02": YES, "R03": UNK}, {"R01": YES, "R02": UNK, "R03": NO}, values
    )
    stats = engine.rates(values)
    assert stats["false_compliance_rate"] == 1 and stats["coverage"] == 0.5
    assert stats["unscored_claims"] == 1
    bootstrap = engine.paired({"test": {"one": {"v54": values, "v55": values}}})["test"]
    assert bootstrap["selective_error"]["ci95"] == [0.0, 0.0]


def test_fields_and_chain_removal():
    rows = fixture()
    single = faults.mutate(rows, "F11", ("o", 401))
    assert single[1]["OfferedAmount"] == 2000 and single[1]["MonthlyCost"] == 0
    assert rows[1]["MonthlyCost"] == 250
    assert not any(
        t.get("OfferID") == "o" or t["EventID"] == "o"
        for t in faults.mutate(rows, "F15", ("o",))
    )
    assert (
        policy.assess(faults.mutate(rows, "F12", ("call",)))["decisions"]["R12"]
        != "SATISFIED"
    )


def test_suffix_preserves_non_links():
    rows = [
        event("x", CREATE, 1),
        event("y", CREATE, 2),
        event("sx", SENT, 3, "x"),
        event("sy", SENT, 4, "y"),
    ]
    target = faults.candidates(rows)["F18"][0]
    other = faults.mutate(rows, "F18", target)
    assert (
        other != rows
        and other[:2] == rows[:2]
        and [t[ACT] for t in rows] == [t[ACT] for t in other]
    )


def request(cid, rule):
    return {
        "case_key": cid,
        "rule": rule,
        "trace_flag": True,
        "tier": 1,
        "state": "UNKNOWN",
        "tasks": [
            {
                "anchor": 1,
                "activity": "</script><script>forbidden()",
                "context": [],
                "source": "dispatch",
                "action": "supplement",
                "target": "o",
            }
        ],
    }


def test_plan_is_deterministic_and_groups_by_case():
    rows = [request("a", "R05"), request("b", "R05"), request("a", "R09")]
    first, meta = planner.schedule(rows)
    assert (first, meta) == planner.schedule(rows[::-1])
    assert meta["lookups"] == 2 and meta["shared_cost"] == 6
    assert [p["new_cost"] for p in first] == [3, 0, 3]
    labels = {c: {"R05": NO, "R09": UNK} for c in ("a", "b")}
    assert all(d["spent"] <= d["units"] for d in planner.budgets(first, labels))
    assert first[0]["case_key"] == first[1]["case_key"]


def test_queue_browser():
    rows, stats = planner.schedule([request(f"case-{i}", "R12") for i in range(10)])
    page = report.queue_html(rows, stats, "dev").decode()
    assert page.count("</script>") == 2
    payload = page.split('id="payload">')[1].split("</script>")[0]
    assert json.loads(payload)["rows"] == rows
    assert not set(json.loads(payload)) & {"truth", "reference", "labels"}
    js = page.split("<script>")[1].split("</script>")[0]
    harness = (
        """
    const assert=require('node:assert/strict');
    let exported;
    const elements={};
    function elem(){return {value:'',children:[],appendChild(x){this.children.push(x)},
      setAttribute(){},replaceChildren(){this.children=[]},click(){exported=this.download}}}
    const document={createElement:elem,getElementById(k){return elements[k]??=elem()}};
    document.getElementById('payload').textContent="""
        + json.dumps(payload)
        + """;
    const URL={createObjectURL(){return 'blob'},revokeObjectURL(){}};
    const setTimeout=(fn)=>fn();
    """
    )
    post = """
    assert.equal($('list').children.length,8);
    $('next').onclick();assert.equal($('list').children.length,2);
    $('prev').onclick();assert.equal($('list').children.length,8);
    $('q').value='CASE-5';refresh();assert.equal(filtered.length,1);
    $('detail').children.at(-1).onclick();assert.equal(exported,'BPIC55-case-5-R12.json');
    $('state').value='CONFLICT';refresh();assert.equal(filtered.length,0);
    $('reset').onclick();assert.equal(filtered.length,10);
    $('route').value='review';refresh();assert.equal(filtered.length,0);
    """
    subprocess.run(
        ["node", "-"], input=(harness + js + post).encode(), check=True, timeout=15
    )


def forbidden(*args, **kwargs):
    pytest.fail("Unexpected input access")


@pytest.mark.parametrize(
    "args",
    [
        ["heldout"],
        ["heldout", "--verify"],
        ["dev", "--confirm-heldout"],
        ["study", "--verify"],
        ["check", "--confirm-heldout"],
        ["score"],
        ["feedback"],
    ],
)
def test_rejects_before_load(monkeypatch, args):
    monkeypatch.setattr(release, "check", forbidden)
    monkeypatch.setattr(release, "run", forbidden)
    with pytest.raises(SystemExit):
        cli.main(args + ["--lock-sha256", "fake"])


def test_past_release_prevents_reopening(tmp_path, monkeypatch):
    monkeypatch.setattr(release, "BASE", tmp_path)
    monkeypatch.setattr(release, "build", forbidden)
    for ver in ("52", "53", "54"):
        status = {f"v{v}_official_output_exists": v == ver for v in ("52", "53", "54")}
        monkeypatch.setattr(release, "check", lambda pin, status=status: status)
        with pytest.raises(ValueError, match="already opened"):
            release.run("heldout", "fake", 1, True)


def test_tamper(tmp_path, monkeypatch):
    monkeypatch.setattr(release, "manifest", lambda *a: ("m", {"sample": 1}))
    for name in release.FILES:
        (tmp_path / name).write_text("test")
    stamp = {
        "files": release.hashes(tmp_path, "dev"),
        "lock": "pin",
        "version": "5.5",
        "split": "dev",
        "baseline_manifest": "m",
        "sample": 1,
    }
    (tmp_path / "manifest.json").write_text(json.dumps(stamp))
    assert release.inspect(tmp_path, "dev", "pin") == stamp
    (tmp_path / "decisions.jsonl").write_text("changed")
    with pytest.raises(ValueError):
        release.inspect(tmp_path, "dev", "pin")


def test_nested_official_path_only_calls_stub(tmp_path, monkeypatch):
    monkeypatch.setattr(release.frozen.release, "load", forbidden)

    def fake(folder, split, pin, workers, confirmed):
        assert (
            folder == tmp_path / "baseline"
            and split == "heldout"
            and pin == release.PIN
        )
        assert confirmed is True and workers == 2
        raise RuntimeError("boundary reached")

    monkeypatch.setattr(release.frozen, "build", fake)
    with pytest.raises(ValueError):
        release.build(tmp_path, "heldout", "stub", 2, False)
    with pytest.raises(RuntimeError, match="boundary reached"):
        release.build(tmp_path, "heldout", "stub", 2, True)


def test_no_gold_aggregates_in_queue():
    rows, meta = planner.schedule([request("c", "R12")])
    page = report.queue_html(
        rows, meta | {"trace_alerts_V": 1, "trace_alerts_S": 0}, "dev"
    ).decode()
    assert "trace_alerts_V" not in page and "trace_alerts_S" not in page


def test_powershell_default_pin_and_module():
    runner = (release.ROOT / "Run-V55.ps1").read_text(encoding="utf8")
    assert "'V5.5.sha256'" in runner and "'V5.4.sha256'" not in runner
    assert "'-m','v55'" in runner and "'v55/tests','v54/tests'" in runner


def test_clean_and_simulated_evidence_are_separate():
    rows = fixture()
    raw = policy.assess(rows)
    versions = engine.simulate(rows, raw["decisions"])
    assert versions["scope_simulation"]["R04"] == YES
    assert versions["observed"]["R04"] == UNK
    assert raw == policy.assess(rows)
