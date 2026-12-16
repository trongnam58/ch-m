"""Copy complete prediction files into a new directory for independent scoring."""

import argparse
import hashlib
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.score_cap import DEFAULT_GOLD, load_gold


def snapshot(source, out, gold_path):
    required = set(load_gold(gold_path, False)["clauses"])
    paths = sorted(source.glob("predictions_*.json"))
    if not paths or out.exists():
        raise ValueError("Cần thư mục nguồn có dự đoán và thư mục đích mới.")
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
        stage = Path(tmp) / "snapshot"
        stage.mkdir()
        manifest = {"included": {}, "incomplete": {}}
        for path in paths:
            raw = path.read_bytes()
            doc = json.loads(raw)
            cfg = doc["config"]
            if path.name != f"predictions_{cfg}.json":
                raise ValueError(f"Tên cấu hình khác tên file {path.name}")
            digest = hashlib.sha256(raw).hexdigest()
            predictions = doc["predictions"]
            if predictions.keys() - required:
                raise ValueError(f"{path.name}: có khoản ngoài phiếu gold")
            ready = {nid for nid, p in predictions.items() if p["outcome"] in ("RULE", "FAILED", "BASELESS")}
            if required == ready:
                (stage / path.name).write_bytes(raw)
                manifest["included"][cfg] = digest
            else:
                manifest["incomplete"][cfg] = {"rows": len(ready), "required": len(required), "sha256": digest}
        if not manifest["included"]:
            raise ValueError("Chưa có cấu hình hoàn chỉnh.")
        (stage / "snapshot.json").write_text(json.dumps(manifest, indent=2), encoding="utf8")
        stage.rename(out)
    return manifest


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pred-dir", required=True, type=Path)
    parser.add_argument("--out-dir", required=True, type=Path)
    parser.add_argument("--gold", default=DEFAULT_GOLD, type=Path)
    args = parser.parse_args()
    print(json.dumps(snapshot(args.pred_dir, args.out_dir, args.gold), indent=2))
