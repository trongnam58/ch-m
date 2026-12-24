"""How well the citations of a law are read, against labels made without seeing the output.

A label names the act, the unit, the points and the effect of one citation in one sentence. The numbers
say how far the reader agrees with whoever wrote the labels. They are a measure of correctness only as far
as those labels are right, so every report has to say who made them.
"""

import re
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence

# Effects that may take a provision out of force. To miss one is the costly mistake.
SWITCHES = frozenset(("applies only", "disapplies", "overrides", "restores", "except"))


def ratio(right: int, given: int, wanted: int) -> dict:
    """Precision, recall and F1 with the counts they come from. None where nothing was given or wanted."""
    p, r = right / given if given else None, right / wanted if wanted else None
    f = 2 * right / (given + wanted) if given + wanted else None
    return {"right": right, "given": given, "wanted": wanted, "precision": p, "recall": r, "f1": f}


def _act(name: str) -> str:
    """ "2013/575" and "575/2013" are one act, and so are 95/46 and 95/46/EC."""
    m = re.match(r"(\d+)/(\d+)", name.replace(" ", ""))
    return "/".join(sorted(m.groups())) if m else name


def _atoms(citations: Iterable[Mapping]) -> dict[tuple, set[str]]:
    """(act, unit, point) -> effects. A provision cited as a whole has the point ""."""
    out: dict[tuple, set[str]] = {}
    for c in citations:
        for p in c["points"] or [""]:
            out.setdefault((_act(c["act"]), c["target"], p), set()).add(c["effect"])
    return out


def score(labels: Mapping[str, Sequence[Mapping]], found: Mapping[str, Sequence[Mapping]]) -> dict:
    """Of units, of units with their points, and of the effect where the target is right."""
    units, points, effects, wrong, whole, switch, matched = [Counter() for _ in range(7)]
    for name, rows in labels.items():
        want, got = _atoms(rows), _atoms(found.get(name, ()))
        for tally, cut in ((units, 2), (points, 3)):
            a, b = {k[:cut] for k in want}, {k[:cut] for k in got}
            tally.update(right=len(a & b), given=len(b), wanted=len(a))
        # One long list can hold most citations of a sample, so sentences are counted as well.
        same = want.keys() == got.keys()
        whole.update(targets=int(same), effects=int(want == got))
        # Count a missed exception even when the underlying target was missed too.
        wanted = {k for k, kinds in want.items() if kinds & SWITCHES}
        given = {k for k, kinds in got.items() if kinds & SWITCHES}
        switch.update(right=len(wanted & given), given=len(given), wanted=len(wanted))
        for k in want.keys() & got.keys():
            matched.update(
                right=int(k in wanted and k in given),
                given=int(k in given),
                wanted=int(k in wanted),
            )
            effects.update(all=1, right=int(bool(want[k] & got[k])))
            if not want[k] & got[k]:
                wrong[" / ".join(sorted(want[k])) + " read as " + " / ".join(sorted(got[k]))] += 1
    return {
        "sentences": len(labels),
        "sentences with every target right": whole["targets"],
        "sentences with every target and effect right": whole["effects"],
        "units": ratio(units["right"], units["given"], units["wanted"]),
        "points": ratio(points["right"], points["given"], points["wanted"]),
        "effect of a right target": {"right": effects["right"], "of": effects["all"]},
        "may switch the target off": ratio(switch["right"], switch["given"], switch["wanted"]),
        "switch on matched targets": ratio(matched["right"], matched["given"], matched["wanted"]),
        "effects read otherwise": dict(wrong.most_common()),
    }


def differences(
    labels: Mapping[str, Sequence[Mapping]], found: Mapping[str, Sequence[Mapping]]
) -> list[dict]:
    """Each sentence where the two disagree, for a person to look at."""
    out = []
    for name, rows in labels.items():
        want, got = _atoms(rows), _atoms(found.get(name, ()))
        missed, extra = want.keys() - got.keys(), got.keys() - want.keys()
        other = {k: [sorted(want[k]), sorted(got[k])] for k in want.keys() & got.keys() if want[k] != got[k]}
        if missed or extra or other:
            out.append({
                "id": name, "missed": sorted(missed), "extra": sorted(extra),
                "effect": [[*k, *v] for k, v in sorted(other.items())],
            })  # fmt: skip
    return out
