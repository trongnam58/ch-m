"""Download only the pinned public JSON inputs, never execute upstream code."""

import hashlib
from pathlib import Path
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]
COMMIT = "1310a415d62762b0df2e1bc46ebd0692ad97dd23"
CACHE = ROOT / "downloads" / "loan_sources" / ("Kienquang_" + COMMIT[:7])
FILES = {
    "data/processed/benchmark_rules_30.json": "66387c53fab9229372c83dd900fb24f2b657466965d4dcf5ff277c65a8730393",
    "data/processed/benchmark_items.json": "7ce20e50861874e15c796d2ee6d7650f6acc735ac8183fbe33402c8f11c4e0b2",
    "results/real_vs_injected_audit.json": "7911b82c093a1d1f2a9cc13711536b33bd47ca0f8b4f47d67ca62a99bb74ac1a",
}


def inputs(download=False):
    paths = {}
    for rel, sha in FILES.items():
        path = CACHE / Path(rel).name
        if path.exists():
            data = path.read_bytes()
        elif download:
            url = f"https://raw.githubusercontent.com/kienquang/neuron_symbolic_MDE/{COMMIT}/{rel}"
            with urlopen(url, timeout=90) as response:
                data = response.read(8_000_000)
        else:
            raise FileNotFoundError(
                f"{path.name} missing. Run scripts/fetch_loan_benchmark.py"
            )
        if hashlib.sha256(data).hexdigest() != sha:
            raise ValueError(f"Unexpected SHA-256 for {path.name}")
        if not path.exists():
            path.parent.mkdir(exist_ok=True, parents=True)
            with path.open("xb") as stream:
                stream.write(data)
        paths[path.stem] = path
    return paths


if __name__ == "__main__":
    for source in inputs(download=True).values():
        print(source)
