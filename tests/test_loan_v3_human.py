"""The study fixture contains no private observations and never needs an encoder."""

import argparse
import csv
import json

import pytest

from src.loan_v3 import human


def invoke(command, *args):
    parser = argparse.ArgumentParser()
    human.register(parser.add_subparsers(required=True))
    ns = parser.parse_args([command, *map(str, args)])
    assert ns.handler(ns) == 0


def make_queue(tmp_path):
    def event(owner, number, activity="O_Create Offer", score=None):
        return {
            "activity": activity,
            "time": f"2016-01-01T00:00:0{number}Z",
            "lifecycle": "complete",
            "event_id": str(number),
            "offer_id": owner,
            "raw_offer_id": owner,
            "score": score,
            "decision": "machine-only",
        }

    positive = event("x", 0, score=700)
    zero = event("y", 1, score=0)
    x_accept = event("x", 2, "O_Accepted")
    data = {
        "a": [positive, zero, x_accept, event("y", 3, "O_Accepted")],
        "b": [positive, event("x", 1, score=0), x_accept],
        "c": [positive, event(None, 1, "O_Accepted")],
        "d": [positive, event("x", 1, score=100), x_accept],
        "e": [positive],
    }
    path = tmp_path / "queue.jsonl"
    with path.open("w", encoding="utf8") as f:
        for key, events in data.items():
            f.write(
                json.dumps(
                    {
                        "case_id": key,
                        "events": events,
                        "offers": [{"offer_id": "x", "private": "machine-only"}]
                        + ([{"offer_id": "y"}] if key == "a" else []),
                        "observations": [{"machine": "v2"}],
                        "assistance": [{"machine": "v3"}],
                    }
                )
                + "\n"
            )
    return path


EXPECTED = {
    ("a", "2"): ("positive", "0 2"),
    ("a", "3"): ("zero", "1 3"),
    ("b", "2"): ("conflict", "0 1 2"),
    ("c", "1"): ("uncertain", "1"),
    ("d", "2"): ("positive", "0 2"),
}


def start(tmp_path, baseline="v2", people=("r1", "r2")):
    folder = tmp_path / "study"
    invoke(
        "human-prepare",
        "--queue",
        make_queue(tmp_path),
        "--budget-seconds",
        10,
        "--out",
        folder,
        "--baseline",
        baseline,
        "--reviewers",
        *people,
        "--references",
        "g1",
        "g2",
        "--adjudicator",
        "g3",
    )
    return folder


def read(path):
    return json.loads(path.read_text(encoding="utf8"))


def edit(form, change):
    path = form / "answers.csv"
    with path.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        rows = list(reader)
        fields = reader.fieldnames
    for i, r in enumerate(rows):
        change(r, i)
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def fill(row, _):
    row["answer"], row["evidence_rows"] = EXPECTED[row["case_id"], row["trigger_row"]]
    row["basis"] = "verified on synthetic log"
    if "seconds" in row:
        row["seconds"] = "1.25"
    elif row["case_id"] == "d":
        row["evidence_rows"] = "0 2|1 2"


def refs(folder):
    for name in ("reference_1", "reference_2"):
        edit(folder / name, fill)


def begin(folder):
    refs(folder)
    invoke("human-adjudicate", "--study", folder)
    invoke("human-seal", "--study", folder)
    for key in read(folder / "design.json")["packets"]:
        edit(folder / key, fill)


def score(folder, *options):
    out = folder.parent / "results.json"
    invoke("human-score", "--study", folder, "--out", out, *options)
    return read(out)


@pytest.mark.parametrize("baseline", ["v2", "raw"])
def test_blind_paired_design_and_application_not_trigger_units(tmp_path, baseline):
    folder = start(tmp_path, baseline)
    d = read(folder / "design.json")
    assert d["applications"] == 4 and d["excluded_no_acceptance"] == 1
    seen = set()
    for key in [*d["reference_packets"], *d["packets"]]:
        text = (folder / key / "evidence.jsonl").read_text()
        assert "machine-only" not in text
        if key.startswith("reference"):
            assert "assistance" not in text and "observations" not in text
            continue
        record = d["packets"][key]
        assert ("assistance" in text) == (record["arm"] == "assisted")
        assert ("observations" in text) == (
            baseline == "v2" or record["arm"] == "assisted"
        )
        for record_json in text.splitlines():
            item = json.loads(record_json)
            unit = record["reader"], item["case_id"]
            assert unit not in seen
            seen.add(unit)
    assert len(seen) == 8
    begin(folder)
    valid = read(folder / "gold.sha256")
    with pytest.raises(ValueError, match="fingerprint"):
        score(folder, "--gold-sha256", "bogus")
    report = score(
        folder,
        "--gold-sha256",
        valid,
        "--design-sha256",
        read(folder / "design.sha256"),
    )
    assert report["interpretation"] == "exploratory_pilot"
    assert report["reference"]["adjudicated"] == 0
    assert report["reference"]["agreement_on_answer"] == 5
    for arm in report["arms"].values():
        assert arm["correct_applications"] == 4 and arm["triggers"] == 5
        assert arm["correct_applications_per_allocated_hour"] == 720
        assert arm["allocated_seconds"] == 20
    with pytest.raises(FileExistsError):
        score(folder)


def test_disputes_are_resolved_and_frozen_before_readers(tmp_path):
    folder = start(tmp_path)
    refs(folder)

    def disagree(r, _):
        if r["case_id"] == "c":
            r.update(answer="positive", evidence_rows="0 1")
        if r["case_id"] == "d":
            r.update(evidence_rows="1 2")

    edit(folder / "reference_2", disagree)
    invoke("human-adjudicate", "--study", folder)
    with pytest.raises(ValueError, match="answer"):
        invoke("human-seal", "--study", folder)
    edit(folder / "adjudication", fill)
    invoke("human-seal", "--study", folder)
    assert read(folder / "gold.json")["adjudicated"] == 2
    edit(folder / "adjudication", lambda row, i: row.update(basis="changed"))
    with pytest.raises(ValueError, match="after sealing"):
        score(folder)


def test_timeout_wrong_confidence_and_alternative_support(tmp_path):
    folder = start(tmp_path, people=("r1", "r2", "r3", "r4"))
    begin(folder)
    d = read(folder / "design.json")

    def change(row, _):
        if row["case_id"] == "a" and row["trigger_row"] == "3":
            row.update(answer="", evidence_rows="", basis="", seconds="8.75")
        if row["case_id"] == "c":
            row.update(answer="positive", evidence_rows="0 1")
        if row["case_id"] == "d":
            row.update(evidence_rows="1 2")
        if row["case_id"] == "b":
            row.update(evidence_rows="0 2")

    for key, record in d["packets"].items():
        if record["arm"] == "baseline":
            edit(folder / key, change)
    report = score(folder)
    arm = report["arms"]["baseline"]
    assert arm["incomplete_applications"] == arm["timeouts"] == 1
    assert arm["applications_with_missed_zero"] == 1
    assert arm["applications_with_unsupported_definite_answer"] == 1
    assert arm["answer_matches_with_wrong_evidence"] == 1
    assert arm["correct_applications"] == 1
    assert report["paired"]["gained_correct"] == 3
    assert report["multiple_offers"]["baseline"]["applications"] == 1


@pytest.mark.parametrize(
    "problem",
    [
        "id",
        "evidence",
        "viewer",
        "reference",
        "overrun",
        "unauthorized",
        "orphan",
        "nan",
        "skip",
    ],
)
def test_reject_tampering_and_unscorable_input(tmp_path, problem):
    folder = start(tmp_path)
    begin(folder)
    key = next(iter(read(folder / "design.json")["packets"]))
    if problem == "evidence":
        (folder / key / "evidence.jsonl").write_text("{}\n")
    elif problem == "viewer":
        (folder / key / "evidence.html").write_text("altered")
    elif problem == "reference":
        edit(folder / "reference_2", lambda row, i: row.update(basis="altered"))
    else:
        fields = {
            "id": {"reader": "bogus"},
            "overrun": {"seconds": 11},
            "nan": {"seconds": "nan"},
            "orphan": {"evidence_rows": "999999"},
            "unauthorized": {"answer": "accepted"},
            "skip": {"answer": "", "evidence_rows": "", "basis": "", "seconds": "2.2"},
        }
        edit(folder / key, lambda row, i: row.update(fields[problem]))
    with pytest.raises(ValueError):
        score(folder)
    assert not (folder.parent / "results.json").exists()


def test_refuses_role_overlap_and_premature_answers(tmp_path):
    with pytest.raises(ValueError, match="Distinct"):
        start(tmp_path, people=("G1", "r2"))
    folder = start(tmp_path)
    refs(folder)
    edit(folder / "reader_1/period_1", fill)
    with pytest.raises(ValueError, match="before reviewer"):
        invoke("human-adjudicate", "--study", folder)


def test_verified_queue_and_escaped_viewer(tmp_path):
    from src.loan_v3 import common, queue

    source = tmp_path / "source"
    source.mkdir()
    data = make_queue(source)
    data.write_text(
        data.read_text().replace("O_Create Offer", "<script>fake()</script>")
    )
    for name in queue.OUTPUTS:
        if name != data.name:
            (source / name).write_text("synthetic")
    common.seal(source, "queue")
    folder = tmp_path / "work"
    opts = [
        "human-prepare",
        "--queue",
        data,
        "--reviewers",
        "p",
        "q",
        "--references",
        "x",
        "y",
        "--adjudicator",
        "z",
        "--out",
    ]
    with pytest.raises(ValueError, match="outside"):
        invoke(*opts, source / "wrong")
    invoke(*opts, folder)
    assert read(folder / "design.json")["verified_queue"] is True
    html = (folder / "reference_2/evidence.html").read_text(encoding="utf8")
    assert (
        "<script>" not in html
        and "&lt;script&gt;" in html
        and "machine-only" not in html
    )
    data.write_text("{}")
    with pytest.raises(ValueError, match="fingerprint"):
        invoke(*opts, tmp_path / "second")


def test_no_partial_credit_for_unfinished_applications(tmp_path):
    folder = start(tmp_path)
    begin(folder)
    for key, packet in read(folder / "design.json")["packets"].items():
        if packet["arm"] == "assisted":
            edit(
                folder / key,
                lambda r, i: r.update(
                    answer="",
                    basis="",
                    evidence_rows="",
                    seconds="10" if i == 0 else "",
                ),
            )
    result = score(folder)
    arm = result["arms"]["assisted"]
    assert arm["timeouts"] == 5 and arm["applications_with_missed_zero"] == 1
    assert arm["correct_applications_per_allocated_hour"] == 0
    assert arm["incomplete_applications"] == result["paired"]["lost_correct"] == 4


def test_missing_lifecycle_remains_in_population_and_start_is_not_a_second_trigger():
    queue = {
        "case_id": "a",
        "offers": [],
        "observations": [],
        "assistance": [],
        "events": [
            {"activity": "O_Accepted", "lifecycle": life}
            for life in ("start", " COMPLETE ", None, "n/a", "cancel")
        ],
    }
    cases, excluded = human._source([queue])
    assert excluded == 0
    assert cases[0][0]["triggers"] == [1, 2, 3]
