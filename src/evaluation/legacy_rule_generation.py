"""Archived CAP/MDE rule generation, available through the CAP entry point."""

import json
from typing import Any, Dict, List, Mapping, Optional, Tuple

from src.evaluation.real_llm_client import RealLLMClient
from src.mde.constraint_ast import BINARY_TEMPLATES, UNARY_TEMPLATES, DeclareConstraintAST, validate_layer1_ast
from src.mde.typing_environment import check_layer1_and_layer2  # Tầng 1–2 (MDE); không phụ thuộc experiment_runner
from src.symbolic.verbalizer_roundtrip import check_roundtrip_fidelity
from src.symbolic.domain_profiles import BPIC2017_PROFILE, DomainProfile, build_generation_messages
from src.symbolic.log_grounding import LogGroundingChecker, grounding_record, vacuity_feedback
from src.symbolic.obligation_gate import assess_obligation
from src.symbolic.norm_frame import (NormFrame, frame_error, kg_feedback, kg_support, missing_deadline,
                                     not_expressible, quote_error, template_error)
from src.symbolic.process_checks import ProcessV2, activity_notes, event_attribute_error, year_group_feedback

ALLOWED_DECLARE_TEMPLATES = UNARY_TEMPLATES | BINARY_TEMPLATES

def _retry(messages: List[Dict[str, str]], trajectory: List[Dict[str, Any]], attempt: int, raw_output: Any,
           status: str, error: str, feedback: str) -> None:
    """Ghi một vòng thất bại vào trajectory và trả phản hồi cho LLM (định dạng như bản cũ)."""
    trajectory.append({"round": attempt, "output": raw_output, "status": status, "error": error})
    messages.append({"role": "assistant", "content": raw_output})
    messages.append({"role": "user", "content": feedback})


def _result(final_ast: Optional[Dict[str, Any]], rounds: int, trajectory: List[Dict[str, Any]], ok: bool, msg: str,
            grounding: Optional[Dict[str, Any]] = None, analysis: Optional[Dict[str, Any]] = None,
            process_record: Optional[Dict[str, Any]] = None,
            norm_record: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    out = {"final_ast": final_ast, "rounds_needed": rounds, "trajectory": trajectory, "roundtrip_ok": ok,
           "roundtrip_msg": msg, "grounding": grounding, "obligation_analysis": analysis}
    if process_record is not None:  # v2: chỉ có khi bật, kết quả v1 giữ nguyên các khóa cũ
        out["process_checks"] = process_record
    if norm_record is not None:  # cấu hình N (B6): chỉ có khi bật
        out["norm_checks"] = norm_record
    return out


def is_baseless_message(rt_msg: str) -> bool:
    """Kết luận BASELESS chỉ khi Entity Matcher / giám khảo thật sự trả BASELESS. v1.2 (rà soát lõi C2): trước đây dò
    chuỗi con 'BASELESS' trong cả lời giám khảo — 'not BASELESS, but order reversed' bị coi là trap."""
    return str(rt_msg).startswith("[Layer 3 Semantic BASELESS]")


def constraint_key(ast_dict: Mapping[str, Any]) -> str:
    """Khoá 'phản hồi một lần' = dòng .decl (ràng buộc thật). v1.2 (rà soát lõi C7): trước đây cả AST, nên LLM
    đổi câu chữ 'decomposition' mà giữ nguyên ràng buộc lại nhận cùng phản hồi lần nữa."""
    try:
        return DeclareConstraintAST.model_validate(dict(ast_dict)).to_declare4py_line().strip()
    except Exception:  # AST không dựng được dòng .decl (đã qua Tầng 1 nên hiếm) → khoá cũ
        return json.dumps(ast_dict, sort_keys=True, default=str)


def _process_checks(ast_dict: Dict[str, Any], process: ProcessV2, warned: Dict[str, set],
                    record: Dict[str, Any], years: Optional[List[int]] = None) -> Optional[Tuple[str, str]]:
    """Kiểm v2 sau B, trước Tầng 3 → (status, phản hồi) nếu cần một vòng nữa, None nếu qua.
    Thuộc tính sai chỗ: phản hồi mọi lần. Năm, vi phạm hàng loạt: một lần cho mỗi ràng buộc
    (giữ nguyên → chấp nhận, gắn cờ)."""
    record.clear()  # chỉ giữ kết quả của vòng hiện tại (rà soát 2026-11-18, MEDIUM-3)
    err = event_attribute_error(ast_dict, process.profile) if process.check_attribute else None
    if err:
        return "FAILED_ATTRIBUTE_PLACEMENT", err
    key = constraint_key(ast_dict)
    year_fb = year_group_feedback(ast_dict, process.profile, years) if process.check_year else None
    record["year_coverage_hint"] = year_fb is not None
    if year_fb and key not in warned["year"]:
        warned["year"].add(key)
        return "FAILED_YEAR_COVERAGE", year_fb
    if process.mass is not None and process.check_mass:
        rec = process.mass.assess(ast_dict, years=years) if years else process.mass.assess(ast_dict)
        record["mass_violation"] = {k: rec[k] for k in ("activated", "violated", "ratio", "mass_violation")}
        if rec["mass_violation"] and key not in warned["mass"]:
            warned["mass"].add(key)
            return "FAILED_MASS_VIOLATION", process.mass.feedback(ast_dict, rec)
    return None


def _layers_1_2(raw_output: Any, process_schema: Dict[str, Any], chunk: Dict[str, Any],
                enable_l1_l2: bool) -> Tuple[Optional[Dict[str, Any]], Optional[str], Optional[str]]:
    """→ (ast_dict, status lỗi, thông báo lỗi). Tắt Tầng 1–2: chỉ kiểm cú pháp Tầng 1, sai thì dừng (như bản cũ)."""
    if enable_l1_l2:
        ok, res = check_layer1_and_layer2(raw_output, process_schema, chunk)
        return (res.model_dump(), None, None) if ok else (None, "FAILED_L1_L2", str(res))
    ok, res = validate_layer1_ast(raw_output)
    return (res.model_dump(), None, None) if ok else (None, "FAILED_L1_SYNTAX", str(res))


def run_single_rule_with_real_llm(
    rule_item: Dict[str, Any],
    retrieved_chunk: Dict[str, Any],
    process_schema: Dict[str, Any],
    llm: RealLLMClient,
    max_retry: int = 5,
    enable_l1_l2: bool = True,
    enable_l3_roundtrip: bool = True,
    profile: DomainProfile = BPIC2017_PROFILE,
    grounding: Optional[LogGroundingChecker] = None,
    check_year_values: bool = False,
    process: Optional[ProcessV2] = None,
    generation_hint: str = "",
    norm: Optional[NormFrame] = None,
    judge_llm: Any = None,
) -> Dict[str, Any]:
    """
    Vòng lặp tổng hợp và tự sửa với RealLLMClient. Prompt chỉ chứa văn bản luật (`retrieved_chunk['text']`)
    và Γ (`process_schema`); `rule_item` chỉ để ghi nhật ký — mô tả gold KHÔNG vào prompt
    (tests/test_no_gold_in_prompts.py). Ví dụ few-shot là miền giả định.

    Thứ tự kiểm mỗi vòng (lỗi → phản hồi cho LLM, sang vòng sau):
      D   profile.abstain_enabled: obligation_analysis hợp lệ; no_constraint → kết thúc, DECLINED_NO_OBLIGATION
      1–2 Tầng 1 (metamodel) + Tầng 2 (Γ; với Γ dựng từ KG có kiểm miền giá trị C)
      D   nhất quán phân tích ↔ ràng buộc (phản hồi tối đa một lần)
      B   grounding: kiểm rỗng trên log — 0 hồ sơ kích hoạt → phản hồi MỘT lần cho mỗi ràng buộc; giữ nguyên thì
          chấp nhận với cờ grounding.vacuous = True
      v2  process (docs/V2_DANG_KY_TRUOC.md): thuộc tính event sai chỗ, gợi ý nhóm theo năm, vi phạm hàng loạt
          trên log (phản hồi kèm phản ví dụ); ghi chú activity cho giám khảo
      3   Entity Matcher (số, ngày; năm nếu check_year_values = kiểm E) rồi LLM giám khảo dịch ngược
    Mặc định (BPIC2017): D, B, E, v2 tắt → message và trajectory y như trước khi có các kiểm này.
    generation_hint (v2): dòng nêu loại giấy tờ liên quan, thêm vào câu hỏi cuối (không vào văn bản luật).
    norm (cấu hình N, đăng ký trước B6): khung chuẩn tắc — N1 định dạng, N2 loại không diễn đạt được → kết thúc
      DECLINED_NORM_TYPE (sau D), N3 thời hạn đã trích phải có trong ràng buộc, N4 hỗ trợ từ KG (MAPS_TO; phản hồi
      MỘT lần, giữ nguyên → chấp nhận với cờ) — N3, N4 sau nhất quán D, trước B. None → như trước.
    judge_llm: client cho giám khảo Tầng 3 (VD model khác bộ sinh, tránh tự chấm). None → dùng chính `llm` (như trước).
    """
    allowed_templates = sorted(list(ALLOWED_DECLARE_TEMPLATES))
    messages: List[Dict[str, str]] = build_generation_messages(
        profile, retrieved_chunk, process_schema, allowed_templates, json.dumps
    )
    if generation_hint:
        messages[-1] = {**messages[-1], "content": messages[-1]["content"] + "\n" + generation_hint}
    trajectory: List[Dict[str, Any]] = []
    duty_warned, vacuity_warned, analysis = False, set(), None
    process_warned: Dict[str, set] = {"year": set(), "mass": set()}
    process_record: Optional[Dict[str, Any]] = {} if process is not None else None
    norm_record: Optional[Dict[str, Any]] = {} if norm is not None else None
    kg_warned: set = set()

    for attempt in range(1, max_retry + 1):
        raw_output = llm.chat_json(messages, temperature=0.0)
        decision = assess_obligation(raw_output) if profile.abstain_enabled else None
        if decision is not None:
            if decision.error:
                _retry(messages, trajectory, attempt, raw_output, "FAILED_OBLIGATION_ANALYSIS", decision.error,
                       f"Validation failed: {decision.error} Please fix the JSON.")
                continue
            analysis = decision.analysis or analysis
            if decision.no_constraint:
                trajectory.append({"round": attempt, "output": raw_output, "status": "DECLINED_NO_OBLIGATION",
                                   "error": None})
                return _result(None, attempt - 1, trajectory, False,
                               "No obligation observable in individual cases (obligation_analysis).", None, analysis,
                               process_record, norm_record)
            if norm is not None and decision.analysis is not None:
                frame_err = (frame_error(decision.analysis)
                             or quote_error(decision.analysis, [str(retrieved_chunk.get("text", ""))]))
                if frame_err:
                    _retry(messages, trajectory, attempt, raw_output, "FAILED_NORM_FRAME", frame_err,
                           f"Validation failed: {frame_err} Please fix the JSON.")
                    continue
                if not_expressible(decision.analysis):  # N2: kết thúc theo code, không để LLM quyết
                    trajectory.append({"round": attempt, "output": raw_output, "status": "DECLINED_NORM_TYPE",
                                       "error": None})
                    return _result(None, attempt - 1, trajectory, False,
                                   f"Norm type '{decision.analysis['norm_type']}' cannot be expressed as a DECLARE "
                                   "constraint (norm frame).", None, analysis, process_record, norm_record)

        ast_dict, status, err = _layers_1_2(raw_output, process_schema, retrieved_chunk, enable_l1_l2)
        if ast_dict is None:
            if not enable_l1_l2:
                trajectory.append({"round": attempt, "output": raw_output, "status": status, "error": err})
                break
            _retry(messages, trajectory, attempt, raw_output, status, err,
                   f"Validation failed: {err}. Please fix the JSON.")
            continue

        if decision is not None and decision.inconsistent and not duty_warned:
            duty_warned = True
            _retry(messages, trajectory, attempt, raw_output, "FAILED_OBLIGATION_CONSISTENCY",
                   decision.inconsistent, decision.inconsistent)
            continue

        if norm is not None:
            deadline_fb = missing_deadline(analysis, ast_dict)
            if deadline_fb:
                _retry(messages, trajectory, attempt, raw_output, "FAILED_NORM_DEADLINE", deadline_fb, deadline_fb)
                continue
            template_fb = template_error(analysis, ast_dict)
            if template_fb:
                _retry(messages, trajectory, attempt, raw_output, "FAILED_NORM_TEMPLATE", template_fb, template_fb)
                continue
            support = kg_support(ast_dict, norm.clause_doctypes)
            norm_record.clear()
            norm_record["kg_support"] = support
            key = constraint_key(ast_dict)
            if not support["supported"] and key not in kg_warned:
                kg_warned.add(key)
                feedback = kg_feedback(support)
                _retry(messages, trajectory, attempt, raw_output, "FAILED_KG_SUPPORT", feedback, feedback)
                continue

        ground = None
        if grounding is not None:
            # Tập Đức: khoản có 'years' → chỉ hồ sơ của các năm đó (bộ CAP: không có 'years', như cũ)
            years = retrieved_chunk.get("years")
            n_cases = grounding.cases_in(years) if years else grounding.num_cases
            ground = grounding_record(grounding.witness_cases(ast_dict, years=years) if years
                                      else grounding.witness_cases(ast_dict), n_cases)
            key = constraint_key(ast_dict)
            if ground["vacuous"] and key not in vacuity_warned:
                vacuity_warned.add(key)
                feedback = vacuity_feedback(ast_dict, n_cases, profile.abstain_enabled)
                _retry(messages, trajectory, attempt, raw_output, "FAILED_VACUITY", feedback, feedback)
                continue

        notes = ""
        if process is not None:
            failed = _process_checks(ast_dict, process, process_warned, process_record,
                                     retrieved_chunk.get("years"))
            if failed:
                _retry(messages, trajectory, attempt, raw_output, failed[0], failed[1], failed[1])
                continue
            notes = (activity_notes(ast_dict, process.profile, process.ontology, retrieved_chunk.get("years"))
                     if process.judge_notes else "")

        if enable_l3_roundtrip:
            ok_rt, rt_msg = check_roundtrip_fidelity(ast_dict, retrieved_chunk, judge_llm or llm, profile=profile,
                                                     check_year_values=check_year_values, judge_notes=notes)
            if not ok_rt and not is_baseless_message(rt_msg):
                _retry(messages, trajectory, attempt, raw_output, "FAILED_L3_ROUNDTRIP", rt_msg,
                       f"Semantic verification failed: {rt_msg}. Please revise.")
                continue
        else:
            ok_rt, rt_msg = True, "Roundtrip check disabled."

        # Thành công hoặc phát hiện đúng bẫy BASELESS
        trajectory.append({"round": attempt, "output": raw_output,
                           "status": "PASSED" if ok_rt else "DETECTED_BASELESS_TRAP",
                           "error": None if ok_rt else rt_msg})
        return _result(ast_dict, attempt - 1, trajectory, ok_rt, rt_msg, ground, analysis, process_record,
                       norm_record)

    # v1.2 (rà soát lõi, LOW): số vòng thật (tắt Tầng 1–2 thì dừng sớm sau lỗi cú pháp, không phải max_retry)
    return _result(None, len(trajectory) or max_retry, trajectory, False, "Exceeded max retries.", None, analysis,
                   process_record, norm_record)
