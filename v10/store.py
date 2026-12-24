"""What a person has settled: which candidates are true, and how the bank reads the law.

Everything the search, the model or the code proposes is a candidate. A person marks each with
"có" or "không". Only a "có" enters the verified part, and only while the words it was given for
are unchanged. An answer to an open question of the law is kept once for all cases.

This proves what was approved, not who approved it.
"""

import json
from collections.abc import Iterable, Mapping
from pathlib import Path

from openlaw.questions import ANSWERS, Question
from v90.core.graph import key

from . import files

BLANK = ""


def _shown(item: Mapping) -> dict:
    return {k: v for k, v in item.items() if k not in ("decision", "digest")}


def _intact(item: Mapping) -> bool:
    """The words on the form are the ones the digest was made for."""
    return item.get("digest") == key(_shown(item))


def form(candidates: Mapping[str, Mapping], old: Mapping | None = None) -> dict:
    """A form to fill in. Decisions on unchanged candidates are carried over, and so are those on
    candidates a shorter draft no longer holds: only a person may take a decision back."""
    kept = (old or {}).get("items", {})
    items = {n: x for n, x in kept.items() if n not in candidates and x["decision"] != BLANK}
    for name, body in candidates.items():
        before = kept.get(name, {})
        same = before.get("digest") == key(body) and _intact(before)
        items[name] = {"decision": before["decision"] if same else BLANK, "digest": key(body), **body}
    return {"reviewer": (old or {}).get("reviewer", ""), "items": items}


def decided(candidates: Mapping[str, Mapping], signed: Mapping, decision: str) -> dict[str, Mapping]:
    """The candidates a named person gave this decision, as they stand today."""
    if not str(signed.get("reviewer", "")).strip():
        return {}
    items = signed.get("items", {})
    for name, x in items.items():
        if x.get("decision") not in (*ANSWERS, BLANK):
            raise ValueError(f"{name}: decision phải là có, không hoặc để trống")
        if x["decision"] != BLANK and not _intact(x):
            raise ValueError(f"{name}: câu chữ trên phiếu đã bị sửa, quyết định này không dùng được")
    return {
        n: body
        for n, body in candidates.items()
        if items.get(n, {}).get("decision") == decision and items[n].get("digest") == key(body)
    }


def verified(candidates: Mapping[str, Mapping], signed: Mapping) -> dict[str, Mapping]:
    """The confirmed candidates. A reading waits until the rule it reads is confirmed too."""
    found = decided(candidates, signed, "có")
    return {n: x for n, x in found.items() if x.get("of") is None or x["of"] in found}


def _digest(q: Question) -> str:
    return key([list(q.rules), q.ask, q.now, sorted(q.reads), dict(q.change)])


class Answers:
    """question -> "có" or "không". An answer lapses when the question or the law text changes."""

    def __init__(self, path: Path, book: Mapping[str, Question], law: str):
        self.path, self.book, self.law = path, book, law

    def _all(self) -> dict:
        if not self.path.exists():
            return {}
        return files.load(self.path, lambda d: files.entries(d, "answer", "law", "question"))

    def current(self) -> dict[str, str]:
        return {
            n: x["answer"] for n, x in self._all().items() if self._same(x, n) and x["answer"] is not None
        }

    def _same(self, entry: Mapping | None, name: str) -> bool:
        """Given for this law text and this wording of the question."""
        return (
            entry is not None
            and not entry.get("lapsed")
            and name in self.book
            and (entry["law"], entry["question"]) == (self.law, _digest(self.book[name]))
        )

    def _write(self, more: Mapping) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        text = json.dumps(self._all() | dict(more), ensure_ascii=False, indent=1)
        self.path.write_text(text + "\n", encoding="utf-8", newline="\n")

    def retire(self) -> list[str]:
        """Marks what no longer fits the book, so that approving again does not revive an old answer."""
        old = {n: x for n, x in self._all().items() if not x.get("lapsed") and not self._same(x, n)}
        if old:
            self._write({n: x | {"lapsed": True} for n, x in old.items()})
        return list(old)

    def _entry(self, name: str, answer: str | None, by: str) -> dict:
        return {"answer": answer, "by": by, "law": self.law, "question": _digest(self.book[name])}

    def settle(self, name: str, answer: str, by: str) -> None:
        if name not in self.book or answer not in ANSWERS or not by.strip():
            raise ValueError("Cần một câu hỏi có trong sổ, câu trả lời có hoặc không, và tên người trả lời")
        self._write({name: self._entry(name, answer, by)})

    def raise_once(self, names: Iterable[str]) -> list[str]:
        """Puts these questions to the policy owner and returns the ones nobody had raised yet.
        Only the name of a public question is kept, never which case or person raised it."""
        new = [n for n in dict.fromkeys(names) if not self._same(self._all().get(n), n)]
        if new:
            self._write({n: self._entry(n, None, "") for n in new})
        return new

    def waiting(self) -> list[str]:
        return [n for n, x in self._all().items() if self._same(x, n) and x["answer"] is None]
