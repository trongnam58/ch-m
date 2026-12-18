"""Revalidate historical sources and the results recorded in this checkout."""

import json
from zipfile import ZipFile

from ..graph import sha
from ..release import V50, V401, lf, local, verify_files


def references():
    """Only the optional research check depends on previous releases."""
    from v401 import release as old

    old.check(V401)
    archive = "archive/bpic2017-workflow-v5.0-dev.zip"
    verify_files({archive: V50})
    with ZipFile(local(archive)) as z:
        baseline = json.loads(z.read("baseline-v5.0.json"))
        for name, digest in baseline["sources"].items():
            if sha(z.read(name)) != digest:
                raise ValueError("Baseline drift: " + name)
    verify_files(baseline["results"])
    current = json.loads(lf("v5/validation.json"))
    verify_files(current)
    return {
        "v401": V401,
        "v50_sources": len(baseline["sources"]),
        "v50_outputs": len(baseline["results"]),
        "v51_outputs": len(current),
    }
