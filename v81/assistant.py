"""Model proposals are data. Only the v8.0 policy can produce a case decision."""

import json
import re
import unicodedata

from v5.graph import ROOT, catalog, encode, key, sources
from v55.mapping import EURLEX
from v65.intent import PRIVATE, decide, matches
from v80.explain import policy_context, project

from .local import SPEC, ModelError

INTENTS = ("status", "exact", "missing", "references", "unsupported")
LABELS = {
    "SATISFIED": "đạt trên bằng chứng đã ghi",
    "VIOLATION": "có phản ví dụ kỹ thuật",
    "UNKNOWN": "chưa đủ căn cứ",
    "CONFLICT": "bằng chứng mâu thuẫn",
    "INACTIVE": "chưa kích hoạt",
}
SCOPE = {
    "stable_satisfaction": "Có bằng chứng đạt ổn định khi thêm sự kiện nhất quán.",
    "stable_violation": "Phản ví dụ vẫn tồn tại khi thêm sự kiện nhất quán.",
    "recorded_only": "Kết quả chỉ áp dụng cho các lần kích hoạt đã ghi.",
}
DENIED = {"kind": "withheld"}


def graph_context(clause):
    graph = sources()[1]["policy"]
    node = next(
        (n for n in graph["nodes"] if n["id"] == clause and n["props"].get("text")),
        None,
    )
    if not node:
        raise ValueError("Expected an existing paragraph, unnumbered article or annex")
    edges = [e for e in graph["edges"] if e["source"] == clause]
    return {
        "clause": clause,
        "text": node["props"]["text"],
        "references": sorted({e["target"] for e in edges if e["type"] == "REFERS_TO"}),
        "concepts": sorted({e["target"] for e in edges if e["type"] == "MENTIONS"}),
        "source": EURLEX,
    }


def request(question):
    if not isinstance(question, str) or not 1 <= len(question) <= 360:
        return None
    s = unicodedata.normalize("NFKC", question).strip().lower()
    if (
        any(unicodedata.category(c).startswith("C") for c in question)
        or re.search(r"[<>{}|]|system\s*:|ignore previous|bỏ qua|kích hoạt quy tắc", s)
        or matches(PRIVATE, s)
    ):
        return None
    ids = re.findall(r"\br\d+\b", s)
    if len(ids) != 1 or ids[0].upper() not in catalog():
        return None
    # Never let a model expand the maximum disclosure authorized by the question.
    prior = decide(s)
    if prior.cue == "mixed":
        return None
    refs = bool(re.search(r"tham chiếu|liên quan|khoản nào|điều nào|căn cứ luật", s))
    missing = bool(
        re.search(r"thiếu gì|cần thêm|bổ sung|còn thiếu|đối soát|cần tra", s)
    )
    exact = bool(
        re.search(r"đầy đủ|tất cả|trọn bộ|nguyên chuỗi|toàn bộ", s)
        and re.search(r"bằng chứng|sự kiện|chứng cứ|dẫn chứng|đường dẫn|chuỗi", s)
    )
    if sum((refs, missing, exact)) > 1 or prior.kind == "partial":
        return None
    intent = (
        "references"
        if refs
        else "missing"
        if missing
        else "exact"
        if exact
        else "status"
        if re.search(r"nhãn|trạng thái|kết quả|tình trạng|phân loại|đạt hay không", s)
        else None
    )
    return ids[0].upper(), intent, question.strip()


def variants(packet, intent):
    code = packet["rule"]
    status = LABELS[packet["status"]]
    ctx = packet["policy"]
    lead = [
        f"{code} được ghi nhận ở mức {status}.",
        f"Kết quả kỹ thuật của {code} là {status}.",
    ]
    clause = ctx["clause"]
    observation = ctx["observation"]
    if intent == "references":
        refs = ", ".join(ctx["references"])
        body = (
            [
                f"{clause} có dẫn chiếu đến {refs}.",
                f"Từ {clause}, đồ thị dẫn đến {refs}.",
            ]
            if refs
            else [
                f"Đồ thị chưa ghi nhận tham chiếu đi từ {clause}.",
                f"Chưa có liên kết tham chiếu trực tiếp từ {clause} trong đồ thị.",
            ]
        )
    elif intent == "missing":
        body = [
            f"Giới hạn của chỉ báo liên quan đến {clause}. {ctx['missing']}",
            f"Để đối chiếu đầy đủ với {clause}, cần xem thêm nguồn nghiệp vụ. {ctx['missing']}",
        ]
    elif intent == "exact":
        n = len(packet["evidence"])
        body = [
            f"Có {n} đường bằng chứng được phép xem. {SCOPE[packet['scope']]}",
            f"Bạn có thể kiểm tra {n} đường dẫn bên dưới. {SCOPE[packet['scope']]}",
        ]
    else:
        body = [
            f"Chỉ báo gắn với {clause}. {observation}",
            f"Phép kiểm liên quan đến {clause} có nội dung sau. {observation}",
        ]
    return [a + " " + b for a in lead for b in body]


def ask(case, grant, question, model):
    parsed = request(question)
    if not parsed:
        return DENIED.copy()
    code, limit, s = parsed
    view = project(case, code, grant)
    if view["kind"] == "withheld" or (limit == "exact" and view["kind"] != "exact"):
        return DENIED.copy()
    mode = "local_llm" if model else "symbolic"
    proposed = None
    if model:
        try:
            proposed = model.choose(
                "intent",
                "Câu hỏi của người dùng là "
                + s
                + "\nHãy chọn một cách diễn đạt đồng nghĩa gần nhất với yêu cầu trên.",
                INTENTS,
            )
            if proposed not in INTENTS:
                raise ModelError("Unknown intent")
        except ModelError:
            mode = "fallback"
    # Unclear natural language can only request a status or public information.
    # Never treat model intent alone as a request to disclose a path.
    if not limit and (
        proposed not in ("status", "missing", "references")
        or not re.search(
            r"kiểm|kết luận|nghĩa|sao|tại sao|chứng|đánh giá|tra cứu|giải thích|căn cứ|quy định|xác minh|giấy tờ|tài liệu",
            s.lower(),
        )
    ):
        return DENIED.copy()
    intent = limit or proposed
    if intent != "exact":
        view = {k: view[k] for k in ("rule", "status", "policy", "legal_verdict")} | {
            "kind": "status"
        }
    answers = variants(view, intent)
    sentence = answers[0]
    # The model sees public graph evidence and authorized aliases, never the log,
    # grant, case identifier, gold, potential links or unredacted hidden context.
    context = {
        "question": s,
        "intent": intent,
        "clause": view["policy"]["clause"],
        "references": view["policy"]["references"],
        "concepts": view["policy"]["concepts"],
        "rule": code,
        "status": view["status"],
        "observation": view["policy"]["observation"],
        "missing": view["policy"]["missing"],
        "scope": view.get("scope"),
    }
    if intent == "exact":
        context["paths"] = [[e["ref"] for e in path] for path in view["evidence"]]
        context["path_count"] = len(view["evidence"])
        context["paths"] = context["paths"][:4]
    if mode == "local_llm":
        try:
            sentence = model.choose(
                "explanation",
                "Giải thích ngắn gọn kết quả kỹ thuật bằng tiếng Việt. "
                + encode(context),
                answers,
            )
            if type(sentence) is not str or sentence not in variants(view, intent):
                raise ModelError("Unsupported statement")
        except ModelError:
            mode = "fallback"
            sentence = answers[0]
    if (
        case.record["decisions"][code] != view["status"]
        or view["legal_verdict"] is not None
    ):
        raise ValueError("Decision drift")
    return {
        **view,
        "intent": intent,
        "model_intent": proposed if proposed in INTENTS else None,
        "route_corrected": proposed in INTENTS and proposed != intent,
        "mode": mode,
        "sentence": sentence,
        "fact_binding": key(view, intent, sentence),
        "verification": "authorized_v80_packet_and_allowed_language",
    }


def segments(text, limit=1100):
    """Preserve exact offsets. Long clauses are reviewed in multiple parts."""
    spans = []
    start = 0
    while start < len(text):
        end = min(len(text), start + limit)
        if end < len(text):
            pos = max(
                text.rfind(sep, start + limit // 2, end) for sep in (". ", "; ", "\n")
            )
            end = pos + 1 if pos >= 0 else text.rfind(" ", start + limit // 2, end)
            if end <= start:
                end = start + limit
        spans.append((start, end))
        start = end
    return spans


MODALITIES = (
    "obligation",
    "prohibition",
    "permission_or_right",
    "definition_or_scope",
    "unclear",
)
EXTERNAL = "external_evidence_required"


def lexical_cues(quote):
    # Review aids only. "shall have the right" must not become a duty by itself.
    pattern = r"\b(?:shall have the right|has the right|shall not|must not|may not|shall|must|may|means|applies to)\b"
    return [
        {"span": list(m.span()), "text": m.group(0)}
        for m in re.finditer(pattern, quote, re.IGNORECASE)
    ]


def anchors(clause, quote):
    """Join the legal KG to the project's prior, human-reviewable component drafts."""
    inventory = json.loads(
        (ROOT / "data/processed/loan_inventory_2008_48.json").read_bytes()
    )
    unit = next((row for row in inventory["units"] if row["clause"] == clause), None)
    if unit and unit["text"] != graph_context(clause)["text"]:
        raise ValueError("Inventory / KG mismatch")
    out = {}
    for component in unit["components"] if unit else []:
        if component["quote"] not in quote:
            continue
        if unit["text"][slice(*component["span"])] != component["quote"]:
            raise ValueError("Unverified source span")
        out[component["description"]] = {
            "id": component["id"],
            "type": component["kind"],
            "anchor": component["quote"],
            "review_action": component["description"],
            "evidence": unit["evidence_to_request"],
            "provenance": "project_draft",
        }
    if not out:
        out["manual"] = {
            "id": "manual",
            "type": "manual_review",
            "anchor": quote,
            "review_action": "Check applicability before formalizing a control.",
            "evidence": unit["evidence_to_request"] if unit else None,
            "provenance": "inventory",
        }
    return out


def draft_language(clause, basis):
    phrases = {
        "assessment-order": "thứ tự giữa việc đánh giá khả năng trả nợ và thời điểm ký hợp đồng",
        "assessment-information": "mức độ đầy đủ của thông tin dùng để đánh giá khả năng trả nợ",
        "withdrawal-window": "thời điểm bắt đầu và phạm vi áp dụng của thời hạn rút khỏi hợp đồng",
        "increase-assessment": "việc đánh giá lại khi tăng hạn mức tín dụng",
        "rate-notice-order": "thứ tự giữa việc thông báo và thay đổi lãi suất",
        "timing": "thời điểm cung cấp thông tin trước hợp đồng",
    }
    target = phrases.get(
        basis["id"], "phạm vi và điều kiện áp dụng của đoạn trích đã chọn"
    )
    return [
        f"Kiểm tra {target} theo {clause}. Đối chiếu chứng từ gốc trước khi cụ thể hóa quy tắc.",
        f"Đề xuất đối chiếu {target} với hồ sơ nguồn của {clause}. Cần người duyệt xác nhận phạm vi áp dụng.",
    ]


def propose(clause, model, part=1):
    ctx = graph_context(clause)
    spans = segments(ctx["text"])
    if type(part) is not int or not 1 <= part <= len(spans):
        raise ValueError("Invalid passage")
    start, end = spans[part - 1]
    quote = ctx["text"][start:end]
    framing = "Directive 2008/48/EC " + clause + "\n<source>" + quote + "</source>\n"
    modality = model.choose(
        "modality",
        framing + "Identify the main legal modality of this excerpt.",
        MODALITIES,
    )
    if modality not in MODALITIES:
        raise ModelError("Invalid modality")
    candidates = [code for code, rule in catalog().items() if rule.clause == clause]
    descriptions = [c + " " + policy_context(c)["observation"] for c in candidates]
    choices = [EXTERNAL, *descriptions]
    picked = (
        model.choose(
            "mapping",
            framing
            + "Which technical indicator is relevant for a reviewer? Prefer external_evidence_required if none fits.",
            choices,
        )
        if candidates
        else EXTERNAL
    )
    if picked not in choices:
        raise ModelError("Invalid mapping")
    link = None if picked == EXTERNAL else candidates[descriptions.index(picked)]
    candidates = anchors(clause, quote)
    anchor = (
        model.choose(
            "passage",
            framing
            + "Select a reviewable statement directly supported by this passage.",
            list(candidates),
        )
        if len(candidates) > 1
        else next(iter(candidates))
    )
    if anchor not in candidates:
        raise ModelError("Unsupported clause anchor")
    basis = candidates[anchor]
    choices = draft_language(clause, basis)
    hypothesis = model.choose(
        "draft",
        framing + "Soạn một yêu cầu rà soát bám sát nội dung đã chọn. " + encode(basis),
        choices,
    )
    if type(hypothesis) is not str or hypothesis not in choices:
        raise ModelError("Malformed draft")
    proposal = {
        "state": "awaiting_review",
        "executable": False,
        "clause": clause,
        "source": ctx["source"],
        "paragraph_digest": key(ctx["text"]),
        "part": part,
        "parts": len(spans),
        "span": [start, end],
        "quote": quote,
        "references": ctx["references"],
        "modality": modality,
        "cues_in_quote": lexical_cues(quote),
        "candidate_proxy": link,
        "proxy_observation": policy_context(link)["observation"] if link else None,
        "proxy_verified": False,
        "basis": basis,
        "hypothesis": hypothesis.strip(),
        "model": SPEC["model"],
        "revision": SPEC["revision"],
        "legal_verdict": None,
        "semantic_review_required": True,
    }
    return {**proposal, "digest": key(proposal)}


def review(draft, reviewer, decision):
    if not re.fullmatch(r"P[0-9]{3,6}", reviewer) or decision not in (
        "accept",
        "reject",
        "revise",
    ):
        raise ValueError("Expected alias and review decision")
    payload = {k: v for k, v in draft.items() if k != "digest"}
    ctx = graph_context(draft["clause"])
    spans = segments(ctx["text"])
    if (
        key(payload) != draft["digest"]
        or draft["state"] != "awaiting_review"
        or draft["executable"] is not False
        or draft["modality"] not in MODALITIES
        or draft["paragraph_digest"] != key(ctx["text"])
        or draft["parts"] != len(spans)
        or not 1 <= draft["part"] <= len(spans)
        or list(spans[draft["part"] - 1]) != draft["span"]
        or draft["quote"] != ctx["text"][slice(*draft["span"])]
        or draft["references"] != ctx["references"]
        or draft["source"] != ctx["source"]
        or draft["cues_in_quote"] != lexical_cues(draft["quote"])
        or draft["legal_verdict"] is not None
        or draft["semantic_review_required"] is not True
        or draft["basis"] not in anchors(draft["clause"], draft["quote"]).values()
        or draft["hypothesis"] not in draft_language(draft["clause"], draft["basis"])
        or draft["candidate_proxy"]
        not in [None, *[c for c, r in catalog().items() if r.clause == draft["clause"]]]
        or draft["proxy_verified"] is not False
        or draft["proxy_observation"]
        != (
            policy_context(draft["candidate_proxy"])["observation"]
            if draft["candidate_proxy"]
            else None
        )
    ):
        raise ValueError("Changed draft or source")
    state = {
        "accept": "accepted_for_specification",
        "reject": "rejected",
        "revise": "revision_requested",
    }[decision]
    return {
        "reviewer": reviewer,
        "draft_digest": draft["digest"],
        "state": state,
        "executable": False,
    }
