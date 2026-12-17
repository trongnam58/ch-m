from itertools import product

import pytest

from v38 import model as m
from v39 import CODES, evidence, experiment, view, workflow

from .test_bridge import TIME, row, sample


def linked():
    xs = sample()
    xs[2][TIME] = row(0, "a", "b", 8)[TIME]
    xs[-1][TIME] = row(0, "a", "b", 10)[TIME]
    xs.append(row(2, "O_Returned", "return", 6, "chosen"))
    return xs


def test_workflow_scope_and_links():
    xs = linked()
    body = workflow.run({"test": xs}, "f")
    assert [r["channel"] for r in body["records.jsonl"]] == [
        "mail_and_online",
        "either",
    ]
    for rec in body["records.jsonl"]:
        assert set(rec["rules"]) == set(CODES) and rec["legal_verdict"] is None
        a = rec["rules"]["R14"]
        assert a["original_evidence"][0]["witness"] == 94
        assert a["anchors"][0]["path"] == [8, 41, 37]
        assert a["anchors"][0]["requires_external_reconciliation"]
        assert a["supported"] == "SATISFIED"
        assert rec["rules"]["R03"]["supported"] == "UNKNOWN"
        assert rec["rules"]["R19"]["anchors"][0]["alerts"] == [
            "accepted_false_at_creation"
        ]
    demand = body["review.jsonl"][0]
    assert demand["joint_cost"] < demand["independent_cost"]
    assert ("link_register", "offer", "chosen") in demand["documents"]
    assert all(x["case"] == "test" for x in body["review.jsonl"])


def test_different_guard_does_not_erase_path():
    xs = linked()
    xs[1]["OfferedAmount"] = None
    r = workflow.inspect(xs, "f", m.MAIN)
    assert r["rules"]["R14"]["status"] == "UNKNOWN"
    for k in ("R03", "R06"):
        assert r["additional_evidence"][k][0]["owner"] == "chosen"


def test_conflicting_amount_and_scope():
    xs = linked()
    xs[1]["MonthlyCost"] = 150
    xs.append(xs[1] | {"MonthlyCost": -100, "_position": 1000})
    rec = workflow.inspect(xs, "f", m.MAIN)
    assert any(x["status"] == "CONFLICT" for x in rec["additional_evidence"]["R21"])
    with pytest.raises(ValueError):
        workflow.inspect(xs + xs, "f", m.MAIN)


def test_corroboration_is_prefix_only_and_cannot_fix_swap():
    xs = linked()

    def assess():
        r = workflow.inspect(xs, "f", m.MAIN)
        return r["rules"]["R14"]["anchors"][0]

    assert assess()["corroboration"]["consistent"]
    xs.append(row(12, "O_Returned", "otherreturn", 14, "other"))
    assert assess()["corroboration"]["consistent"]
    xs[2]["OfferID"] = "other"
    assert assess()["supported"] == "UNKNOWN"
    assert assess()["owner"] == "other"
    xs[5]["OfferID"] = "other"
    assert assess()["corroboration"]["consistent"]
    assert assess()["requires_external_reconciliation"]
    xs.append(row(13, "O_Returned", "competing", 4, "chosen"))
    assert assess()["supported"] == "UNKNOWN"


def test_unseen_future_cannot_remove_retrieval():
    xs = linked()
    xs[2]["OfferID"] = None

    def docs():
        r = workflow.run({"cid": xs}, "f")["records.jsonl"][0]
        return r["rules"]["R07"]["anchors"][0]["unverified_candidates"]

    assert docs() == ["chosen", "other"]
    xs.append(row(120, "O_Create Offer", "chosen", 15))
    assert docs() == ["chosen", "other"]


def test_document_optimizer():
    docs = [(k, "row", str(i)) for i, k in enumerate(evidence.PLAN["costs"])]
    a, b, d, e = docs[:4]
    groups = [[{a}, {b, d}], [{b}, {a, e}], [{e, d}, {a, b}]]

    def order(values):
        return (sum(map(evidence.weight, values)), len(values), sorted(values))

    best = min((set.union(*g) for g in product(*groups)), key=order)
    assert tuple(sorted(best)) == evidence.optimize(groups)
    stress = [
        [{("transcript", "row", str(i))}, {("call_record", "row", str(i))}]
        for i in range(550)
    ]
    assert len(evidence.optimize(stress)) == 550
    assert evidence.optimize([]) == ()
    with pytest.raises(ValueError):
        evidence.optimize([[set()]])


def test_semantics_of_missing_and_conflicting():
    pt = {"status": "VIOLATION", "reason": "no_matching_event_on_trace", "anchor": 1}
    assert evidence.gate("R05", pt) == "UNKNOWN"
    assert evidence.gate("R18", pt | {"reason": "nonpositive_terms"}) == "VIOLATION"
    assert evidence.gate("R06", pt, negative=True) == "VIOLATION"
    assert (
        evidence.gate("R06", pt | {"status": "SATISFIED"}, negative=True) == "UNKNOWN"
    )
    assert evidence.gate("R04", pt | {"status": "SATISFIED"}) == "UNKNOWN"
    assert evidence.summarize(["SATISFIED", "CONFLICT", "VIOLATION"]) == "CONFLICT"
    assert evidence.options(
        "R05",
        pt
        | {
            "supported": "UNKNOWN",
            "structural_warning": ["multiple"],
            "absence_dependent": True,
        },
    ) == [{("link_register", "row", "1"), ("log_coverage", "application", "timeline")}]


def test_view_does_not_interpret_html():
    logs = {"</script><img>": linked()}
    body = workflow.run(logs, "f")
    page = view.page(logs, body)
    assert (
        b"</script><img>" not in page
        and b"__PAYLOAD__" not in page
        and b"\\u003c" in page
    )


def test_sensitivity_and_aliases():
    xs = linked()
    logs = {"one": xs}
    events = workflow.observations(xs)
    import io

    out = experiment.bridges(logs, io.StringIO())
    assert out["counts"]["plausible_wrong_link"]["R14"]["KG_return"]["abstentions"] == 1
    assert out["counts"]["joint_wrong_link"]["R14"]["KG_return"]["wrong_path"] == 1
    with pytest.raises(ValueError):
        experiment.cohort({"other": events}, logs, False)


@pytest.mark.parametrize(
    "lag, expected", [(30 * m.DAY, "SATISFIED"), (30 * m.DAY + 1, "UNKNOWN")]
)
def test_cancellation_applies_to_each_still_open_offer(lag, expected):
    xs = [
        row(10, m.CREATE, "closed", 1),
        row(20, m.CANCEL, "done", 2, "closed"),
        row(21, m.CREATE, "active", 3),
        row(22, "A_Cancelled", "application", 4),
        row(23, m.CANCEL, "off", 4 + lag, "active"),
        row(24, m.CREATE, "new", 5 + lag),
    ]
    probes = workflow.inspect(xs, "f", m.MAIN)["additional_evidence"]
    assert [p["owner"] for p in probes["R22"]] == ["active"]
    assert probes["R22"][0]["status"] == expected
    assert probes["R11"][0]["status"] == "SATISFIED"
    xs[1]["_position"] = 400
    xs[4][TIME] = None
    assert (
        workflow.inspect(xs, "f", m.MAIN)["additional_evidence"]["R11"][0]["status"]
        == "UNKNOWN"
    )
