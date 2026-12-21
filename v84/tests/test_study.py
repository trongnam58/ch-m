import csv

import pytest

from v84.study import prepare, reconcile, score


def fill(path, **values):
    with path.open(encoding="utf-8-sig", newline="") as f:
        data = list(csv.DictReader(f))
    with path.open("w", encoding="utf8", newline="") as f:
        out = csv.DictWriter(f, fieldnames=list(data[0]))
        out.writeheader()
        for r in data:
            out.writerow(dict(r, **values))


def test_real_observations_required(tmp_path):
    root = tmp_path / "study"
    n = prepare(root)
    assert n >= 8
    with pytest.raises(FileExistsError):
        prepare(root)
    with pytest.raises(ValueError):
        score(root)
    fill(root / "P004.csv", choice="hold")
    fill(root / "P005.csv", choice="allow")
    assert reconcile(root) == n
    with pytest.raises(ValueError):
        score(root)
    fill(root / "P006.csv", choice="allow")
    for subject in ("P001", "P002", "P003"):
        fill(root / (subject + ".csv"), choice="allow", seconds="6")
    report = score(root)
    assert report["completed"] == 3 * n
    assert report["arms"]["assisted"]["accuracy"] == 1
    assert report["agreements"] == 0
    fill(root / "P001.csv", seconds="nan")
    with pytest.raises(ValueError):
        score(root)
