"""Offline regression on the three citation samples and two norm samples of v10.2.

Run from the repository root. Rebuild the graphs in a temporary directory.
Keep the original labels, archived reports and review decisions untouched.
"""

import argparse
import hashlib
import json
import sys
import tempfile
from pathlib import Path

from lawkg import bench, capability, review
from v10 import __main__ as cli
from v10 import importing

SAMPLES = Path(__file__).resolve().parent / "iciit2027/handoff/bang-chung/v102"
SOURCES = {
    "32011L0083.fmx4.zip": "1a038e45793a298159dc9df9c177939fb106a9eda6218aa8ea46fc38e2fca305",
    "32014L0017.xhtml": "35ad8928b09e318cef20338b96d984b70931746caea6c3a93a1ca36325747fa8",
    "32023L2225.fmx4.zip": "fb363e9e03c1444fd328deaee125833b01681be97b540a41f0407a87deabbc24",
}


def sample_scores(folder: Path) -> dict:
    # Reuse the handoff's readers. Their command-line entry points overwrite
    # the original reports, so only call their scoring functions.
    sys.path.insert(0, str(SAMPLES))
    try:
        import cham_dan_chieu as citations
        import cham_quy_pham as norms
        import sinh_quy_pham as author
    finally:
        sys.path.remove(str(SAMPLES))
    labels, predictions, groups, details = {}, {}, {}, {}
    for label, _ in citations.SAMPLES:
        rows = citations.load("nhan/" + label)
        found = citations.today(rows, folder)
        # Score each annotated example once, preserving sample identity.
        labels.update({(label, key): value for key, value in rows.items()})
        predictions.update({(label, key): value for key, value in found.items()})
        groups[label] = bench.score(rows, found)
        details[label] = bench.differences(rows, found)
    report = {
        "citations": bench.score(labels, predictions),
        "by_sample": groups,
        "citation_differences": details,
        "distinct_sentences": len({key for _, key in labels}),
        "norms": {},
    }
    for output, blind in norms.SAMPLES.values():
        frozen = json.loads((SAMPLES / output).read_text(encoding="utf8"))
        drafts = author.drafts(folder / (frozen["văn bản"] + ".fmx4.zip"))
        rows = []
        operators = {}
        for sample in frozen["đầu ra"]:
            key = sample["id"]
            item = drafts[key]
            a, b = sample["quote"], item["quote"]
            if not (a.startswith(b) or b.startswith(a)):
                raise ValueError(f"Changed sample identity: {key}")
            rows.append({"id": key, **item})
            norm = {"quote": b, **item["may"]}
            if norm["kind"] in ("order", "window"):
                operators[key] = {"operator": capability.operator(norm), "reason": capability.refusal(norm)}
        destination = folder / output
        destination.write_text(json.dumps({"đầu ra": rows}, ensure_ascii=False), encoding="utf8")
        report["norms"][frozen["văn bản"]] = {
            "operators_before_mapping": operators,
            "scores": norms.score(str(destination), blind),
        }
    return report


def run(files: Path, output: Path) -> None:
    with tempfile.TemporaryDirectory() as temp:
        folder = Path(temp).resolve()
        for name, digest in SOURCES.items():
            data = (files / name).read_bytes()
            if hashlib.sha256(data).hexdigest() != digest:
                raise ValueError(f"Unexpected source version: {name}")
            importing.save(importing.read(data, digest), folder / name)
        report = {
            "sample": "development, seen examples, model labels, no legal validation",
            "v10": cli.code_digest(),
            "lawkg": review.code_digest(),
            "sources": SOURCES,
            **sample_scores(folder),
        }
    with output.open("x", encoding="utf8") as target:
        json.dump(report, target, indent=2, ensure_ascii=False)
        target.write("\n")
    print(report["citations"]["may switch the target off"])
    for law, result in report["norms"].items():
        print(law, result["scores"]["kind"]["đúng, mọi câu"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sources", type=Path)
    parser.add_argument("report", type=Path)
    args = parser.parse_args()
    run(args.sources, args.report)
