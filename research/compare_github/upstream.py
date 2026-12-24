"""The checker of kienquang/neuron_symbolic_MDE at 1310a41, loaded from files with known hashes.

Their repository names no licence, so its files are not kept in Git. Copy these four next to
the published items, in downloads/loan_sources/Kienquang_1310a41/:

src/mde/constraint_ast.py, src/evaluation/justification_tree.py,
src/evaluation/trace_safety_classifier.py, data/processed/benchmark_rules_30.json
"""

import json
import sys
from collections.abc import Callable
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from tempfile import TemporaryDirectory
from types import ModuleType

import pandas as pd

from v90.base.external import PUBLIC
from v90.core.graph import CODES, ROOT, TIME, catalog
from v90.core.sql import NO, UNK, YES

HOME = ROOT / PUBLIC.parent
PACKAGE = "_pinned_kienquang_1310a41"
RULES = "benchmark_rules_30.json"
FILES = {
    "constraint_ast.py": "9e5779971a7509b2373fba180624a16939d48ad994f64e1cae52eb5017145082",
    "justification_tree.py": "142a2c4c1d650547f87ef3078e317b0ce74e251f07c52b8e29acfe199869186e",
    "trace_safety_classifier.py": "1ee8860ce600c4241dcb8758e47f2472b3ccc991adb88769b3df8cd0095ac5d5",
    RULES: "66387c53fab9229372c83dd900fb24f2b657466965d4dcf5ff277c65a8730393",
}
LABELS = {"ENTAILED": YES, "CONTRADICTED": NO, "BASELESS": UNK}


def _pinned() -> dict[str, bytes]:
    files = {}
    for name, expected in FILES.items():
        data = (HOME / name).read_bytes().replace(b"\r\n", b"\n").strip()
        if sha256(data).hexdigest() != expected:
            raise ValueError("Upstream file changed: " + name)
        files[name] = data
    return files


def _modules(files: dict[str, bytes]) -> dict[str, ModuleType]:
    """Import only what was hashed, from a private folder that is gone afterwards."""
    out = {}
    with TemporaryDirectory() as folder:
        package = ModuleType(PACKAGE)
        package.__path__ = [folder]
        sys.modules[PACKAGE] = package
        for name in ("constraint_ast", "justification_tree", "trace_safety_classifier"):
            path = Path(folder) / f"{name}.py"
            path.write_bytes(files[path.name])
            spec = spec_from_file_location(f"{PACKAGE}.{name}", path)
            module = module_from_spec(spec)
            sys.modules[spec.name] = module
            spec.loader.exec_module(module)
            out[name] = module
    return out


def checker() -> Callable[[list], dict]:
    """rows -> rule -> verdict. It gets its own rule definitions and a passed text check."""
    files = _pinned()
    modules = _modules(files)
    theirs = {r["rule_id"]: r for r in json.loads(files[RULES])}
    rules = {}
    for code in CODES:
        x, r = theirs[code], catalog()[code]
        clause = x["article_id"].replace("Article ", "Art")
        same = (
            x["template"],
            x["act_a"],
            x["act_b"],
            x["time_max"],
            clause,
            x["attr"],
            x["op"],
            x["val"],
        )
        if same != (
            r.template,
            r.a,
            r.b,
            r.days,
            r.clause,
            *(r.guard or (None, None, None)),
        ):
            raise ValueError("Upstream rule mismatch " + code)
        rules[code] = modules["constraint_ast"].DeclareConstraintAST(
            article_id=x["article_id"],
            template_name=x["template"],
            activation_activity=x["act_a"],
            target_activity=x["act_b"],
            activation_attr=x["attr"],
            activation_op=x["op"],
            activation_val=x["val"],
            time_min=0,
            time_max=x["time_max"],
            time_unit="d",
        )
    classify = modules["trace_safety_classifier"].evaluate_trace_safety_and_status

    def evaluate(rows: list) -> dict:
        frame = pd.DataFrame(rows)
        if not frame.empty:
            frame[TIME] = pd.to_datetime(frame[TIME], utc=True, errors="coerce")
        return {
            k: LABELS[classify(frame, a, True, "")["label"]] for k, a in rules.items()
        }

    return evaluate
