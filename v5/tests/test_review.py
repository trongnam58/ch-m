import shutil
import subprocess
from pathlib import Path

import pytest

from v5.__main__ import export
from v5.pipeline import run

from .test_edges import graph
from .test_loop import case


def test_render_and_submit(tmp_path):
    node = shutil.which("node")
    if not node:
        pytest.skip("Node required for offline UI interaction check")
    rows = case()
    rows[0]["EventID"] = "</script><img>"
    export(tmp_path, [run(graph(rows)), run(graph(case()))])
    html = tmp_path / "review.html"
    assert "</script><img>" not in html.read_text(encoding="utf8")
    subprocess.run(
        [node, Path(__file__).with_name("review_check.cjs"), html],
        check=True,
        timeout=20,
    )
