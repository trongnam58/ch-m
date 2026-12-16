"""Fetch the source files used in the BPIC2017 adaptation; no third-party code is executed."""

import hashlib
import os
import tempfile
from pathlib import Path
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1] / "downloads" / "loan_sources"
GC = "https://raw.githubusercontent.com/CHUNG-JiSeong/GraphCompliance/a061f94de1c86902a495f5693e54b08fe9c0fb0d/"
RV = "https://raw.githubusercontent.com/arivasm/Neuro-Symbolic_Treatment-Response/fc7828c4027c2d1557015347f8838387aa5a435a/"
OSF = "/?view_only=ff4cd41b8cd348e9822ade6ade5049e"
FILES = [
    (
        "Leonardi/trace_conformance.py",
        "https://osf.io/download/cwn9v" + OSF,
        "f9ca0f6c1da9b191a5cfb567224037362e438727884f917c235207f9376dba8a",
    ),
    (
        "Leonardi/compliance_on_pn.py",
        "https://osf.io/download/6823172913dfbbf43feadf26" + OSF,
        "79027576f35a8b02c5b2a29dcfe201dc342177bad436ef5175d59fbb18048453",
    ),
]
for folder, base, items in [
    (
        "Rivas",
        RV,
        [
            (
                "deductive_system.py",
                "06cb7076d8d52e98fd3b012a32c6bc9306c81c718aa0118ccb4296ed947c09df",
            ),
            (
                "README.md",
                "78c2da14b366cce6d0e57b7cc19cede598aaea9c73ac17093d056c9c90d15e01",
            ),
        ],
    ),
    (
        "GraphCompliance",
        GC,
        [
            (
                "src/graphcompliance/construction/_common.py",
                "73a8ab639c04da8cb777fa3ec9172cb69b95a9d3165ff6daea59662049d68954",
            ),
            (
                "src/graphcompliance/construction/context.py",
                "90fa4620b7b13581c595f81ebb72e47bcb86033ae8df3d2516ea62c482a19350",
            ),
            (
                "src/graphcompliance/construction/policy.py",
                "164b11462335acf7b40d194ff47e7a6bf5aacda55ab6fccf93da0af18ad68ede",
            ),
            (
                "LICENSE",
                "de586e1748dd087ba0bb128cf67bf6ec7410ead14b3791d73260e70a5539c3a0",
            ),
        ],
    ),
]:
    FILES.extend((folder + "/" + name, base + name, sha) for name, sha in items)


def main():
    for filename, url, expected in FILES:
        path = ROOT / filename
        if path.exists():
            if hashlib.sha256(path.read_bytes()).hexdigest() != expected:
                raise ValueError(f"Existing source differs from pinned version: {path}")
        else:
            with urlopen(
                Request(url, headers={"User-Agent": "NSAI-compliance-source-fetch"}),
                timeout=45,
            ) as resp:
                data = resp.read()
            if hashlib.sha256(data).hexdigest() != expected:
                raise ValueError(f"Upstream checksum differs: {filename}")
            path.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
                f.write(data)
                tmp = Path(f.name)
            try:
                os.replace(tmp, path)
            finally:
                tmp.unlink(missing_ok=True)
        print(filename, expected)


if __name__ == "__main__":
    main()
