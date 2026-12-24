"""With and without the language model, on the same questions, the same budget and the same measures.

python -m v10.bench try                       offline: a stand-in replies, to test the procedure. Not a result
python -m v10.bench run --confirm-external    the real comparison, on the owner's key

Budget: at most five provisions a question, in every arm. The key is the correlation table of
Directive (EU) 2023/2225 (correlation.py), made by the legislator and not by this project.

search           BM25 on the question
search + KG      the same, shared with cited and neighbouring units
search, may stop BM25 that answers nothing below a score. The score is learned on the other questions,
                 one question left out at a time, so this arm may abstain as the model may
model's words    the model adds search words, BM25 ranks
model's choice   the model also picks and quotes, or says that there is nothing
"""

import argparse
import json
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path

import numpy as np

from v90.base.llm import MODEL, digest

from . import RESULTS, VERSION, correlation, find, model

BUDGET, CALLS, DRAWS, SEED = 5, 400, 2000, 2027
SEARCH, KG, STOP, WORDS, CHOICE = ARMS = (
    "search",
    "search + KG",
    "search, may stop",
    "model's words",
    "model's choice",
)
Picks = Mapping[str, Sequence[str] | None]


class Meter:
    """Counts what a run costs. A saved reply was paid for once, so each request counts once."""

    def __init__(self, client: model.Client):
        self.client, self.seen, self.empty = client, set(), 0
        self.tokens = {"input": 0, "output": 0}
        self.ms = 0

    def ask(self, body: dict) -> dict:
        reply = self.client.ask(body)
        if (name := digest(body)) in self.seen:
            return reply
        self.seen.add(name)
        self.empty += reply["content"] is None
        self.tokens = {k: n + reply.get(k, 0) for k, n in self.tokens.items()}
        self.ms += reply.get("ms", 0)
        return reply


def _may_stop(text: Mapping[str, str], key: Mapping[str, Sequence[str]]) -> dict[str, list[str]]:
    ranked = {n: find.rank(t)[:BUDGET] for n, t in text.items()}
    best = {n: max(find.scores(t).values()) for n, t in text.items()}

    def f1(cut: float, names: Sequence[str]) -> float:
        given = {n: ranked[n] if best[n] >= cut else [] for n in names}
        hits = sum(len(set(given[n]) & set(key[n])) for n in names)
        return 2 * hits / sum(len(given[n]) + len(key[n]) for n in names)

    out = {}
    for n in text:
        others = [m for m in text if m != n]
        cut = max(sorted({best[m] for m in others}), key=lambda c: f1(c, others), default=0.0)
        out[n] = ranked[n] if best[n] >= cut else []
    return out


def picks(text: Mapping[str, str], key: Mapping[str, Sequence[str]], client: object) -> dict[str, Picks]:
    out: dict[str, dict] = {a: {} for a in ARMS}
    out[STOP] = _may_stop(text, key)
    for n, t in text.items():
        out[SEARCH][n] = find.rank(t)[:BUDGET]
        out[KG][n] = find.order(find.spread(find.scores(t)))[:BUDGET]
        words = find.reworded(client, t)
        out[WORDS][n] = None if words is None else find.rank(words)[:BUDGET]
        chosen = find.choose(client, t)
        out[CHOICE][n] = None if chosen is None else [x["unit"] for x in chosen]
    return out


def _counts(given: Picks, key: Mapping[str, Sequence[str]]) -> np.ndarray:
    return np.array(
        [[len(set(given[n] or ()) & set(a)), len(given[n] or ()), len(a)] for n, a in key.items()]
    )


def _f1(sums: np.ndarray) -> np.ndarray:
    return 2 * sums[..., 0] / np.maximum(sums[..., 1] + sums[..., 2], 1)


def compared(found: Mapping[str, Picks], questions: Mapping, base: str = SEARCH) -> dict[str, dict]:
    """Each arm by the same measures, and its F1 against `base` with a 95% interval over questions."""
    key = {n: q["answer"] for n, q in questions.items()}
    answered = {n: a for n, a in key.items() if a}
    n = len(key)
    drawn = np.random.default_rng(SEED).multinomial(n, np.full(n, 1 / n), DRAWS)
    counts = {a: _counts(p, key) for a, p in found.items()}
    out = {}
    for arm, given in found.items():
        shares = [correlation.recall(given[m] or (), a, BUDGET) for m, a in answered.items()]
        gap = _f1(drawn @ counts[arm]) - _f1(drawn @ counts[base])
        out[arm] = correlation.chosen(questions, given) | {
            "any": sum(s > 0 for s in shares),
            "every": sum(s == 1 for s in shares),
            f"f1 over {base}": float(_f1(counts[arm].sum(0)) - _f1(counts[base].sum(0))),
            "interval": [float(x) for x in np.percentile(gap, [2.5, 97.5])],
            "errors": sorted(m for m, a in key.items() if set(given[m] or ()) - set(a) or not given[m] and a),
        }
    return out


def measure(client: object, kind: str) -> dict:
    questions, meter = correlation.load(), Meter(client)
    key = {n: q["answer"] for n, q in questions.items()}
    arms = {
        name: compared(picks({n: words(q) for n, q in questions.items()}, key, meter), questions)
        for name, words in correlation.ARMS.items()
    }
    from .__main__ import code_digest

    return {
        "kind": kind,
        "version": VERSION,
        "code": code_digest(),
        "model": MODEL if kind == "run" else "stand-in",
        "prompts": digest([find.WORDS, find.PICK]),
        "key": {"source": correlation.SOURCE, "questions": len(questions), "sha": digest(questions)},
        "budget": BUDGET,
        "cost": {
            "requests": len(meter.seen),
            "new requests": getattr(client, "used", 0),
            "replies without content": meter.empty,
            **meter.tokens,
            "seconds waiting for the model": meter.ms / 1000,
        },
        "arms": arms,
    }


def stand_in(body: Mapping) -> dict:
    """Answers in the form asked for, without reading: the first words, then the first provision shown."""
    user = json.loads(body["messages"][1]["content"])
    if "provisions" in user:
        unit, text = next(iter(user["provisions"].items()))
        content: dict = {"picks": [{"unit": unit, "role": "main", "quote": " ".join(text.split()[:8])}]}
    else:
        content = {"terms": user["question"].split()[:3]}
    return {"content": content, "input": 0, "output": 0, "ms": 0}


def markdown(result: Mapping) -> str:
    from v90.base.report import table

    trial = result["kind"] == "try"
    title = "DIỄN TẬP với câu trả lời giả, không phải kết quả" if trial else "có và không có mô hình"
    lines = [f"# So sánh {title}", f"Mỗi câu nhiều nhất {result['budget']} khoản. Chi phí: {result['cost']}."]
    for name, arms in result["arms"].items():
        rows = []
        for arm, x in arms.items():
            low, high = x["interval"]
            cells = [f"{x[k]:.3f}" if x[k] is not None else "-" for k in ("precision", "recall", "f1")]
            gap = f"{x[f'f1 over {SEARCH}']:+.3f} ({low:+.3f}, {high:+.3f})"
            found = [str(x["any"]), str(x["every"])]
            rows.append(
                (arm, *cells, gap, *found, f"{x['invented there']}/{x['without answer']}", str(x["refused"]))
            )
        head = ("Cách", "Precision", "Recall", "F1", "F1 hơn tìm chữ (95%)", "Trúng một", "Đủ mọi đáp án")
        lines.append(f"## {name}\n\n" + table((*head, "Bịa ở câu trống", "Không trả lời được"), rows))
    return "\n\n".join(lines) + "\n"


def main(argv: Sequence[str] | None = None, send: Callable = stand_in) -> int:
    from v90.base.llm import Client, ServiceError

    from .__main__ import _write

    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("mode", choices=("try", "run"))
    parser.add_argument("--confirm-external", action="store_true")
    parser.add_argument("--limit", type=int, default=CALLS)
    args = parser.parse_args(argv)
    if args.mode == "run" and not args.confirm_external:
        raise SystemExit("Lệnh này gửi câu hỏi và văn bản luật ra ngoài. Thêm --confirm-external.")
    folder = RESULTS / "bench" / args.mode  # a stand-in reply must never be taken for a real one
    cache = folder / "cache" if args.mode == "try" else Path(RESULTS / "cache")
    client = Client(cache, True, args.limit, send if args.mode == "try" else None)
    try:
        result = measure(client, args.mode)
    except ServiceError as error:
        raise SystemExit(f"Dừng: {error} Chạy lại để tiếp, câu đã nhận được giữ.") from None
    _write(folder / "metrics.json", result)
    text = markdown(result)
    (folder / "REPORT.md").write_text(text, encoding="utf-8", newline="\n")
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
