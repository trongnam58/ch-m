"""Replay an isolated study from a prior pilot directory. Never opens a live client."""

import argparse
import json
import shutil
from collections import Counter
from pathlib import Path
from unittest.mock import patch

from lawkg import review, source
from v10 import __main__ as cli
from v10 import importing, study
from v90.base import llm


def load(path):
    return json.loads(path.read_text(encoding="utf8"))


def run(before, output):
    plan = load(before / "plan.json")
    original = before / "llm"
    rows = [json.loads(line) for line in (before / "calls.jsonl").read_text(encoding="utf8").splitlines()]
    recorded = {r["request"]: r for r in rows}
    if plan["model"] != llm.MODEL or plan["law"] != load(original / "law.json")["document"]["sha256"]:
        raise ValueError("Pilot document or model differs")
    output.mkdir(exist_ok=False, parents=True)
    shutil.copyfile(original / "law.json", output / "law.json")
    args = [
        "study",
        "--law",
        str(output),
        "--replay-cache",
        str(before / "cache"),
        "--symbolic-readings",
    ]
    for unit in plan["units"]:
        args.extend(["--clause", unit])
    seen = []
    ask = llm.Client.ask

    def hit(client, body, secrets=frozenset()):
        key = llm.digest(body)
        if client.limit != 0 or key not in recorded:
            raise AssertionError("Unrecorded or live request")
        reply = ask(client, body, secrets)
        if any(reply[k] != recorded[key][k] for k in ("input", "output", "ms")):
            raise ValueError("Cache usage differs from recorded request")
        seen.append(key)
        return reply

    with patch.object(llm.Client, "ask", hit):
        if cli.main(args):
            raise RuntimeError("Study failed")

    def total(ids):
        return {
            "requests": len(ids),
            "tasks": dict(Counter(recorded[i]["task"] for i in ids)),
            **{k: sum(recorded[i][k] for i in ids) for k in ("input", "output")},
        }

    def status(state):
        drafts = state["clauses"]
        assert set(drafts) == set(plan["units"])
        compiled = study.compiled(drafts)
        found = study.candidates(drafts, cli._proposed(state, drafts))
        return {
            "norms": sum(len(d["norms"]) for d in drafts.values()),
            "refused": [k for d in drafts.values() for k, v in d["norms"].items() if v["problems"]],
            "raw_first_pass": sum(d["first_try"] for d in drafts.values()),
            "single_response": sum(d["tries"] == 1 for d in drafts.values()),
            "repaired": {
                u: [r["field"] for r in d["repairs"]] for u, d in drafts.items() if d.get("repairs")
            },
            "rules": [r.id for group in compiled.values() for r in group],
            "uncertain": [
                r.id for u, group in compiled.items() for r in group if not study.ask_readings(drafts[u], r)
            ],
            "variants": sum(x["type"] == "reading" for x in found.values()),
            "review_items": len(found),
            "document_required": sum(
                study._evidence(drafts[u], r)["always"] for u, group in compiled.items() for r in group
            ),
        }

    with source.using(importing.load(output)):
        old = load(original / "draft.json")
        new = cli._draft()
        a, b = old["clauses"], new["clauses"]
        results = {
            "model": llm.MODEL,
            "v10": cli.code_digest(),
            "lawkg": review.code_digest(),
            "previous": total(recorded) | status(old),
            "replay": total(set(seen)) | status(new),
            "avoided": total(set(recorded) - set(seen)),
            "same_compiled_rules": study.compiled(a) == study.compiled(b),
            "changed_units": {
                field: [u for u in plan["units"] if a[u].get(field) != b[u].get(field)]
                for field in ("norms", "links", "claims")
            },
            "saved_requests": [
                {"task": r["task"], "unit": r["unit"], "key": k} for k, r in recorded.items() if k not in seen
            ],
            "live_requests": 0,
            "approved_rules": len(cli._form()[0]),
        }
        assert not results["approved_rules"]
        assert all(
            r["type"] != "rule" or not r["decision"] for r in load(output / "review.json")["items"].values()
        )
    for group in load(output / "graph.json").values():
        ids = {n["id"] for n in group["nodes"]}
        assert len(ids) == len(group["nodes"])
        assert all({e["source"], e["target"]} <= ids for e in group["edges"])
    (output / "replay.json").write_text(
        json.dumps(results, indent=2, ensure_ascii=False) + "\n", encoding="utf8"
    )
    print(
        json.dumps(
            {k: v for k, v in results.items() if k != "saved_requests"},
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pilot", type=Path)
    parser.add_argument("output", type=Path)
    options = parser.parse_args()
    run(options.pilot, options.output)
