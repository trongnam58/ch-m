"""Fetch the optional pinned MiniLM files. The checker itself never downloads a model."""

import argparse
import hashlib
import sys
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.kg.loan_encoder import FILES, MODEL, REVISION, validate


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, default=Path("results/loan/encoder"))
    folder = parser.parse_args().out
    folder.mkdir(parents=True, exist_ok=True)
    for filename, expected in FILES.items():
        target = folder / Path(filename).name
        if target.exists():
            continue
        url = f"https://huggingface.co/{MODEL}/resolve/{REVISION}/{filename}"
        with urllib.request.urlopen(url, timeout=90) as response:
            data = response.read(25_000_000)
        if hashlib.sha256(data).hexdigest() != expected:
            raise ValueError(f"SHA-256 mismatch for {filename}")
        with target.open("xb") as stream:
            stream.write(data)
    validate(folder)
    print("Verified", MODEL, REVISION, folder)


if __name__ == "__main__":
    main()
