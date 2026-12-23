"""The language model on its two jobs, measured. Owner run: this sends requests.

reading   70 labelled questions: the offline reader, the model alone, and the model only
          where the offline reader is unsure
wording   facts of dev role views: how often the model orders and joins them without
          changing a word, which is all the check accepts

Every reply is saved, so a run that stops continues where it was. A service error stops
the run instead of counting as an answer. The questions were written after the offline
reader was frozen, by the same author; add your own before quoting the numbers.
"""

import json
from collections import Counter
from pathlib import Path
from random import Random

from ..core.graph import catalog
from . import ask, explain, facts, llm, rights, service

QUESTIONS = Path(__file__).with_name("questions.json")
RIGHT, ASKS, WRONG_RULE, WRONG_INTENT = "right", "asks back", "wrong rule", "wrong intent"
WORDINGS = 60


def grade(got: ask.Request, item: dict) -> str:
    if got.intent == ask.UNCLEAR:
        return ASKS
    if got.rule != item["rule"]:
        return WRONG_RULE
    return RIGHT if got.intent == item["intent"] else WRONG_INTENT


def reading(client: llm.Client | None = None) -> dict:
    items = json.loads(QUESTIONS.read_text(encoding="utf-8"))
    out = {arm: Counter() for arm in ("offline", *(("model", "both") if client else ()))}
    for item in items:
        offline = ask.read(item["question"])
        out["offline"][grade(offline, item)] += 1
        if client:
            client.ask(llm.parse_body(item["question"]))  # raises, unlike parse
            model = llm.parse(client, item["question"])
            out["model"][grade(model, item)] += 1
            out["both"][grade(model if offline.intent == ask.UNCLEAR else offline, item)] += 1
    return {arm: {"questions": len(items), **c} for arm, c in out.items()}


def wording(client: llm.Client, world: facts.World, desk: service.Desk, texts: int) -> tuple[dict, list]:
    """(counts, every text with the reasons it was refused) for people to read."""
    rng, cases, out, samples = Random("wording"), sorted(world.clean), Counter(), []
    for i in range(texts):
        rows = world.clean[rng.choice(cases)]
        person = rng.choice(facts.team(rows, world.policy))
        access = rights.decide(world.policy, person, rights.HANDLE, rows)
        sight = desk.look(rows, access)
        intent = (*ask.ABOUT_A_RULE, ask.OVERVIEW)[i % (len(ask.ABOUT_A_RULE) + 1)]
        packet = (
            desk.overview(sight)
            if intent == ask.OVERVIEW
            else desk.packet(sight, rng.choice(list(catalog())))
        )
        secrets = service.identifiers(rights.view(rows, access))
        reply = client.ask(llm.word_body(packet, intent), secrets)  # raises, unlike word
        shown, problems = llm.word(client, packet, intent, secrets)
        plain = explain.narrate(packet, intent)
        out["texts"] += 1
        out["accepted"] += not problems
        out["tokens"] += reply["input"] + reply["output"]
        out["ms"] += reply["ms"]
        if not problems:
            for name, sentences in (("facts", plain), ("model", shown)):
                out[f"{name} words"] += sum(len(s["text"].split()) for s in sentences)
                out[f"{name} sentences"] += len(sentences)
        samples.append(
            {
                "intent": intent,
                "facts": [s["text"] for s in plain],
                "model": reply["content"],
                "refused": problems,
            }
        )
    return dict(out), samples


def report(result: dict) -> str:
    """Vietnamese summary of live.json."""
    names = {"offline": "Bộ đọc offline", "model": "LLM một mình", "both": "Offline, chưa rõ thì hỏi LLM"}
    lines = [
        f"| {names[a]} | {r.get(RIGHT, 0)}/{r['questions']} | {r.get(ASKS, 0)} | "
        f"{r.get(WRONG_RULE, 0)} | {r.get(WRONG_INTENT, 0)} |"
        for a, r in result["reading"].items()
    ]
    w = result["wording"]
    ok = w["accepted"]
    size = (
        f"Trong các đoạn được nhận: dữ kiện gốc trung bình {w['facts words'] / ok:.0f} từ, "
        f"{w['facts sentences'] / ok:.1f} câu; bản của LLM {w['model words'] / ok:.0f} từ, "
        f"{w['model sentences'] / ok:.1f} câu.\n"
        if ok
        else ""
    )
    return (
        "# v9.0 · LLM ở hai việc được phép\n\n"
        "## Đọc câu hỏi\n\n| Cách đọc | Đúng | Hỏi lại | Sai quy tắc | Sai ý hỏi |\n|---|---|---|---|---|\n"
        + "\n".join(lines)
        + "\n\nCâu hỏi do cùng một tác giả viết sau khi khóa bộ đọc offline. Đọc sai không làm lộ dữ liệu: "
        "câu trả lời luôn dựng từ phần người hỏi được xem.\n\n## Sắp xếp và nối lời giải thích\n\n"
        f"Bộ soát chỉ nhận dữ kiện chép nguyên văn: nhận {ok}/{w['texts']} đoạn. "
        f"Đoạn bị từ chối được thay bằng dữ kiện gốc. {size}\n"
        f"Trung bình {w['ms'] / w['texts'] / 1000:.1f} giây và {w['tokens'] / w['texts']:.0f} token mỗi đoạn. "
        "Mọi đoạn và lý do từ chối nằm trong `live.json` để người đọc chấm.\n"
    )
