"""One-time export of calibrated dev weights. Historical imports are isolated here."""

import os
from pathlib import Path

for name in ("OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "OMP_NUM_THREADS"):
    os.environ[name] = "1"

from v5.graph import DEV, DEV_SHA, encode, key, sha
from v38.release import dev
from v401 import learning, release


def export():
    release.check("f521b7407ece08bf5d298d734ee077a2783302480982f915df88163cdeaad41a")
    if sha(DEV.read_bytes()) != DEV_SHA:
        raise ValueError("Dev input changed")
    logs = dev()
    seed = learning.PLAN["training_seeds"][0]
    bundle = {"source": DEV_SHA, "seed": seed, "shapes": {}, "cases": {}, "models": {}}
    for same in (True, False):
        for fold, ids, model in learning._splits(
            logs, logs if same else {"new": []}, same, seed
        ):
            name = str(fold)
            if not model.networks:
                raise ValueError("No MLP")
            for cid in ids if same else ():
                bundle["cases"][key(cid)] = name
                bundle["shapes"][signature(logs[cid])] = name
            cal = model.calibration["mlp"]
            bundle["models"][name] = {
                "hidden": model.baseline.hidden.tolist(),
                "bias": model.baseline.bias.tolist(),
                "output": model.baseline.output.tolist(),
                "threshold": cal["threshold"],
                "temperature": cal["temperature"],
                "training": model.audit["train_digest"],
                "calibration": model.audit["calibration_digest"],
            }
    return bundle


def signature(events):
    start = min((e.time for e in events if e.time is not None), default=0)
    return key(
        sorted(
            (e.time is None, 0 if e.time is None else e.time - start, e.act, e.life)
            for e in events
        )
    )


if __name__ == "__main__":
    target = Path(__file__).resolve().parents[1] / "mlp.json"
    data = (encode(export()) + "\n").encode()
    if target.exists() and target.read_bytes().replace(b"\r\n", b"\n") != data:
        raise ValueError("Unexpected model drift")
    if not target.exists():
        target.write_bytes(data)
    print("MLP", len(data), sha(data))
