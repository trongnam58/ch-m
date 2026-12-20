"""Synthetic end-to-end checks of the local evidence interface."""

import json
from copy import deepcopy

import pytest

from v5.graph import (
    ACCEPT,
    ACT,
    CASE,
    CREATE,
    CREATED,
    DEV_SHA,
    LIFE,
    ONLINE,
    PENDING,
    SENT,
    TIME,
    encode,
    sha,
)
from v40.provenance import trace
from v52.controls import NO, UNK, YES
from v55 import feedback as f
from v55 import policy

CID = "synthetic-only"
CALL = "W_Call after offers"


def event(eid, activity, day, owner=None):
    row = {
        CASE: CID,
        "EventID": eid,
        ACT: activity,
        LIFE: "complete",
        TIME: f"2020-01-{day:02}T00:00:00Z",
    }
    return row | ({"OfferID": owner} if owner else {})


def application():
    return [event("app", policy.APP, 2), event("offer", CREATE, 3)]


def accepted(score=7):
    rows = application()
    rows[1].update(OfferedAmount=200, CreditScore=score, Selected=False)
    return [
        *rows,
        event("other-offer", CREATE, 4),
        event("yes", ACCEPT, 6, "offer"),
        event("pending", PENDING, 7),
    ]


class Batch:
    """Construct a private queue, mock the dev loader and submit through run()."""

    def __init__(self, root, monkeypatch, rows):
        self.dir = root / "dev"
        self.dir.mkdir()
        self.logs = {
            CID: rows,
            "other": [event("foreign", CREATE, 1) | {CASE: "other"}],
        }
        self.initial = deepcopy(self.logs)

        def load(split, confirmed):
            assert (split, confirmed) == ("dev", False)
            return self.logs, {"split": split, "source": DEV_SHA}

        monkeypatch.setattr(f.release, "load", load)
        self.view = f.c.key(CID, trace(rows))
        self.queue = {
            k: dict(item, case_key=f.c.key(CID), view_key=self.view)
            for k, item in policy.assess(rows)["pending"].items()
        }
        self.original = "".join(encode(q) + "\n" for q in self.queue.values()).encode()
        (self.dir / "queue.jsonl").write_bytes(self.original)
        manifest = {"split": "dev", "files": {"queue.jsonl": sha(self.original)}}
        (self.dir / "manifest.json").write_bytes(encode(manifest).encode())
        self.facts = []
        self.output = root / "out"

    def address(self, code, source, index=0):
        pair = self.queue[code]
        task = [t for t in pair["tasks"] if t["source"] == source][index]
        return {k: (pair | task)[k] for k in f.LOCATION}

    def add(self, source, witness, *codes):
        fact = {
            "document": "private-ref-" + str(len(self.facts)),
            "source": source,
            "witness": witness,
            "addresses": [self.address(code, source) for code in codes],
        }
        self.facts.append(fact)
        return fact

    def certify(self, code):
        certificate = {
            CASE: CID,
            "scope": "complete_case",
            "complete": True,
            "view_key": self.view,
            "rule": code,
        }
        return self.add("coverage", certificate, code)

    def link(self, *codes):
        witness = {CASE: CID, "EventID": "yes", "OfferID": "offer"}
        return self.add("link_register", witness, *codes)

    def submit(self, digest=None, **reply_fields):
        reg = self.dir.parent / "register.json"
        reply = self.dir.parent / "reply.json"
        body = {"issuer": "test-office", "source_sha256": DEV_SHA, "facts": self.facts}
        reg.write_bytes(encode(body).encode())
        digest = digest or sha(reg.read_bytes())
        selection = {
            "reviewer": "tester",
            "documents": sorted({fact["document"] for fact in self.facts}),
            "register_sha256": digest,
        }
        reply.write_bytes(encode(selection | reply_fields).encode())
        summary = f.run(self.dir, self.output, reg, digest, reply, "a" * 64)
        assert summary == json.loads((self.output / "summary.json").read_bytes())
        audit = (self.output / "audit.jsonl").read_bytes()
        assert sha(audit) == summary["audit_sha256"]
        assert b"private-ref-" not in audit and CID.encode() not in audit
        assert self.logs == self.initial
        assert (self.dir / "queue.jsonl").read_bytes() == self.original
        records = [json.loads(line) for line in audit.splitlines()]
        return summary, {r["rule"]: r for r in records}


@pytest.mark.parametrize("flat", [True, False])
def test_one_document_two_explicit_targets(tmp_path, monkeypatch, flat):
    batch = Batch(
        tmp_path, monkeypatch, application() + [event("made", CREATED, 4, "offer")]
    )
    doc = batch.add("dispatch", event("sent", SENT, 5, "offer"), "R05", "R09")
    if flat:
        addresses = doc.pop("addresses")
        batch.facts = [doc | address for address in addresses]
    summary, audit = batch.submit()
    assert summary["submitted_documents"] == 1
    assert summary["bound_addresses"] == summary["verified_pairs"] == 2
    assert set(audit) == {"R05", "R09"}
    assert all(
        r["after"] == YES and r["supplemental_events"] == 1 for r in audit.values()
    )
    assert all(r["documents"][0]["cited_for_bound_anchor"] for r in audit.values())
    with pytest.raises(FileExistsError):
        batch.submit()


def test_one_document_does_not_close_a_group(tmp_path, monkeypatch):
    batch = Batch(
        tmp_path, monkeypatch, application() + [event("made", CREATED, 4, "offer")]
    )
    assert "R09" in batch.queue
    batch.add("dispatch", event("sent", SENT, 5, "offer"), "R05")
    _, audit = batch.submit()
    assert set(audit) == {"R05"}


def test_repeated_contact_within_pair_only_inserted_once(tmp_path, monkeypatch):
    batch = Batch(
        tmp_path,
        monkeypatch,
        application() + [event("v", "A_Validating", 6), event("v2", "A_Validating", 7)],
    )
    doc = batch.add("call_log", event("contact", CALL, 5), "R12")
    doc["addresses"].append(batch.address("R12", "call_log", 1))
    summary, audit = batch.submit()
    assert summary["bound_addresses"] == 2
    assert audit["R12"]["supplemental_events"] == 1
    assert audit["R12"]["after"] == YES
    assert all(d["cited_for_bound_anchor"] for d in audit["R12"]["documents"])


@pytest.mark.parametrize("call_day", [1, 2, 3, 4, 5, 7, 8])
def test_log_and_supplement_obey_same_floor(tmp_path, monkeypatch, call_day):
    rows = application() + [
        event("sent", SENT, 5, "offer"),
        event("v", "A_Validating", 7),
    ]
    call = event("contact", CALL, call_day)
    assert policy.assess([*rows, call])["decisions"]["R12"] != YES
    batch = Batch(tmp_path, monkeypatch, rows)
    batch.add("call_log", call, "R12")
    with pytest.raises(ValueError):
        batch.submit()
    assert not batch.output.exists()


def test_contact_before_jointly_attested_dispatch_is_rejected(tmp_path, monkeypatch):
    batch = Batch(
        tmp_path, monkeypatch, application() + [event("v", "A_Validating", 7)]
    )
    batch.add("call_log", event("contact", CALL, 4), "R12")
    batch.add("dispatch", event("sent", SENT, 5, "offer"), "R09")
    with pytest.raises(ValueError, match="Call before"):
        batch.submit()


@pytest.mark.parametrize("sent", [ONLINE, SENT])
def test_valid_contact_after_send(tmp_path, monkeypatch, sent):
    rows = application() + [
        event("sent", sent, 5, "offer"),
        event("v", "A_Validating", 7),
    ]
    batch = Batch(tmp_path, monkeypatch, rows)
    batch.add("call_log", event("contact", CALL, 6), "R12")
    _, audit = batch.submit()
    assert audit["R12"]["after"] == YES


@pytest.mark.parametrize("code", ["R03", "R06"])
@pytest.mark.parametrize("coverage,link", [(True, True), (True, False), (False, True)])
def test_multi_offer_requires_both_sources(tmp_path, monkeypatch, code, coverage, link):
    batch = Batch(tmp_path, monkeypatch, accepted())
    if coverage:
        batch.certify(code)
    if link:
        batch.link(code)
    _, audit = batch.submit()
    row = audit[code]
    assert row["after"] == (YES if coverage and link else UNK)
    assert row["coverage_certified"] == coverage
    assert row["links_confirmed"] == int(link)


def test_confirmed_link_is_not_a_status(tmp_path, monkeypatch):
    batch = Batch(tmp_path, monkeypatch, accepted())
    batch.link("R14", "R17", "R19")
    summary, audit = batch.submit()
    assert audit["R14"]["after"] == audit["R17"]["after"] == YES
    assert audit["R19"]["after"] == NO
    assert summary["violation_pairs"] == 1
    assert summary["submitted_documents"] == 1
    assert summary["bound_addresses"] == 3


def test_zero_score_needs_reconciliation(tmp_path, monkeypatch):
    batch = Batch(tmp_path, monkeypatch, accepted(score=0))
    batch.link("R17")
    batch.add(
        "credit_register", {CASE: CID, "EventID": "offer", "CreditScore": 88}, "R17"
    )
    _, audit = batch.submit()
    assert audit["R17"]["after"] == UNK
    assert audit["R17"]["documents"][1]["outcome"] == "credit_disagrees"


def test_nonpositive_request_no_overwrite(tmp_path, monkeypatch):
    batch = Batch(
        tmp_path, monkeypatch, [event("app", policy.APP, 2) | {policy.AMOUNT: 0}]
    )
    batch.add("application", {CASE: CID, "EventID": "app", policy.AMOUNT: 5000}, "R20")
    _, audit = batch.submit()
    assert audit["R20"]["after"] == UNK
    assert audit["R20"]["documents"][0]["outcome"] == "amount_disagrees"


@pytest.mark.parametrize(
    "change",
    [
        {"rule": "R02"},
        {"scope": "all_cases"},
        {"view_key": "stale"},
        {"complete": 1},
        {"complete": False},
        {CASE: "other"},
        {"status": YES},
    ],
)
def test_scope_integrity(tmp_path, monkeypatch, change):
    batch = Batch(tmp_path, monkeypatch, accepted())
    batch.certify("R03")["witness"].update(change)
    with pytest.raises(ValueError):
        batch.submit()
    assert not batch.output.exists()


@pytest.mark.parametrize(
    "change",
    [
        {"event": "foreign"},
        {"anchor": True},
        {"case_key": f.c.key("other")},
        {"view_key": "stale"},
        {"proof_digest": "stale"},
        {"rule": "R09"},
    ],
)
def test_activation_lineage(tmp_path, monkeypatch, change):
    batch = Batch(tmp_path, monkeypatch, accepted())
    batch.link("R14")["addresses"][0].update(change)
    with pytest.raises(ValueError):
        batch.submit()
    assert not batch.output.exists()


@pytest.mark.parametrize(
    "change",
    [
        {"OfferID": "other-offer"},
        {"EventID": "pending"},
        {CASE: "other"},
    ],
)
def test_link_must_match_actual_acceptance(tmp_path, monkeypatch, change):
    batch = Batch(tmp_path, monkeypatch, accepted())
    batch.link("R14")["witness"].update(change)
    with pytest.raises(ValueError):
        batch.submit()


def test_conflicting_reuse_and_pin(tmp_path, monkeypatch):
    batch = Batch(
        tmp_path, monkeypatch, application() + [event("made", CREATED, 4, "offer")]
    )
    batch.add("dispatch", event("sent", SENT, 5, "offer"), "R05")
    with pytest.raises(ValueError, match="hash mismatch"):
        batch.submit("0" * 64)
    with pytest.raises(ValueError, match="schema"):
        batch.submit(decision=YES)
    with pytest.raises(ValueError, match="Missing document"):
        batch.submit(documents=[])
    batch.add("dispatch", event("sent", SENT, 6, "offer"), "R09")
    with pytest.raises(ValueError, match="Conflicting event"):
        batch.submit()
    assert not batch.output.exists()


def test_coverage_is_bound_to_original_view(tmp_path, monkeypatch):
    batch = Batch(tmp_path, monkeypatch, accepted())
    batch.certify("R03")
    batch.link("R03")
    batch.add("dispatch", event("sent", SENT, 5, "offer"), "R07")
    with pytest.raises(ValueError, match="Contradictory coverage"):
        batch.submit()
    assert not batch.output.exists()


def test_synthetic_source_cannot_cross_into_real_entrypoint(tmp_path, monkeypatch):
    batch = Batch(tmp_path, monkeypatch, accepted())
    batch.link("R14")
    source = "test-source"
    body = {"issuer": "test-office", "source_sha256": source, "facts": batch.facts}
    raw = encode(body).encode()
    reply = encode(
        {
            "reviewer": "tester",
            "documents": ["private-ref-0"],
            "register_sha256": sha(raw),
        }
    ).encode()
    groups, _, _ = f._intake(raw, sha(raw), reply, source_sha256=source)
    assert list(groups) == [(f.c.key(CID), "R14")]
    with pytest.raises(ValueError, match="Wrong source snapshot"):
        f._intake(raw, sha(raw), reply)


def test_no_cross_export_supplement_id(tmp_path, monkeypatch):
    batch = Batch(
        tmp_path, monkeypatch, application() + [event("v", "A_Validating", 7)]
    )
    batch.add("call_log", event("foreign", CALL, 6), "R12")
    with pytest.raises(ValueError, match="already recorded"):
        batch.submit()


@pytest.mark.parametrize("code", ["R03", "R06"])
def test_later_offer_does_not_create_earlier_link_ambiguity(
    tmp_path, monkeypatch, code
):
    rows = accepted()
    rows[2] = event("other-offer", CREATE, 8)
    batch = Batch(tmp_path, monkeypatch, rows)
    assert all(t["source"] != "link_register" for t in batch.queue[code]["tasks"])
    batch.certify(code)
    _, audit = batch.submit()
    assert audit[code]["after"] == YES


@pytest.mark.parametrize("day", [7, 8])
def test_cannot_use_offer_creation_when_only_dispatch_is_late(
    tmp_path, monkeypatch, day
):
    rows = application() + [event("v", "A_Validating", 7)]
    sent, call = event("sent", SENT, day, "offer"), event("contact", CALL, 6)
    assert policy.assess([*rows, sent, call])["decisions"]["R12"] != YES
    batch = Batch(tmp_path, monkeypatch, rows)
    batch.add("dispatch", sent, "R09")
    batch.add("call_log", call, "R12")
    with pytest.raises(ValueError, match="Call before"):
        batch.submit()
