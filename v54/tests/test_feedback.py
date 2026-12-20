"""Synthetic traces only. No registry, source events or responses from people."""

import json
from copy import deepcopy

import pytest

from v5.graph import (
    ACCEPT,
    ACT,
    CANCEL,
    CASE,
    CREATE,
    CREATED,
    DEV_SHA,
    LIFE,
    ONLINE,
    SENT,
    TIME,
    encode,
    key,
    sha,
)
from v40.provenance import trace
from v52.controls import UNK, YES
from v53.policy import assess
from v54 import feedback as f
from v54.routing import route


def event(eid, act, day, owner=None):
    row = {
        CASE: "test-case",
        "EventID": eid,
        ACT: act,
        TIME: f"2020-01-{day:02}T00:00:00Z",
        LIFE: "complete",
    }
    return row | ({"OfferID": owner} if owner else {})


def example(tmp_path, monkeypatch, code="R12", *, extra=(), task=0):
    if code == "R12":
        rows = [event("validate", "A_Validating", 4)]
        witness = event("independent", "W_Call after offers", 3)
    elif code == "R20":
        rows = [event("app", "A_Create Application", 1) | {f.AMOUNT: 0}]
        witness = {CASE: "test-case", "EventID": "app", f.AMOUNT: 10}
    else:
        rows = [event("offer", CREATE, 1), event("created", CREATED, 2, "offer")]
        if code == "R07":
            rows.append(event("accepted", ACCEPT, 5, "offer"))
        if code == "R15":
            rows.append(event("cancel", "A_Cancelled", 17))
        if code == "R16":
            rows.append(event("cancel", CANCEL, 5, "offer"))
        witness = event("independent", SENT, 3, "offer")
    rows.extend(extra)
    logs = {"test-case": rows, "other": [event("foreign", CREATE, 1) | {CASE: "other"}]}
    initial = deepcopy(logs)

    def load(split, confirmed):
        assert (split, confirmed) == ("dev", False)
        return logs, {"split": split, "source": DEV_SHA}

    monkeypatch.setattr(f.release, "load", load)
    before = assess(rows)
    tasks = route(rows)[1][code]["tasks"]
    pair = {
        "rule": code,
        "case_key": f.c.key("test-case"),
        "view_key": f.c.key("test-case", trace(rows)),
        "proof_digest": key(before["details"]),
        "state": before["decisions"][code],
        "trace_flag": True,
        "tasks": tasks,
    }
    dev = tmp_path / "dev"
    dev.mkdir()
    queue = dev / "queue.jsonl"
    original = encode(pair).encode()
    queue.write_bytes(original)
    (dev / "manifest.json").write_bytes(
        encode({"split": "dev", "files": {"queue.jsonl": sha(original)}}).encode()
    )
    fact = {k: (pair | tasks[task])[k] for k in f.ADDRESS}
    fact.update(document="private-document", witness=witness)
    register = {"source_sha256": DEV_SHA, "issuer": "test-issuer", "facts": [fact]}
    reply = {"reviewer": "test-reader", "documents": ["private-document"]}
    output = tmp_path / "output"

    def submit(digest=None):
        source, response = tmp_path / "register.json", tmp_path / "reply.json"
        source.write_bytes(encode(register).encode())
        pin = digest or sha(source.read_bytes())
        response.write_bytes(encode({"register_sha256": pin} | reply).encode())
        summary = f.run(dev, output, source, pin, response, "a" * 64)
        assert summary == json.loads((output / "summary.json").read_bytes())
        audit = (output / "audit.jsonl").read_bytes()
        assert sha(audit) == summary["audit_sha256"]
        assert b"private-document" not in audit and b"test-case" not in audit
        assert queue.read_bytes() == original and logs == initial
        return summary, json.loads(audit)

    return register, reply, submit


@pytest.mark.parametrize("code", ["R05", "R07", "R09", "R12", "R15", "R16"])
def test_only_bound_pair_published_and_cited(tmp_path, monkeypatch, code):
    _, _, submit = example(tmp_path, monkeypatch, code)
    summary, audit = submit()
    assert summary["submitted_pairs"] == summary["verified_pairs"] == 1
    assert audit["rule"] == code and audit["before"] == UNK and audit["after"] == YES
    assert audit["after_proof_digest"] != audit["proof_digest"]
    assert audit["documents"][0]["event"] in audit["detail"]["citations"][0]
    assert audit["legal_verdict"] is None
    with pytest.raises(FileExistsError):
        submit()


def test_one_contact_after_first_activation_does_not_close_pair(tmp_path, monkeypatch):
    early = event("early", "A_Validating", 2)
    _, _, submit = example(tmp_path, monkeypatch, extra=[early], task=1)
    summary, audit = submit()
    assert audit["after"] == UNK and summary["remaining_submitted_pairs"] == 1
    assert audit["proof_digest"] != audit["after_proof_digest"]


def test_two_documents_can_yield_only_one_cited_contact(tmp_path, monkeypatch):
    later = event("later", "A_Validating", 6)
    register, reply, submit = example(tmp_path, monkeypatch, extra=[later])
    second = json.loads((tmp_path / "dev/queue.jsonl").read_bytes())["tasks"][1]
    fact = register["facts"][0] | {
        "anchor": second["anchor"],
        "event": second["event"],
        "document": "another-document",
        "witness": event("supplement2", "W_Call after offers", 5),
    }
    register["facts"].append(fact)
    reply["documents"].append(fact["document"])
    summary, audit = submit()
    assert summary["verification_scope"] == "conditional_symbolic_replay"
    assert audit["after"] == YES
    docs = audit["documents"]
    assert all(d["supplemental_event_uid"] for d in docs)
    assert [d["cited_for_bound_anchor"] for d in docs] == [True, False]


@pytest.mark.parametrize(
    "amount,comparison", [(0, "amount_matches"), (10, "amount_disagrees")]
)
def test_declared_amount_only_reconciled(tmp_path, monkeypatch, amount, comparison):
    register, _, submit = example(tmp_path, monkeypatch, "R20")
    register["facts"][0]["witness"][f.AMOUNT] = amount
    summary, audit = submit()
    assert audit["after"] == UNK and summary["verified_pairs"] == 0
    assert audit["proof_digest"] == audit["after_proof_digest"]
    assert audit["documents"][0]["outcome"] == comparison


def test_conflicting_dispatch_does_not_replace_original(tmp_path, monkeypatch):
    online = event("recorded", ONLINE, 4, "offer")
    _, _, submit = example(tmp_path, monkeypatch, "R05", extra=[online])
    _, audit = submit()
    assert audit["documents"][0]["outcome"] == "dispatch_needs_reconciliation"
    assert audit["proof_digest"] == audit["after_proof_digest"]
    assert audit["after"] == UNK


@pytest.mark.parametrize(
    "target,change",
    [
        ("fact", {"proof_digest": "0" * 64}),
        ("fact", {"case_key": f.c.key("other")}),
        ("fact", {"view_key": "0" * 64}),
        ("fact", {"rule": "R05"}),
        ("fact", {"source": "dispatch"}),
        ("fact", {"event": "other"}),
        ("fact", {"anchor": True}),
        ("fact", {"anchor": 2}),
        ("witness", {CASE: "other"}),
        ("witness", {"EventID": "foreign"}),
        ("witness", {"EventID": "validate"}),
        ("witness", {TIME: "2020-01-04T00:00:00Z"}),
        ("witness", {TIME: "2020-01-03T00:00:00"}),
        ("witness", {LIFE: "ate_abort"}),
        ("witness", {ACT: "W_Call incomplete files"}),
        ("reply", {"documents": ["unknown"]}),
        ("reply", {"register_sha256": "stale"}),
        ("reply", {"decision": YES}),
        ("reply", {"reviewer": "TEST-ISSUER"}),
        ("register", {"source_sha256": "another"}),
    ],
)
def test_fail_closed_before_publication(tmp_path, monkeypatch, target, change):
    register, reply, submit = example(tmp_path, monkeypatch)
    fact = register["facts"][0]
    records = {
        "register": register,
        "reply": reply,
        "fact": fact,
        "witness": fact["witness"],
    }
    records[target].update(change)
    with pytest.raises(ValueError):
        submit()
    assert not (tmp_path / "output").exists()


@pytest.mark.parametrize(
    "code,change",
    [
        ("R05", {"OfferID": "wrong"}),
        ("R05", {ACT: ONLINE}),
        ("R15", {TIME: "2020-01-02T23:59:59Z"}),
        ("R20", {"EventID": "substitute"}),
        ("R20", {f.AMOUNT: True}),
    ],
)
def test_wrong_owner_channel_deadline_or_application(
    tmp_path, monkeypatch, code, change
):
    register, _, submit = example(tmp_path, monkeypatch, code)
    register["facts"][0]["witness"].update(change)
    with pytest.raises(ValueError):
        submit()
    assert not (tmp_path / "output").exists()


def test_pin_and_duplicate_rejection(tmp_path, monkeypatch):
    register, _, submit = example(tmp_path, monkeypatch)
    with pytest.raises(ValueError, match="hash mismatch"):
        submit("0" * 64)
    register["facts"].append(deepcopy(register["facts"][0]))
    with pytest.raises(ValueError, match="Duplicate"):
        submit()
    with pytest.raises(ValueError, match="Duplicate"):
        f._parse(b'{"issuer":1,"issuer":2}')
    assert not (tmp_path / "output").exists()


def test_modified_queue_never_reaches_dev_loader(tmp_path, monkeypatch):
    _, _, submit = example(tmp_path, monkeypatch)
    monkeypatch.setattr(f.release, "load", lambda *args: pytest.fail("unexpected read"))
    (tmp_path / "dev" / "queue.jsonl").write_bytes(b"{}")
    with pytest.raises(ValueError, match="Queue changed"):
        submit()
    assert not (tmp_path / "output").exists()


def test_wrong_offer_even_when_same_case(tmp_path, monkeypatch):
    extra = [event("other-offer", CREATE, 2)]
    register, _, submit = example(tmp_path, monkeypatch, "R09", extra=extra)
    register["facts"][0]["witness"]["OfferID"] = "other-offer"
    with pytest.raises(ValueError, match="Wrong offer"):
        submit()
    assert not (tmp_path / "output").exists()
