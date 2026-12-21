"""Re-evaluate the 225 log interventions, changing only R12 of the GitHub arm."""

import json
from collections import defaultdict
from hashlib import sha256
from pathlib import Path

from v52 import controls
from v52.publication import publish
from v83 import benchmark as b
from v83 import release

from . import baseline

INCOMPLETE = {"schedule", "start", "resume", "suspend", "ate_abort"}
GH = b.ARMS.index("github")
R12 = b.CODES.index("R12")


def normalized(rows):
    return [
        e
        for e in rows
        if e.get(controls.ACT) != "W_Call after offers"
        or str(e.get(controls.LIFE)).lower() not in INCOMPLETE
    ]


def predict(logs, saved, selectors):
    upstream = controls.github()
    grouped = defaultdict(list)
    cache = {}
    aligned = {}
    seen = set()
    for name, chosen, _, docs in b.engine.scenarios(logs, "dev"):
        if docs:
            continue
        if name in seen:
            raise ValueError("Duplicate view")
        seen.add(name)
        b.base._selected(name, chosen, selectors)
        for case, (uid, rows) in chosen.items():
            grouped[name].append((case, uid))
            if uid in cache:
                continue
            original = b._prediction(rows, saved.get(uid), lambda: upstream)
            cache[uid] = original
            filtered = normalized(rows)
            revised = original.copy()
            if len(filtered) != len(rows):
                revised[GH, R12] = (
                    b.base.LABEL[upstream(filtered)["R12"]] if filtered else 0
                )
            aligned[uid] = revised
    expected = {"clean"} | {
        f"{f}/{r}/{s}"
        for f in (*b.COMMON, *b.EXTENDED)
        for r in b.faults.RATES
        for s in b.faults.SEEDS
    }
    if seen != expected or not saved.keys() <= cache.keys():
        raise ValueError("Incomplete scenario grid")
    return grouped, cache, aligned


def references(legacy, ledger_sha):
    raw = (legacy / "ledger.jsonl").read_bytes()
    if sha256(raw).hexdigest() != ledger_sha:
        raise ValueError("Changed technical reference")
    return next(
        v["reference"]
        for v in map(json.loads, raw.splitlines())
        if v.get("scenario") == "clean"
    )


def score(logs, data):
    legacy = release._paths("dev")[1]
    _, ledger_sha, saved, selectors = b.base._ledger(legacy)
    print("Replaying dev and the paired lifecycle control...", flush=True)
    grouped, old, new = predict(logs, saved, selectors)
    truth = {
        cid: b.base._encoded(row) for cid, row in references(legacy, ledger_sha).items()
    }
    result = {}
    for scope, families in (
        ("clean", ("clean",)),
        ("common", b.COMMON),
        ("extended", b.EXTENDED),
    ):
        pairs = [
            p
            for n, group in grouped.items()
            if n.split("/")[0] in families
            for p in group
        ]
        actual, pred, ids = b._arrays(pairs, old, truth)
        y, adapted, ids2 = b._arrays(pairs, new, truth)
        control = b.base._summary(actual, pred)
        if (
            control["methods"] != data["stress"][scope]["methods"]
            or ids != ids2
            or (actual != y).any()
        ):
            raise ValueError("Mismatch with v8.3 published results")
        stats = b.base._summary(y, adapted)
        stats["methods"]["github_lifecycle"] = stats["methods"].pop("github")
        stats["methods"]["github"] = control["methods"]["github"]
        stats["screen_minus_lifecycle"] = b._bootstrap(y, adapted, ids)["delta_f1"][
            "screen_minus_github"
        ]
        stats["cases"] = len(set(ids))
        stats["r12_changes"] = int((pred[:, GH, R12] != adapted[:, GH, R12]).sum())
        result[scope] = stats
    result["by_rate"] = {}
    for scope, families in (("common", b.COMMON), ("extended", b.EXTENDED)):
        result["by_rate"][scope] = {}
        for rate in b.faults.RATES:
            pairs = [
                p
                for n, group in grouped.items()
                if n.split("/")[0] in families and n.split("/")[1] == str(rate)
                for p in group
            ]
            if not pairs:
                raise ValueError("Missing rate stratum")
            y, p, _ = b._arrays(pairs, new, truth)
            _, before, _ = b._arrays(pairs, old, truth)
            result["by_rate"][scope][str(rate)] = {
                "pairs": int(y.size),
                "github": b.base._summary(y, before)["methods"]["github"],
                "github_lifecycle": b.base._summary(y, p)["methods"]["github"],
                "screen": b.base._summary(y, p)["methods"]["screen"],
            }
    return result


def target():
    return baseline.OUT / (
        "controls-" + baseline.source([__file__, baseline.__file__])[:16]
    )


def read():
    folder = target()
    stamp = json.loads((folder / "manifest.json").read_bytes())
    result = json.loads((folder / "metrics.json").read_bytes())
    if stamp != {
        "baseline": baseline.PIN,
        "digest": baseline.digest(result),
        "source": baseline.source([__file__, baseline.__file__]),
    }:
        raise ValueError("Control receipt mismatch")
    return result


def run():
    logs, data = baseline.inputs()
    folder = target()
    if not folder.exists():
        result = score(logs, data)
        if folder != target():
            raise ValueError("Source changed during replay")
        with publish(folder) as tmp:
            release.write(Path(tmp) / "metrics.json", result)
            release.write(
                Path(tmp) / "manifest.json",
                {
                    "baseline": baseline.PIN,
                    "digest": baseline.digest(result),
                    "source": baseline.source([__file__, baseline.__file__]),
                },
            )
    return read()


if __name__ == "__main__":
    results = run()
    for name in ("clean", "common", "extended"):
        print(
            name,
            results[name]["methods"]["github_lifecycle"],
            results[name]["screen_minus_lifecycle"],
        )
